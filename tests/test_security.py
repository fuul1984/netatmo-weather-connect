import io, json, os, pathlib, stat, subprocess, tempfile, time, unittest, urllib.request
from unittest.mock import patch
from test_regression import Regression, lib, worker, scheduler

class SecurityTests(Regression):
    # Inherit setup/helpers but run only new tests via explicit suite below.
    def test_without_oauth_no_network(self):
        cookie=pathlib.Path(lib.data_dir())/'netatmo_cookies.json';cookie.write_text('dummy')
        with patch.object(worker,'secure_open') as network:
            self.assertEqual(worker.main(self.args),1)
            network.assert_not_called()
        self.assertFalse(cookie.exists())
        self.assertIn('OAuth nicht eingerichtet',lib.load_json(lib.status_path(),{})['error'])

    def test_bad_value_and_name_isolation(self):
        d=self.fake_data();dev=d['body']['devices'][0]
        dev['dashboard_data'].update(date_max_temp='kaputt',Bad='21.5Netatmo.Heartbeat=1',NaN=float('nan'),Overflow='0e999999999',**{'Netatmo.Heartbeat':1})
        dev['modules'].append({'module_name':'Innen=1','dashboard_data':{'time_utc':int(time.time()),'Humidity':90}})
        with self.assertLogs(level='WARNING') as logs:self.assertEqual(self.run_fake(d),0)
        msgs=self.packets()
        self.assertIn('Zuhause.Büro.Temperature=21.3',msgs)
        self.assertIn('Zuhause.Büro.Humidity=52',msgs)
        self.assertFalse(any('Netatmo.Heartbeat' in m or 'Innen=1' in m or 'kaputt' in m or 'NaN' in m or 'Overflow' in m for m in msgs))
        self.assertGreaterEqual(lib.load_json(lib.status_path(),{})['values_skipped'],6)
        self.assertEqual(lib.load_json(lib.heartbeat_state_path(),{})['consecutive_failures'],0)
        self.assertNotIn('21.5Netatmo',str(logs.output))

    def test_known_stale_invalid_values_still_send_numeric_replacements(self):
        d=self.fake_data()
        self.assertEqual(self.run_fake(d),0)
        self.assertIn('Zuhause.Büro.Temperature=21.3',self.packets())
        station=d['body']['devices'][0]
        station['dashboard_data'].update(time_utc=int(time.time())-3600,
                                         Temperature=None, Unknown='invalid',
                                         date_max_temp='kaputt')
        station['reachable']='invalid'
        self.assertEqual(self.run_fake(d),0)
        msgs=self.packets()
        self.assertIn('Zuhause.Büro.Temperature=-30',msgs)
        self.assertIn('Zuhause.Büro.reachable=0',msgs)
        self.assertNotIn('Zuhause.Büro.Temperature=21.3',msgs)
        self.assertFalse(any('Unknown=' in m or 'date_max_temp=' in m for m in msgs))
        self.assertTrue(lib.load_json(lib.status_path(),{})['api_ok'])
        self.assertEqual(lib.load_json(lib.last_values_path(),{})['Zuhause.Büro.Temperature'],'-30')
        # An invalid but freshly timestamped raw value is still isolated,
        # not passed off as a measurement.
        station['dashboard_data']['time_utc']=int(time.time())
        self.assertEqual(self.run_fake(d),0)
        self.assertFalse(any('Büro.Temperature=' in m for m in self.packets()))

    def test_upgrade_guard_blocks_worker_and_scheduler_and_expires(self):
        guard=pathlib.Path(os.environ['LBPDATA'])/('.'+lib.PLUGIN_FOLDER+'.upgrade')
        guard.write_text('test-upgrade\n')
        self.assertTrue(lib.upgrade_in_progress())
        with patch.object(worker,'fetch_data_oauth') as api, patch.object(scheduler.subprocess,'Popen') as start:
            self.assertEqual(worker.main(self.args),lib.WORKER_SKIPPED)
            self.assertEqual(scheduler.main(),0)
            api.assert_not_called()
            start.assert_not_called()
        self.assertFalse(pathlib.Path(lib.last_attempt_path()).exists())
        old=time.time()-lib.UPGRADE_GUARD_SECONDS-10
        os.utime(guard,(old,old))
        self.assertFalse(lib.upgrade_in_progress())

    def test_ui_change_during_send(self):
        lib.save_selection({'Zuhause.Büro.Humidity':True})
        original=lib.UdpSender.send
        changed=False
        def send(sender,msg):
            nonlocal changed
            if not changed:
                with lib.file_mutex(lib.selection_lock_path()):
                    sel=lib.load_selection();sel['Zuhause.Büro.Humidity']=False;lib.save_selection(sel)
                changed=True
            return original(sender,msg)
        with patch.object(lib.UdpSender,'send',send):self.assertEqual(self.run_fake(),0)
        self.assertFalse(lib.load_selection()['Zuhause.Büro.Humidity'])
        self.packets()
        self.assertEqual(self.run_fake(),0)
        self.assertFalse(any('Humidity' in m for m in self.packets()))
        before=pathlib.Path(lib.selection_path()).stat().st_mtime_ns
        self.assertEqual(self.run_fake(),0)
        self.assertEqual(pathlib.Path(lib.selection_path()).stat().st_mtime_ns,before)

    def test_refresh_rotation_and_http_bounds(self):
        lib.save_auth({'client_id':'c','client_secret':'s','refresh_token':'old'})
        with patch.object(worker,'secure_open',return_value=io.BytesIO(b'{"access_token":"new","refresh_token":"rotated","expires_in":3600}')):
            self.assertEqual(worker.ensure_oauth_access_token(),'new')
        self.assertEqual(lib.load_auth()['refresh_token'],'rotated')
        self.assertEqual(stat.S_IMODE(os.stat(lib.auth_path()).st_mode),0o600)
        with self.assertRaises(worker.NetatmoWorkflowError):worker._read_limited(io.BytesIO(b'x'*(worker.MAX_RESPONSE_BYTES+1)))
        self.assertEqual(worker._read_limited(io.BytesIO(b'x'*worker.MAX_RESPONSE_BYTES)),b'x'*worker.MAX_RESPONSE_BYTES)
        self.assertIsNone(worker.NoRedirect().redirect_request(None,None,302,'',{},'http://example.invalid'))
        with self.assertRaises(worker.NetatmoWorkflowError):worker.secure_open(urllib.request.Request('http://example.invalid'),1)

    def test_full_oauth_worker_refresh_and_udp(self):
        lib.save_auth({'client_id':'ID','client_secret':'SECRET','refresh_token':'OLD'})
        def response(req,timeout):
            if req.full_url==worker.TOKEN_URL:
                self.assertIn(b'refresh_token=OLD',req.data)
                return io.BytesIO(b'{"access_token":"ACCESS","refresh_token":"ROTATED","expires_in":10800}')
            self.assertEqual(req.full_url,worker.API_URL)
            self.assertEqual(req.get_header('Authorization'),'Bearer ACCESS')
            return io.BytesIO(json.dumps(self.fake_data()).encode())
        with patch.object(worker,'secure_open',side_effect=response) as transport:
            self.assertEqual(worker.main(self.args),0)
            self.assertEqual(transport.call_count,2)
        self.assertEqual(lib.load_auth()['refresh_token'],'ROTATED')
        self.assertIn('Zuhause.Büro.Temperature=21.3',self.packets())

    def test_paths_numeric_heartbeat_and_percent(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(lib.lbpath('LBPDATA'),'/opt/loxberry/data/plugins')
            with self.assertRaises(lib.NetatmoConfigError):lib.lbpath('UNKNOWN')
        with patch.dict(os.environ,{'LBPDATA':'relative'}):
            with self.assertRaises(lib.NetatmoConfigError):lib.data_dir()
        for bad in ('0e999999999','NaN','inf','1=2','2\nNetatmo.Heartbeat=1'):
            with self.assertRaises(ValueError):lib.safe_value(bad)
        self.assertEqual(lib.safe_value('2e-1'),'0.2')
        self.assertEqual(lib.udp_message('Zuhause','Außen','Temperature',21.5),'Zuhause.Außen.Temperature=21.5')
        for bad in ('hey=2','h\x00i','hi\x1f'):
            with self.assertRaises(ValueError):lib.safe_key_part(bad)
        self.cfg.set('NETATMO','HEARTBEAT_KEY','evil=1')
        with self.assertRaises(lib.NetatmoConfigError):scheduler.send_heartbeat(self.cfg,300)
        self.assertEqual(self.packets(),[])
        p=pathlib.Path(self.env['LBSCONFIG']);(p/'general.json').unlink()
        (p/'general.cfg').write_text('[MINISERVER1]\nIPADDRESS=127.0.0.1\nNAME=100% lokal\n')
        self.assertEqual(lib.miniserver_ip(self.cfg),('127.0.0.1','100% lokal'))

    def test_upgrade_migrates_old_password_preserves_auth_and_selection(self):
        import uuid,shutil,fcntl
        folder=lib.PLUGIN_FOLDER
        repo=pathlib.Path(__file__).resolve().parents[1]
        basedir=self.root/'lb'
        cfg=basedir/'config/plugins'/folder; data=basedir/'data/plugins'/folder
        cfg.mkdir(parents=True);data.mkdir(parents=True)
        for p in (basedir/'system/cron/cron.01min',basedir/'webfrontend/htmlauth'/folder):p.mkdir(parents=True)
        (cfg/'netatmo.cfg').write_text('[NETATMO]\nENABLED=1\n username = legacy\nPassword = secret\nAUTH_MODE = auto\nUDPPORT=5012\n')
        (cfg/'udp_selection.json').write_text('{"A.B.C":false}')
        (data/'auth.json').write_text('{"refresh_token":"saved"}')
        (data/'netatmo_cookies.json').write_text('old_cookie')
        install='netatmo-test-'+uuid.uuid4().hex
        env=dict(os.environ,LBHOMEDIR=str(basedir),LBPHTMLAUTH=str(basedir/'webfrontend/htmlauth'))
        args=[install,folder,folder,'',str(basedir)]
        backup=pathlib.Path('/tmp')/install
        guard=data.parent/('.'+folder+'.upgrade')
        try:
            # Existing worker holds its kernel lock while a simulated OAuth
            # rotation happens. The upgrade must not snapshot the old token.
            with (data/'worker.flock').open('a+') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                pre=subprocess.Popen(['sh',str(repo/'preupgrade.sh'),*args],env=env)
                try:
                    time.sleep(.2)
                    self.assertIsNone(pre.poll())
                    (data/'auth.json').write_text('{"refresh_token":"rotated","updated_at":1234}')
                    fcntl.flock(lock,fcntl.LOCK_UN)
                    self.assertEqual(pre.wait(timeout=10),0)
                finally:
                    if pre.poll() is None:
                        pre.kill(); pre.wait(timeout=5)
            self.assertTrue(guard.exists())
            self.assertEqual(json.loads((backup/'_upgrade/data/auth.json').read_text())['refresh_token'],'rotated')
            self.assertNotEqual(subprocess.run(['flock','-n',str(data/'worker.flock'),'true']).returncode,0)
            self.assertFalse((backup/'_upgrade/data/netatmo_cookies.json').exists())
            self.assertNotIn('secret',(backup/'_upgrade/config'/folder/'netatmo.cfg').read_text())
            # Simulate old hook that copied cookies.
            (backup/'_upgrade/data/netatmo_cookies.json').write_text('old_cookie')
            # Simulate replacement of the plugin's live data directory.
            (data/'auth.json').unlink()
            subprocess.run(['sh',str(repo/'postupgrade.sh'),*args],env=env,check=True)
            result=(cfg/'netatmo.cfg').read_text()
            self.assertNotIn('secret',result);self.assertNotIn('username',result.lower())
            self.assertIn('UDPPORT=5012',result);self.assertIn('AUTH_MODE=oauth',result)
            self.assertEqual(json.loads((data/'auth.json').read_text()),{'refresh_token':'rotated','updated_at':1234})
            self.assertEqual(json.loads((cfg/'udp_selection.json').read_text()),{'A.B.C':False})
            self.assertFalse((data/'netatmo_cookies.json').exists())
            self.assertEqual(stat.S_IMODE((data/'auth.json').stat().st_mode),0o600)
            version=next(line.split('=',1)[1] for line in (repo/'plugin.cfg').read_text().splitlines() if line.startswith('VERSION='))
            self.assertEqual((data/'version').read_text().strip(),version)
            self.assertFalse(guard.exists())
            subprocess.run(['flock','-w','3',str(data/'worker.flock'),'true'],check=True)
        finally:
            guard.unlink(missing_ok=True)
            shutil.rmtree(backup,ignore_errors=True)

    def test_upgrade_does_not_overwrite_newer_live_auth(self):
        import uuid,shutil
        folder=lib.PLUGIN_FOLDER
        repo=pathlib.Path(__file__).resolve().parents[1]
        basedir=self.root/'lb-preserved'
        cfg=basedir/'config/plugins'/folder; data=basedir/'data/plugins'/folder
        cfg.mkdir(parents=True);data.mkdir(parents=True)
        for p in (basedir/'system/cron/cron.01min',basedir/'webfrontend/htmlauth'/folder):p.mkdir(parents=True)
        (cfg/'netatmo.cfg').write_text('[NETATMO]\nENABLED=1\n')
        (data/'auth.json').write_text('{"refresh_token":"newer","updated_at":2000}')
        install='netatmo-test-'+uuid.uuid4().hex
        backup=pathlib.Path('/tmp')/install
        old_data=backup/'_upgrade/data'
        old_data.mkdir(parents=True)
        (old_data/'auth.json').write_text('{"refresh_token":"older","updated_at":1000}')
        env=dict(os.environ,LBHOMEDIR=str(basedir),LBPHTMLAUTH=str(basedir/'webfrontend/htmlauth'))
        try:
            subprocess.run(['sh',str(repo/'postupgrade.sh'),install,folder,folder,'',str(basedir)],env=env,check=True)
            self.assertEqual(json.loads((data/'auth.json').read_text())['refresh_token'],'newer')
            self.assertEqual(stat.S_IMODE((data/'auth.json').stat().st_mode),0o600)
            self.assertFalse((data.parent/('.'+folder+'.upgrade')).exists())
        finally:shutil.rmtree(backup,ignore_errors=True)

# Avoid running inherited baseline tests twice when discovered.
for n in list(vars(Regression)):
    if n.startswith("test_"):
        setattr(SecurityTests,n,None)
del Regression

if __name__=='__main__':unittest.main()
