import unittest, tempfile, os, sys, time, pathlib, subprocess, logging, socket, configparser
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str((pathlib.Path(__file__).resolve().parents[1] / "data").resolve()))
import netatmo_lib as lib, netatmo as worker, scheduler

class Regression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.env = {k:str(self.root/k) for k in ('LBPDATA','LBPCONFIG','LBPLOG','LBSCONFIG')}
        self.ep=patch.dict(os.environ,self.env)
        self.ep.start()
        for p in self.env.values(): pathlib.Path(p).mkdir()
        pathlib.Path(lib.data_dir()).mkdir()
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1',0))
        self.sock.settimeout(.08)
        self.cfg=lib.read_config()
        self.cfg.set('NETATMO','ENABLED','1')
        self.cfg.set('NETATMO','UDPPORT',str(self.sock.getsockname()[1]))
        self.cfg.set('NETATMO','LOG_MAX_KB','256')
        self.writecfg()
        lib.atomic_write_json(os.path.join(self.env['LBSCONFIG'],'general.json'),{'Miniserver':{'1':{'Ipaddress':'127.0.0.1'}}})
        self.args=SimpleNamespace(configfile=lib.config_path(), source='manual')
        self.logfile=os.path.join(lib.log_dir(),'netatmo-weather-connect.log')
    def tearDown(self):
        lib.unlock_worker();lib.unlock_scheduler()
        self.sock.close();self.ep.stop();self.tmp.cleanup()
    def writecfg(self):
        path=pathlib.Path(lib.config_path()); path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('w') as f:self.cfg.write(f)
    def packets(self):
        out=[]
        while True:
            try:out.append(self.sock.recv(8192).decode())
            except socket.timeout:return out
    def fake_data(self):
        now=int(time.time())
        return {'body':{'devices':[{'home_name':'Zuhause','module_name':'Büro','reachable':True,'dashboard_data':{'time_utc':now,'Temperature':21.3,'Humidity':52},'modules':[{'module_name':'Außen','reachable':True,'dashboard_data':{'time_utc':now-3600,'Temperature':10.5}}]}]}}
    def run_fake(self, data=None, side_effect=None):
        with patch.object(worker,'oauth_configured',return_value=True),patch.object(worker,'fetch_data_oauth',return_value=data or self.fake_data(),side_effect=side_effect):
            return worker.main(self.args)
    def test_stale_pid_and_malformed_pid_do_not_block(self):
        for value in (str(os.getppid()),'corrupt','99999999'):
            pathlib.Path(lib.lock_path()).write_text(value)
            self.assertTrue(lib.worker_lock())
            lib.unlock_worker()
    def test_exclusive_lock_released_after_kill(self):
        code='import sys,time;sys.path.insert(0,sys.argv[1]);import netatmo_lib as l;assert l.worker_lock("manual");print("locked",flush=True);time.sleep(60)'
        proc=subprocess.Popen([sys.executable,'-c',code,str((pathlib.Path(__file__).resolve().parents[1] / "data").resolve())],stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),'locked')
            self.assertFalse(lib.worker_lock())
            self.assertIn(str(proc.pid),lib.worker_lock_diagnostic())
            proc.kill();proc.wait(timeout=5)
            self.assertTrue(lib.worker_lock())
        finally:
            if proc.poll() is None: proc.kill();proc.wait()
            proc.stdout.close()
    def test_legacy_active_worker_not_overridden(self):
        p=pathlib.Path(lib.data_dir())/'netatmo.py'
        p.write_text('import time;time.sleep(60)')
        proc=subprocess.Popen([sys.executable,str(p)])
        try:
            pathlib.Path(lib.lock_path()).write_text(str(proc.pid))
            for _ in range(100):
                if lib._legacy_owner(lib.lock_path(),'netatmo.py'):break
                time.sleep(.01)
            self.assertFalse(lib.worker_lock())
            proc.kill();proc.wait(timeout=3)
            self.assertTrue(lib.worker_lock())
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
    def test_parallel_worker_status_and_nonzero(self):
        self.assertTrue(lib.worker_lock('direct'))
        self.assertEqual(self.run_fake(),lib.WORKER_SKIPPED)
        self.assertEqual(self.packets(),[])
    def test_values_unicode_selection_boolean_and_stale(self):
        lib.save_selection({'Zuhause.Büro.Humidity':False})
        with self.assertLogs(level='INFO') as cm:
            self.assertEqual(self.run_fake(),0)
        msgs=self.packets()
        self.assertIn('Zuhause.Büro.reachable=1',msgs)
        self.assertIn('Zuhause.Büro.Temperature=21.3',msgs)
        self.assertIn('Zuhause.Außen.reachable=0',msgs)
        self.assertIn('Zuhause.Außen.Temperature=-30',msgs)
        self.assertFalse(any('Humidity' in item for item in msgs))
        self.assertFalse(any('Außen.time_utc' in item for item in msgs))
        self.assertFalse(lib.load_selection()['Zuhause.Büro.Humidity'])
        status=lib.load_json(lib.status_path(),{})
        self.assertTrue(status['api_ok']);self.assertFalse(status['worker_running'])
        self.assertGreater(status['values_stale'],0)
        self.assertTrue(any('Worker erfolgreich:' in line for line in cm.output))
        self.assertTrue(any('Worker beendet' in line for line in cm.output))
        self.assertFalse(any('UDP gesendet: Zuhause' in line for line in cm.output))
    def test_temporary_api_failure_recovers_and_preserves_last_success(self):
        self.assertEqual(self.run_fake(),0)
        ok=lib.load_json(lib.status_path(),{})['last_success']
        for n in (1,2,3):
            self.assertEqual(self.run_fake(side_effect=worker.NetatmoTemporaryApiError('HTTP 503')),1)
            self.assertEqual(lib.load_json(lib.heartbeat_state_path(),{})['consecutive_failures'],n)
            self.assertEqual(lib.load_json(lib.status_path(),{})['last_success'],ok)
        self.assertEqual(self.run_fake(),0)
        self.assertEqual(lib.load_json(lib.heartbeat_state_path(),{})['consecutive_failures'],0)
    def test_invalid_config_releases_lock(self):
        self.cfg.set('NETATMO','UDPPORT','invalid')
        self.writecfg()
        self.assertEqual(self.run_fake(),1)
        self.assertTrue(lib.worker_lock())
    def test_deadline_updates_error_and_releases_lock(self):
        self.assertEqual(self.run_fake(side_effect=worker.WorkerDeadlineError('Zeitlimit erreicht')),1)
        status=lib.load_json(lib.status_path(),{})
        self.assertFalse(status['api_ok']);self.assertIn('Zeitlimit',status['error'])
        self.assertTrue(lib.worker_lock())
    def test_heartbeat_every_tick_logs_only_changes(self):
        lib.update_status(state='ok',last_success=int(time.time()))
        lib.atomic_write_json(lib.heartbeat_state_path(),{'consecutive_failures':0})
        scheduler.send_heartbeat(self.cfg,300)
        scheduler.send_heartbeat(self.cfg,300)
        lib.atomic_write_json(lib.heartbeat_state_path(),{'consecutive_failures':3})
        scheduler.send_heartbeat(self.cfg,300)
        self.assertEqual(self.packets(),['Netatmo.Heartbeat=1','Netatmo.Heartbeat=1','Netatmo.Heartbeat=0'])
        lines=pathlib.Path(self.logfile).read_text().splitlines()
        self.assertEqual(len(lines),2)
        self.assertIn('Fehlerschwelle',lines[-1])
        self.cfg.set('NETATMO','LOG_LEVEL','DEBUG')
        scheduler.send_heartbeat(self.cfg,300)
        self.assertIn('DEBUG',pathlib.Path(self.logfile).read_text().splitlines()[-1])
    def test_scheduler_not_waiting_and_interval_reservation(self):
        lib.update_status(state='ok',last_success=int(time.time()))
        with patch.object(scheduler.subprocess,'Popen') as popen:
            self.assertEqual(scheduler.main(),0)
            self.assertEqual(scheduler.main(),0)
            self.assertEqual(popen.call_count,1)
            command=popen.call_args.args[0]
            self.assertEqual(command[:3],['/usr/bin/timeout','--kill-after=5s','180s'])
            self.assertTrue(popen.call_args.kwargs['start_new_session'])
        self.assertEqual(self.packets(),['Netatmo.Heartbeat=1','Netatmo.Heartbeat=1'])
    def test_recover_abandoned_worker_never_override_live_lock(self):
        lib.update_status(state='ok',last_success=int(time.time()),worker_running=True,worker_started_at=int(time.time())-300)
        self.assertTrue(lib.worker_lock())
        scheduler.recover_abandoned_worker(self.cfg)
        self.assertTrue(lib.load_json(lib.status_path(),{})['worker_running'])
        lib.unlock_worker()
        scheduler.recover_abandoned_worker(self.cfg)
        s=lib.load_json(lib.status_path(),{})
        self.assertFalse(s['worker_running']);self.assertFalse(s['api_ok'])
    def test_scheduler_actually_launches_background_worker(self):
        script=pathlib.Path(lib.data_dir())/'netatmo.py'
        marker=pathlib.Path(lib.data_dir())/'started'
        done=pathlib.Path(lib.data_dir())/'done'
        script.write_text(f"import pathlib,time\npathlib.Path({str(marker)!r}).write_text('yes')\ntime.sleep(1)\npathlib.Path({str(done)!r}).write_text('yes')\n")
        lib.update_status(state='ok',last_success=int(time.time()))
        start=time.monotonic()
        self.assertEqual(scheduler.main(),0)
        self.assertLess(time.monotonic()-start,.8)
        self.assertEqual(scheduler.main(),0)
        self.assertEqual(self.packets(),['Netatmo.Heartbeat=1','Netatmo.Heartbeat=1'])
        for _ in range(200):
            if done.exists():break
            time.sleep(.01)
        self.assertTrue(marker.exists() and done.exists())
    def test_external_hard_timeout_releases_worker_lock(self):
        code='import sys,time,signal;sys.path.insert(0,sys.argv[1]);import netatmo_lib as l;signal.signal(signal.SIGTERM,signal.SIG_IGN);assert l.worker_lock();print("locked",flush=True);time.sleep(60)'
        p=subprocess.run(['/usr/bin/timeout','--kill-after=0.15s','0.3s',sys.executable,'-c',code,str((pathlib.Path(__file__).resolve().parents[1] / 'data').resolve())],capture_output=True,text=True,timeout=3)
        self.assertNotEqual(p.returncode,0)
        self.assertIn('locked',p.stdout)
        self.assertTrue(lib.worker_lock())
    def test_rotation_parallel_writers(self):
        code='import sys,logging;sys.path.insert(0,sys.argv[1]);import netatmo_lib as l;c=l.read_config();\nfor i in range(250): l.plugin_log_event(c,logging.INFO,sys.argv[2]+str(i).zfill(3)+" "+"x"*750)'
        data=str((pathlib.Path(__file__).resolve().parents[1] / 'data').resolve())
        procs=[subprocess.Popen([sys.executable,'-c',code,data,tag]) for tag in ('writerA','writerB')]
        for p in procs:self.assertEqual(p.wait(timeout=20),0)
        paths=[pathlib.Path(self.logfile),pathlib.Path(self.logfile+'.1')]
        self.assertTrue(all(p.exists() for p in paths))
        self.assertTrue(all(p.stat().st_size<=256*1024 for p in paths))
        lines=''.join(p.read_text() for p in paths).splitlines()
        self.assertEqual(len(lines),500)
        self.assertEqual(len(set(line.split(' INFO     ')[1][:10] for line in lines)),500)
    def test_status_concurrent_merge(self):
        code='import sys;sys.path.insert(0,sys.argv[1]);import netatmo_lib as l;\nfor i in range(30): l.update_status(**{sys.argv[2]:i})'
        data=str((pathlib.Path(__file__).resolve().parents[1] / 'data').resolve())
        ps=[subprocess.Popen([sys.executable,'-c',code,data,key]) for key in ('workerfield','schedulerfield')]
        for p in ps:self.assertEqual(p.wait(timeout=10),0)
        self.assertEqual(lib.load_json(lib.status_path(),{}),{'workerfield':29,'schedulerfield':29})
    def test_debug_and_oauth_secret_no_leak(self):
        lib.save_auth({'client_id':'fake','client_secret':'SECRET_X','refresh_token':'REFRESH_X','access_token':'ACCESS_X'})
        self.cfg.set('NETATMO','LOG_LEVEL','DEBUG');self.writecfg()
        with self.assertLogs(level='DEBUG') as cm:
            self.assertEqual(self.run_fake(),0)
            self.assertEqual(self.run_fake(side_effect=ValueError('ACCESS_X')),1)
        message='\n'.join(cm.output)
        self.assertIn('UDP gesendet:',message)
        for secret in ('SECRET_X','REFRESH_X','ACCESS_X'):self.assertNotIn(secret,message)

if __name__=='__main__':unittest.main(verbosity=2)
