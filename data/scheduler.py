#!/usr/bin/env python3
import os, subprocess, sys, time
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
        last=0
        try:
            with open(last_attempt_path(),"r") as f: last=int(f.read().strip())
        except Exception: pass
        now=int(time.time()); due=(last==0 or now-last>=interval); next_run=now if due else last+interval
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
