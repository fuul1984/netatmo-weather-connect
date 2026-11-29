#!/usr/bin/env python3
import os, subprocess, sys, time, logging
from netatmo_lib import *

def main():
    if not scheduler_lock():
        return 0
    try:
        cfg=read_config()
        if cfg.get("NETATMO","ENABLED") != "1":
            update_status(plugin_enabled=False,state="deaktiviert",next_run=None)
            return 0
        interval=max(1,int(cfg.get("NETATMO","INTERVAL"))) * 60
        # Independent heartbeat on every minute tick; no API call for this.
        if cfg.get("NETATMO", "HEARTBEAT") == "1" and cfg.get("NETATMO", "UDPENABLED") == "1":
            try:
                hb_status = load_json(status_path(), {})
                failures = load_json(heartbeat_state_path(), {})
                limit = max(1, int(cfg.get("NETATMO", "HEARTBEAT_FAILURE_THRESHOLD", fallback="3")))
                consecutive = int(failures.get("consecutive_failures", 0))
                last_success = int(hb_status.get("last_success") or 0)
                now_hb = int(time.time())
                # Missing/delayed API cycles must not leave the heartbeat at 1 indefinitely.
                recent = last_success > 0 and now_hb - last_success <= interval * (limit + 1)
                good = recent and consecutive < limit and hb_status.get("state") != "deaktiviert"
                target, _ = miniserver_ip(cfg)
                key = cfg.get("NETATMO", "HEARTBEAT_KEY", fallback="Netatmo.Heartbeat")
                if not target:
                    raise RuntimeError("Miniserver-IP für Heartbeat fehlt")
                send_udp(key + "=" + ("1" if good else "0"), target, int(cfg.get("NETATMO", "UDPPORT")))
                update_status(heartbeat_state=1 if good else 0, heartbeat_last_sent=now_hb,
                              heartbeat_failures=consecutive, heartbeat_failure_threshold=limit,
                              last_udp=now_hb)
                plugin_log_event(cfg, logging.INFO, "UDP gesendet: " + key + "=" + ("1" if good else "0"))
            except Exception as exc:
                # Do not stop a due data poll because a heartbeat send failed.
                try:
                    plugin_log_event(cfg, logging.ERROR, "Heartbeat-Versand fehlgeschlagen: " + str(exc))
                except Exception:
                    print("Netatmo Heartbeat-Versand fehlgeschlagen", file=sys.stderr)
        last=0
        try:
            with open(last_attempt_path(),"r") as f: last=int(f.read().strip())
        except Exception: pass
        now=int(time.time()); due=(last==0 or now-last>=max(1,interval-3)); next_run=now if due else last+interval
        update_status(next_run=next_run,scheduler_last=now)
        if not due: return 0

        # Reserve this interval before starting the worker. This prevents a second
        # scheduler process from deciding that the same run is due. The worker
        # writes the timestamp again immediately after acquiring its own lock.
        atomic_write_text(last_attempt_path(), str(now))
        worker=os.path.join(data_dir(),"netatmo.py")
        logfile=os.path.join(log_dir(),"netatmo-weather-connect.log")
        return subprocess.call([sys.executable,worker,"--configfile",config_path(),"--logfile",logfile,"--source","scheduler"])
    finally:
        unlock_scheduler()

if __name__=="__main__": sys.exit(main())
