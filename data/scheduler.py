#!/usr/bin/env python3
import logging
import os
import subprocess
import sys
import time

from netatmo_lib import (
    WORKER_TIMEOUT, atomic_write_json, atomic_write_text, config_path, data_dir,
    heartbeat_state_path, last_attempt_path, load_json, log_dir, miniserver_ip,
    plugin_log_event, read_config, heartbeat_key, scheduler_lock, send_udp, status_path, unlock_scheduler,
    unlock_worker, update_status, worker_lock, upgrade_in_progress,
)


def send_heartbeat(cfg, interval):
    hb_status = load_json(status_path(), {})
    failures = load_json(heartbeat_state_path(), {})
    limit = max(1, min(20, int(cfg.get("NETATMO", "HEARTBEAT_FAILURE_THRESHOLD", fallback="3"))))
    consecutive = int(failures.get("consecutive_failures", 0))
    last_success = int(hb_status.get("last_success") or 0)
    now = int(time.time())
    recent = last_success > 0 and now - last_success <= interval * (limit + 1)
    good = recent and consecutive < limit and hb_status.get("state") != "deaktiviert"
    value = 1 if good else 0
    if not last_success:
        reason = "noch kein erfolgreicher Abruf"
    elif not recent:
        reason = f"letzter erfolgreicher Abruf vor {max(0, now-last_success)}s"
    elif consecutive >= limit:
        reason = f"API-Fehlerschwelle erreicht ({consecutive}/{limit})"
    elif hb_status.get("state") == "deaktiviert":
        reason = "Plugin bisher deaktiviert"
    else:
        reason = "API-Abruf innerhalb der Gültigkeit"
    target, _ = miniserver_ip(cfg)
    key = heartbeat_key(cfg)
    if not target:
        raise RuntimeError("Miniserver-IP für Heartbeat fehlt")
    send_udp(f"{key}={value}", target, int(cfg.get("NETATMO", "UDPPORT")))
    changed = hb_status.get("heartbeat_last_value") != value or hb_status.get("heartbeat_last_key") != key
    update_status(heartbeat_state=value, heartbeat_last_sent=now,
                  heartbeat_last_value=value, heartbeat_last_key=key,
                  heartbeat_failures=consecutive, heartbeat_failure_threshold=limit,
                  last_udp=now)
    level = logging.INFO if changed else logging.DEBUG
    plugin_log_event(cfg, level, f"Heartbeat UDP gesendet: {key}={value} ({reason})")


def recover_abandoned_worker(cfg):
    # If an external SIGKILL/timeout prevented the worker's finally block,
    # identify the abandoned run by the kernel lock, not by PID or file age alone.
    status = load_json(status_path(), {})
    now = int(time.time())
    if not status.get("worker_running"):
        return
    started = int(status.get("worker_started_at") or 0)
    if 0 <= now-started <= WORKER_TIMEOUT + 5:
        return
    if not worker_lock("scheduler"):
        return  # Never terminate or overrule a live holder.
    try:
        status = load_json(status_path(), {})
        if not status.get("worker_running"):
            return
        limit = max(1, min(20, int(cfg.get("NETATMO", "HEARTBEAT_FAILURE_THRESHOLD", fallback="3"))))
        error = "Worker ohne regulären Abschluss beendet (z. B. Zeitlimit oder Prozessabbruch)"
        atomic_write_json(heartbeat_state_path(), {"consecutive_failures": limit, "updated_at": now})
        update_status(worker_running=False, worker_finished_at=now, worker_exit_code=1,
                      state="fehler", api_ok=False, last_run=now, error=error,
                      heartbeat_failures=limit, heartbeat_failure_threshold=limit)
        plugin_log_event(cfg, logging.ERROR, error)
    finally:
        unlock_worker()


def main():
    if upgrade_in_progress():
        return 0
    cfg = read_config()
    if not scheduler_lock():
        plugin_log_event(cfg, logging.WARNING, "Scheduler läuft bereits – Start übersprungen")
        return 0
    try:
        if cfg.get("NETATMO", "ENABLED") != "1":
            update_status(plugin_enabled=False, state="deaktiviert", next_run=None)
            return 0
        interval = max(1, int(cfg.get("NETATMO", "INTERVAL"))) * 60
        recover_abandoned_worker(cfg)
        # Heartbeat every minute, even while a worker runs or waits for Netatmo.
        if cfg.get("NETATMO", "HEARTBEAT") == "1" and cfg.get("NETATMO", "UDPENABLED") == "1":
            try:
                send_heartbeat(cfg, interval)
            except Exception as exc:
                plugin_log_event(cfg, logging.ERROR, "Heartbeat-Versand fehlgeschlagen (" + type(exc).__name__ + ")")
        last = 0
        try:
            with open(last_attempt_path(), "r") as f:
                last = int(f.read().strip())
        except (OSError, ValueError):
            pass
        now = int(time.time())
        due = last == 0 or now < last or now-last >= max(1, interval-3)
        update_status(next_run=now + interval if due else last+interval, scheduler_last=now)
        if not due:
            return 0

        # Reserve the interval under the scheduler lock. No aggressive retries.
        atomic_write_text(last_attempt_path(), str(now))
        worker = os.path.join(data_dir(), "netatmo.py")
        logfile = os.path.join(log_dir(), "netatmo-weather-connect.log")
        # One short-lived detached job, not a daemon. The worker owns its own
        # kernel lock. A hard process deadline bounds even stuck DNS/I/O calls.
        subprocess.Popen(
            ["/usr/bin/timeout", "--kill-after=5s", f"{WORKER_TIMEOUT}s",
             sys.executable, worker, "--configfile", config_path(), "--logfile", logfile, "--source", "scheduler"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
        plugin_log_event(cfg, logging.DEBUG, "Scheduler: Worker ausgelöst")
        return 0
    except Exception as exc:
        plugin_log_event(cfg, logging.ERROR, "Scheduler-Fehler (" + type(exc).__name__ + ")")
        return 1
    finally:
        unlock_scheduler()


if __name__ == "__main__":
    sys.exit(main())
