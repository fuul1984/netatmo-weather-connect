#!/usr/bin/env python3
import configparser
import json
import os
import socket
import tempfile
import time
from datetime import datetime

PLUGIN_FOLDER = "netatmo-weather-connect"
LOX_EPOCH = 1230768000


def lbpath(name, fallback=None):
    return os.getenv(name, fallback or os.getcwd())


def config_path():
    return os.path.join(lbpath("LBPCONFIG"), PLUGIN_FOLDER, "netatmo.cfg")


def data_dir():
    return os.path.join(lbpath("LBPDATA"), PLUGIN_FOLDER)


def log_dir():
    return os.path.join(lbpath("LBPLOG"), PLUGIN_FOLDER)


def read_config(path=None):
    cfg = configparser.ConfigParser()
    cfg.read(path or config_path())
    if not cfg.has_section("NETATMO"):
        cfg.add_section("NETATMO")
    defaults = {
        "ENABLED":"0", "USERNAME":"", "PASSWORD":"", "MINISERVER":"1",
        "UDPPORT":"5005", "LOCALTIME":"1", "INTERVAL":"5", "UDPENABLED":"1",
        "HEARTBEAT":"1", "HEARTBEAT_KEY":"Netatmo.Heartbeat", "HEARTBEAT_FAILURE_THRESHOLD":"3", "STALE_MINUTES":"15",
        "SEND_MODE":"all", "LOG_MAX_KB":"2560", "AUTH_MODE":"auto", "CHANGES_RESEND_MINUTES":"10",
        "STALE_VAL_TEMPERATURE":"-30",
        "STALE_VAL_HUMIDITY":"-1",
        "STALE_VAL_CO2":"300",
        "STALE_VAL_PRESSURE":"900",
        "STALE_VAL_NOISE":"-1",
        "STALE_VAL_RAIN":"-0.1",
        "STALE_VAL_WIND":"-1",
        "STALE_VAL_DIRECTION":"-1",
        "STALE_VAL_BATTERY":"-1",
        "STALE_VAL_RADIO":"-1",
        "STALE_VAL_TREND":"-2",
        "STALE_VAL_OTHER":"-1"
    }
    for k,v in defaults.items():
        if not cfg.has_option("NETATMO", k):
            cfg.set("NETATMO", k, v)
    return cfg


def atomic_write_text(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path), text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_json(path, obj, mode=0o600):
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), mode)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def status_path(): return os.path.join(data_dir(), "status.json")
def selection_path(): return os.path.join(lbpath("LBPCONFIG"), PLUGIN_FOLDER, "udp_selection.json")
def last_values_path(): return os.path.join(data_dir(), "last_udp_values.json")
def last_run_path(): return os.path.join(data_dir(), "last_success.txt")
def last_attempt_path(): return os.path.join(data_dir(), "last_attempt.txt")
def heartbeat_state_path(): return os.path.join(data_dir(), "heartbeat_state.json")
def lock_path(): return os.path.join(data_dir(), "worker.lock")
def scheduler_lock_path(): return os.path.join(data_dir(), "scheduler.lock")


def auth_path(): return os.path.join(data_dir(), "auth.json")


def load_auth():
    data = load_json(auth_path(), {})
    return data if isinstance(data, dict) else {}


def save_auth(auth):
    atomic_write_json(auth_path(), auth, 0o600)



def update_status(**kwargs):
    s = load_json(status_path(), {})
    s.update(kwargs)
    atomic_write_json(status_path(), s)


def miniserver_ip(cfg):
    raw = cfg.get("NETATMO", "MINISERVER", fallback="1").strip()
    msid = raw.replace("MINISERVER", "") if raw.upper().startswith("MINISERVER") else raw
    general_json = os.path.join(lbpath("LBSCONFIG"), "general.json")
    if os.path.exists(general_json):
        data = load_json(general_json, {})
        ms = data.get("Miniserver", {}).get(msid)
        if ms:
            return ms.get("Ipaddress") or ms.get("IPAddress"), ms.get("Name", "Miniserver " + msid)
    general_cfg = os.path.join(lbpath("LBSCONFIG"), "general.cfg")
    if os.path.exists(general_cfg):
        gc = configparser.ConfigParser(); gc.read(general_cfg)
        section = "MINISERVER" + msid
        if gc.has_section(section):
            return gc.get(section, "IPADDRESS", fallback=""), gc.get(section, "NAME", fallback=section)
    raise RuntimeError("Konfigurierter Miniserver wurde in der LoxBerry-Grundkonfiguration nicht gefunden")


def is_stale(ts, stale_minutes, now=None):
    try:
        ts = int(ts)
    except Exception:
        return True
    now = int(now or time.time())
    return ts <= 0 or now - ts > int(stale_minutes) * 60


def lox_time(epoch, localtime):
    epoch=int(epoch)
    if localtime:
        lt=time.localtime(epoch)
        epoch += getattr(lt, "tm_gmtoff", 0)
    return epoch - LOX_EPOCH


def normalize_value(sensor, raw, localtime=False):
    low=sensor.lower()
    if low in ("time_utc","date_min_temp","date_max_temp","date_max_wind_str"):
        return str(lox_time(raw, localtime))
    if low in ("pressure_trend","temp_trend"):
        return {"up":"1","down":"-1","stable":"0"}.get(str(raw).lower(), str(raw))
    if isinstance(raw, bool):
        return "1" if raw else "0"
    return str(raw)


def stale_replacement(sensor, cfg):
    """Return a numeric Loxone-safe type-specific substitute, or None for timestamps.

    No changes to the published key naming or boolean wire format.
    """
    name = str(sensor).lower()
    if name in {"time_utc", "date_min_temp", "date_max_temp", "date_max_wind_str"}:
        return None  # Never invent event timestamps
    if name == "reachable":
        return "0"  # Digital always 1/0
    if name in {"temp_trend", "pressure_trend"}:
        kind = "TREND"
    elif name in {"temperature", "min_temp", "max_temp"}:
        kind = "TEMPERATURE"
    elif name == "humidity":
        kind = "HUMIDITY"
    elif name == "co2":
        kind = "CO2"
    elif name in {"pressure", "absolutepressure"}:
        kind = "PRESSURE"
    elif name == "noise":
        kind = "NOISE"
    elif name in {"rain", "sum_rain_1", "sum_rain_24"}:
        kind = "RAIN"
    elif name in {"windstrength", "guststrength", "max_wind_str"}:
        kind = "WIND"
    elif name in {"windangle", "gustangle", "max_wind_angle"}:
        kind = "DIRECTION"
    elif name == "battery_percent":
        kind = "BATTERY"
    elif name in {"wifi_status", "rf_status"}:
        kind = "RADIO"
    else:
        kind = "OTHER"
    value = cfg.get("NETATMO", "STALE_VAL_" + kind)
    import re
    if not re.fullmatch(r"-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", value.strip()):
        raise ValueError("Ungültiger numerischer Ersatzwert für " + kind)
    return value.strip()


def plugin_log_event(cfg, level, message):
    """Use the same bounded plugin log for the independent minute scheduler."""
    import logging
    from logging.handlers import RotatingFileHandler
    try:
        kb = max(256, min(10240, int(cfg.get("NETATMO", "LOG_MAX_KB", fallback="2560"))))
    except (TypeError, ValueError):
        kb = 2560
    path = os.path.join(log_dir(), "netatmo-weather-connect.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=kb*1024, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger = logging.getLogger("netatmo.scheduler.event")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    try:
        logger.log(level, "%s", message)
    finally:
        logger.removeHandler(handler)
        handler.close()


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as handle:
            return handle.read().strip()
    except OSError:
        return ""  # Missing /proc is fine in a test environment


def last_udp_sent_path():
    return os.path.join(data_dir(), "last_udp_sent.json")


def safe_key_part(v):
    # Preserve legacy names; only strip UDP control characters.
    return str(v).replace("\r", "").replace("\n", "").replace("\x00", "")


def udp_message(home, module, sensor, value):
    return f"{safe_key_part(home)}.{safe_key_part(module)}.{safe_key_part(sensor)}={value}"


class UdpSender:
    def __init__(self, ip, port):
        self.ip = ip
        self.port = int(port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, message):
        data = message.encode("utf-8")
        sent = self.sock.sendto(data, (self.ip, self.port))
        if sent != len(data):
            raise RuntimeError(f"UDP unvollständig gesendet: {sent}/{len(data)} Bytes")

    def close(self):
        self.sock.close()


def send_udp(message, ip, port):
    sender = UdpSender(ip, port)
    try:
        sender.send(message)
    finally:
        sender.close()


def load_selection():
    return load_json(selection_path(), {})


def save_selection(selection):
    atomic_write_json(selection_path(), selection)


def selection_for(key, discovered, selection=None):
    sel = selection if selection is not None else load_selection()
    if key not in sel:
        sel[key] = True
        if selection is None:
            save_selection(sel)
    discovered[key] = bool(sel.get(key, True))
    return bool(sel.get(key, True))


def save_discovered(discovered):
    atomic_write_json(os.path.join(data_dir(), "discovered_udp.json"), discovered)


def _pid_alive(pid):
    try:
        pid = int(pid)
        if pid <= 0:
            return False
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # A process that exists but belongs to another user is still alive.
        return True
    except Exception:
        return False


def _acquire_pid_lock(path, max_age=86400):
    """Atomically acquire a PID lock. Remove it only if its owner is gone."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                os.write(fd, (str(os.getpid()) + "\n").encode("ascii"))
            finally:
                os.close(fd)
            return True
        except FileExistsError:
            try:
                with open(path, "r", encoding="ascii", errors="ignore") as f:
                    owner = int((f.read().strip() or "0").split()[0])
            except Exception:
                owner = 0
            if owner and _pid_alive(owner):
                return False
            # Owner is gone or lock is malformed. Remove only a stale orphan.
            try:
                age = time.time() - os.path.getmtime(path)
            except OSError:
                continue
            if owner == 0 and age < max_age:
                return False
            try:
                os.unlink(path)
            except FileNotFoundError:
                continue
            except OSError:
                return False
    return False


def _release_pid_lock(path):
    """Release only a lock owned by the current process."""
    try:
        with open(path, "r", encoding="ascii", errors="ignore") as f:
            owner = int((f.read().strip() or "0").split()[0])
        if owner == os.getpid():
            os.unlink(path)
    except (FileNotFoundError, OSError, ValueError):
        pass


def worker_lock():
    return _acquire_pid_lock(lock_path())


def unlock_worker():
    _release_pid_lock(lock_path())


def scheduler_lock():
    return _acquire_pid_lock(scheduler_lock_path(), max_age=300)


def unlock_scheduler():
    _release_pid_lock(scheduler_lock_path())
