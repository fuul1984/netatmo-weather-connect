#!/usr/bin/env python3
import argparse
import json
import logging
import os
import sys
import signal
import time
import urllib.error
import urllib.parse
import urllib.request

from netatmo_lib import (
    NetatmoConfigError, UdpSender, WORKER_SKIPPED, WORKER_TIMEOUT, add_new_selection_keys,
    atomic_write_json, atomic_write_text, boot_id, config_path, data_dir, heartbeat_state_path, heartbeat_key, auth_path, file_mutex,
    is_stale, last_attempt_path, last_run_path, last_udp_sent_path, last_values_path, load_auth,
    load_json, load_selection, log_dir, log_level, make_log_handler, miniserver_ip,
    normalize_value, read_config, safe_key_part, safe_value, save_auth, save_discovered, selection_for,
    stale_replacement, status_path, unlock_worker, update_status, worker_lock,
    worker_lock_diagnostic, upgrade_in_progress,
)

API_URL = "https://api.netatmo.com/api/getstationsdata"
TOKEN_URL = "https://api.netatmo.com/oauth2/token"
USER_AGENT = "LoxBerry-netatmo-weather-connect"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    # Neither tokens nor authenticated requests may be forwarded to a redirect target.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def secure_open(req, timeout):
    if req.full_url not in (API_URL, TOKEN_URL):
        raise NetatmoWorkflowError("Nicht erlaubtes Netatmo-Ziel")
    return urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout)


def _read_limited(response):
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise NetatmoWorkflowError("Netatmo-Antwort ist unerwartet groß")
    return raw
# Legacy web-login (account password + browser session cookie) was removed:
# it required the Netatmo account password in plain text and yielded a
# browser session token without a verified read_station restriction. Only OAuth is used.
LEGACY_COOKIE_FILE = "netatmo_cookies.json"


class NetatmoTemporaryApiError(RuntimeError):
    pass


class NetatmoWorkflowError(RuntimeError):
    """Controlled error message; never includes response bodies or credentials."""
    pass


class WorkerDeadlineError(NetatmoWorkflowError):
    pass


def deadline_handler(signum, frame):
    raise WorkerDeadlineError("Worker-Zeitlimit erreicht oder Worker beendet")


def setup_logging(logfile, configfile=None):
    cfg = read_config(configfile)
    logger = logging.getLogger()
    logger.setLevel(log_level(cfg))
    logger.addHandler(make_log_handler(cfg, logfile))
    console = logging.StreamHandler()
    console.setLevel(log_level(cfg))
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(console)


def remove_legacy_session():
    """Delete a session cookie left over from the removed legacy login."""
    path = os.path.join(data_dir(), LEGACY_COOKIE_FILE)
    try:
        os.unlink(path)
        logging.warning("Alte Legacy-Session (Cookies) entfernt")
    except FileNotFoundError:
        pass
    except OSError:
        logging.warning("Alte Legacy-Session konnte nicht entfernt werden")


def _oauth_post(form, timeout=20):
    body = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with secure_open(req, timeout=timeout) as response:
            raw = _read_limited(response)
    except urllib.error.HTTPError as exc:
        # Never include response bodies here: they may contain sensitive OAuth details.
        if exc.code in (429, 500, 502, 503, 504):
            raise NetatmoTemporaryApiError(
                f"Netatmo OAuth vorübergehend nicht verfügbar (HTTP {exc.code})"
            ) from exc
        raise NetatmoWorkflowError(f"Netatmo OAuth HTTP-Fehler {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise NetatmoTemporaryApiError(f"Netatmo OAuth Netzwerkfehler: {type(exc.reason).__name__}") from exc
    except TimeoutError as exc:
        raise NetatmoTemporaryApiError("Netatmo OAuth Netzwerk-Timeout") from exc

    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise NetatmoWorkflowError("Netatmo OAuth lieferte kein gültiges JSON") from exc
    def valid_token(token):
        return isinstance(token,str) and 0 < len(token) <= 16384 and not any(ord(ch)<33 or ord(ch)>126 for ch in token)
    if not isinstance(obj, dict) or not valid_token(obj.get("access_token")):
        raise NetatmoWorkflowError("Netatmo OAuth-Antwort enthält keinen gültigen Access Token")
    if obj.get("refresh_token") is not None and not valid_token(obj.get("refresh_token")):
        raise NetatmoWorkflowError("Netatmo OAuth-Antwort enthält keinen gültigen Refresh Token")
    return obj


def _store_oauth_response(current, response):
    now = int(time.time())
    expires_in = response.get("expires_in", response.get("expire_in", 10800))
    try:
        expires_in = max(60, int(expires_in))
    except Exception:
        expires_in = 10800

    updated = dict(current)
    updated["access_token"] = str(response["access_token"])
    # Netatmo may rotate refresh tokens. Always persist the newly returned token.
    if response.get("refresh_token"):
        updated["refresh_token"] = str(response["refresh_token"])
    updated["expires_at"] = now + expires_in
    updated["updated_at"] = now
    if response.get("scope") is not None:
        updated["scope"] = response.get("scope")
    save_auth(updated)
    return updated


def refresh_oauth(auth):
    client_id = str(auth.get("client_id") or "")
    client_secret = str(auth.get("client_secret") or "")
    refresh_token = str(auth.get("refresh_token") or "")
    if not client_id or not client_secret or not refresh_token:
        raise NetatmoWorkflowError("OAuth ist unvollständig konfiguriert")

    response = _oauth_post(
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
            "client_secret": client_secret,
        }
    )
    updated = _store_oauth_response(auth, response)
    logging.info("Netatmo OAuth-Token erfolgreich erneuert")
    return updated


def ensure_oauth_access_token(force_refresh=False):
    with file_mutex(auth_path() + ".flock"):
        auth = load_auth()
        if not auth.get("client_id") or not auth.get("client_secret") or not auth.get("refresh_token"):
            raise NetatmoWorkflowError("OAuth ist nicht vollständig eingerichtet")

        now = int(time.time())
        access = str(auth.get("access_token") or "")
        try:
            expires_at = int(auth.get("expires_at") or 0)
        except Exception:
            expires_at = 0

        # Refresh five minutes early. If a proactive refresh fails because of a temporary
        # network problem and the current token is still usable for >60s, use it once.
        if not force_refresh and access and expires_at > now + 300:
            return access

        try:
            auth = refresh_oauth(auth)
            return str(auth["access_token"])
        except WorkerDeadlineError:
            raise
        except Exception:
            if not force_refresh and access and expires_at > now + 60:
                logging.warning("OAuth-Refresh vor Ablauf fehlgeschlagen; vorhandener Access Token wird vorübergehend weiterverwendet")
                return access
            raise

def oauth_configured():
    auth = load_auth()
    return bool(auth.get("client_id") and auth.get("client_secret") and auth.get("refresh_token"))


def fetch_data_oauth():
    token = ensure_oauth_access_token()
    for attempt in (1, 2):
        req = urllib.request.Request(
            API_URL,
            headers={
                "User-Agent": USER_AGENT,
                "Authorization": "Bearer " + token,
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with secure_open(req, timeout=25) as response:
                raw = _read_limited(response)
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 401 and attempt == 1:
                logging.warning("Netatmo Access Token wurde abgewiesen; einmalige Token-Erneuerung")
                token = ensure_oauth_access_token(force_refresh=True)
                continue
            if exc.code in (429, 500, 502, 503, 504):
                raise NetatmoTemporaryApiError(f"Netatmo API vorübergehend nicht verfügbar (HTTP {exc.code})") from exc
            raise NetatmoWorkflowError(f"Netatmo API HTTP-Fehler {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise NetatmoTemporaryApiError(f"Netatmo API Netzwerkfehler: {type(exc.reason).__name__}") from exc
        except TimeoutError as exc:
            raise NetatmoTemporaryApiError("Netatmo API Netzwerk-Timeout") from exc
    else:
        raise NetatmoWorkflowError("Netatmo API-Abruf fehlgeschlagen")

    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise NetatmoWorkflowError("Netatmo API lieferte kein gültiges JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("body"), dict) or not isinstance(data["body"].get("devices"), list):
        raise NetatmoWorkflowError("Netatmo API-Antwort hat ein unerwartetes Format")
    return data


def main(args):
    if upgrade_in_progress():
        return WORKER_SKIPPED
    cfg = read_config(args.configfile)
    enabled = cfg.get("NETATMO", "ENABLED") == "1"
    if not enabled:
        update_status(plugin_enabled=False, state="deaktiviert", last_run=int(time.time()))
        logging.info("Plugin ist deaktiviert")
        return 3
    if not worker_lock(args.source):
        logging.warning("Worker-Start übersprungen (Quelle=%s, Start-PID=%s; Inhaber: %s)",
                        args.source, os.getpid(), worker_lock_diagnostic())
        return WORKER_SKIPPED

    started = time.monotonic()
    rc = 1
    try:
        old = load_json(status_path(), {})
        if old.get("worker_running"):
            logging.warning("Vorheriger Worker ohne Abschluss beendet – Sperre frei, neuer Abruf möglich")
        logging.info("Worker gestartet (Quelle=%s PID=%s)", args.source, os.getpid())
        update_status(worker_running=True, worker_pid=os.getpid(), worker_started_at=int(time.time()),
                      worker_source=args.source)
        atomic_write_text(last_attempt_path(), str(int(time.time())))
        rc = run_worker(args, cfg, started)
        return rc
    finally:
        try:
            duration_ms = int((time.monotonic() - started) * 1000)
            update_status(worker_running=False, worker_finished_at=int(time.time()),
                          duration_ms=duration_ms, worker_exit_code=rc)
            logging.info("Worker beendet (Ergebnis=%s, Laufzeit=%.2fs)",
                         "OK" if rc == 0 else "FEHLER", duration_ms / 1000)
        finally:
            unlock_worker()


def run_worker(args, cfg, started):
    phase = "Konfiguration"
    heartbeat = False
    hb_failure_threshold = 3
    discovered = {}
    sent = stale = current = devices = modules = skipped = 0
    try:
        port = int(cfg.get("NETATMO", "UDPPORT"))
        hb_key = heartbeat_key(cfg)
        udp_enabled = cfg.get("NETATMO", "UDPENABLED") == "1"
        heartbeat = cfg.get("NETATMO", "HEARTBEAT") == "1"
        try:
            hb_failure_threshold = max(1, min(20, int(cfg.get("NETATMO", "HEARTBEAT_FAILURE_THRESHOLD", fallback="3"))))
        except (TypeError, ValueError):
            hb_failure_threshold = 3
        stale_minutes = max(1, int(cfg.get("NETATMO", "STALE_MINUTES")))
        localtime = cfg.get("NETATMO", "LOCALTIME") == "1"
        ip, _msname = miniserver_ip(cfg)
        if not ip:
            raise NetatmoWorkflowError("Miniserver-IP ist leer")

        phase = "Authentifizierung/API"
        api_started = time.monotonic()
        remove_legacy_session()
        if not oauth_configured():
            raise NetatmoWorkflowError(
                "OAuth nicht eingerichtet – bitte Client ID, Client Secret und Refresh Token "
                "in den Einstellungen eintragen (Scope read_station)")
        logging.info("Netatmo API-Abruf gestartet")
        data = fetch_data_oauth()
        auth_mode_used = "oauth"
        api_ok = int(time.time())
        logging.info("Netatmo API erfolgreich: Messdaten empfangen (%.2fs, Auth=%s)",
                     time.monotonic() - api_started, auth_mode_used)
        phase = "Messdaten/UDP"
        latest_current = 0
        last_values = load_json(last_values_path(), {})
        new_values = dict(last_values)
        last_sent_state = load_json(last_udp_sent_path(), {})
        boot = boot_id()
        last_sent = last_sent_state.get("sent", {}) if last_sent_state.get("boot_id") == boot and boot else {}
        if not isinstance(last_sent, dict):
            last_sent = {}
        new_sent = dict(last_sent)
        try:
            resend_seconds = max(60, int(cfg.get("NETATMO", "CHANGES_RESEND_MINUTES", fallback="10")) * 60)
        except ValueError:
            resend_seconds = 600
        send_mode = cfg.get("NETATMO", "SEND_MODE", fallback="all")
        selection = load_selection()
        if not isinstance(selection, dict):
            selection = {}
        initial_selection = set(selection)
        valid_measurements = 0
        udp = UdpSender(ip, port) if udp_enabled else None

        def emit(home, module, sensor, raw, ts):
            nonlocal skipped
            # One malformed value must not discard the whole run (and drop the heartbeat).
            try:
                _emit(home, module, sensor, raw, ts)
            except (TypeError, ValueError, OverflowError):
                skipped += 1
                logging.debug("Ungültiger Messwert oder UDP-Name übersprungen (keine Rohdaten im Log)")

        def _emit(home, module, sensor, raw, ts):
            nonlocal sent, stale, current, latest_current, valid_measurements, skipped
            key = f"{safe_key_part(home)}.{safe_key_part(module)}.{safe_key_part(sensor)}"
            safe_key_part(key)
            if key.endswith(hb_key) or key.endswith("Netatmo.UDPTest") or key.endswith("Netatmo.Heartbeat"):
                raise ValueError("Reservierter UDP-Name")
            old = is_stale(ts, stale_minutes)
            try:
                received_value = safe_value(normalize_value(sensor, raw, localtime))
            except (TypeError, ValueError, OverflowError):
                # Unsafe values are never forwarded. If a previously known
                # value is already stale, its configured *numeric* substitute
                # may still be sent, rather than leaving an old value in Loxone.
                # Unknown invalid fields must not create new UDP inputs.
                if not old or (key not in initial_selection and key not in last_values):
                    raise
                received_value = None
                skipped += 1
                logging.debug("Ungültiger Rohwert eines bekannten veralteten Messwerts; Ersatzwert wird geprüft")
            else:
                valid_measurements += 1
                logging.debug("Netatmo empfangen: %s=%s", key, received_value)
            selected = selection_for(key, discovered, selection)
            if not selected:
                return
            if old:
                stale += 1
                value = "0" if isinstance(raw, bool) else stale_replacement(sensor, cfg)
                if value is None:
                    logging.debug("Messwert veraltet: %s – Zeitstempel nicht ersetzt", key)
                    return
                logging.debug("Messwert veraltet: %s – Ersatzwert %s", key, value)
            else:
                value = received_value
                current += 1
                try:
                    latest_current = max(latest_current, int(ts))
                except Exception:
                    pass
            value = safe_value(value)
            msg = f"{key}={value}"
            now = int(time.time())
            due_again = now - int(last_sent.get(key, 0) or 0) >= resend_seconds
            if udp and (send_mode != "changes" or last_values.get(key) != value or due_again):
                udp.send(msg)
                sent += 1
                new_sent[key] = now
                logging.debug("UDP gesendet: %s", msg)
            new_values[key] = value

        try:
            for device in data["body"]["devices"]:
                if not isinstance(device, dict):
                    skipped += 1
                    continue
                devices += 1
                home = device.get("home_name", "Netatmo")
                module = device.get("module_name", "Station")
                ddata = device.get("dashboard_data") or {}
                if not isinstance(ddata, dict):
                    skipped += 1
                    ddata = {}
                dts = ddata.get("time_utc") or device.get("last_status_store")
                if "wifi_status" in device:
                    emit(home, module, "wifi_status", device["wifi_status"], dts)
                if "reachable" in device:
                    emit(home, module, "reachable", device["reachable"], dts)
                for sensor, raw in ddata.items():
                    emit(home, module, sensor, raw, dts)
                device_modules = device.get("modules") or []
                if not isinstance(device_modules, list):
                    skipped += 1
                    continue
                for mod in device_modules:
                    if not isinstance(mod, dict):
                        skipped += 1
                        continue
                    modules += 1
                    mname = mod.get("module_name", "Module")
                    mdata = mod.get("dashboard_data") or {}
                    if not isinstance(mdata, dict):
                        skipped += 1
                        mdata = {}
                    mts = mdata.get("time_utc") or mod.get("last_status_store")
                    if "battery_percent" in mod:
                        emit(home, mname, "battery_percent", mod["battery_percent"], mts)
                    if "rf_status" in mod:
                        emit(home, mname, "rf_status", mod["rf_status"], mts)
                    if "reachable" in mod:
                        emit(home, mname, "reachable", mod["reachable"], mts)
                    for sensor, raw in mdata.items():
                        emit(home, mname, sensor, raw, mts)

            if skipped and not valid_measurements:
                raise NetatmoWorkflowError("Keine gültigen Messwerte in der Netatmo-Antwort")
            # Only add new keys; never write back the snapshot read at start
            # (the user may have saved a different selection meanwhile).
            add_new_selection_keys(k for k in discovered if k not in initial_selection)
            save_discovered(discovered)
            atomic_write_json(last_values_path(), new_values)
            if udp:
                atomic_write_json(last_udp_sent_path(), {"boot_id": boot, "sent": new_sent})
            atomic_write_json(heartbeat_state_path(), {"consecutive_failures": 0, "updated_at": int(time.time())})
        finally:
            if udp:
                udp.close()

        if skipped:
            logging.warning("Übersprungene fehlerhafte Messwerte: %d", skipped)
        if stale:
            # Keep the normal log concise, even for installations with many modules.
            logging.warning("Veraltete Messwerte: %d (Details im DEBUG-Log; Grenze=%d min)",
                            stale, stale_minutes)
        atomic_write_text(last_run_path(), str(api_ok))
        update_status(
            plugin_enabled=True,
            state="ok",
            api_ok=True,
            last_run=api_ok,
            last_success=api_ok,
            last_current_measurement=latest_current or None,
            **({"last_udp": int(time.time())} if sent else {}),
            devices=devices,
            modules=modules,
            values_current=current,
            values_stale=stale,
            values_skipped=skipped,
            udp_sent=sent,
            error="",
            duration_ms=int((time.monotonic() - started) * 1000),
            stale_minutes=stale_minutes,
            auth_mode=auth_mode_used,
            oauth_configured=oauth_configured(),
            oauth_token_expires_at=(load_auth().get("expires_at") if oauth_configured() else None),
            heartbeat_failures=0,
            heartbeat_failure_threshold=hb_failure_threshold,
        )
        logging.info(
            "Worker erfolgreich: Geräte=%d Module=%d erkannt=%d ausgewählt=%d aktuell=%d veraltet=%d UDP=%d",
            devices,
            modules,
            len(discovered),
            sum(bool(v) for v in discovered.values()),
            current,
            stale,
            sent,
        )
        return 0
    except NetatmoTemporaryApiError as exc:
        logging.error("%s", exc)
        logging.info("Nächster regulärer Abruf erfolgt gemäß Intervall")
        hb_state = load_json(heartbeat_state_path(), {})
        try:
            hb_failures = min(hb_failure_threshold, max(0, int(hb_state.get("consecutive_failures", 0))) + 1)
        except (TypeError, ValueError):
            hb_failures = 1
        atomic_write_json(heartbeat_state_path(), {
            "consecutive_failures": hb_failures,
            "updated_at": int(time.time()),
        })
        if heartbeat:
            logging.warning("API-Fehler in Folge: %d/%d; Heartbeat wird separat vom Scheduler bewertet",
                            hb_failures, hb_failure_threshold)
        update_status(
            plugin_enabled=True,
            state="fehler",
            api_ok=False,
            last_run=int(time.time()),
            error=str(exc),
            duration_ms=int((time.monotonic() - started) * 1000),
            heartbeat_failures=hb_failures,
            heartbeat_failure_threshold=hb_failure_threshold,
        )
        return 1
    except Exception as exc:
        # Unexpected exceptions may embed config values or response data.
        error = str(exc) if isinstance(exc, (NetatmoWorkflowError, NetatmoConfigError)) else type(exc).__name__
        error = f"{phase}: {error}"
        logging.error("Worker-Fehler: %s", error)
        atomic_write_json(heartbeat_state_path(), {
            "consecutive_failures": hb_failure_threshold,
            "updated_at": int(time.time()),
        })
        update_status(
            plugin_enabled=True,
            state="fehler",
            api_ok=False,
            last_run=int(time.time()),
            error=error,
            duration_ms=int((time.monotonic() - started) * 1000),
            heartbeat_failures=hb_failure_threshold,
            heartbeat_failure_threshold=hb_failure_threshold,
        )
        return 1


if __name__ == "__main__":
    if upgrade_in_progress():
        sys.exit(WORKER_SKIPPED)
    p = argparse.ArgumentParser()
    p.add_argument("--configfile", default=config_path())
    p.add_argument("--logfile", default=os.path.join(log_dir(), "netatmo-weather-connect.log"))
    p.add_argument("--source", default="direct", choices=("scheduler", "manual", "direct"))
    args = p.parse_args()
    setup_logging(args.logfile, args.configfile)
    # Internal deadline permits a clean status/log update; external timeout
    # in scheduler and CGI additionally terminates an unresponsive process.
    signal.signal(signal.SIGALRM, deadline_handler)
    signal.signal(signal.SIGTERM, deadline_handler)
    signal.alarm(WORKER_TIMEOUT - 10)
    try:
        rc = main(args)
    except Exception as exc:
        logging.error("Worker konnte nicht ordnungsgemäß beendet werden (%s)", type(exc).__name__)
        rc = 1
    finally:
        signal.alarm(0)
    sys.exit(rc)
