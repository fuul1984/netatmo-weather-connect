"""Real Config::Simple, synthetic CGI/LoxBerry host; no live account or network."""
import json, os, pathlib, shutil, stat, subprocess, tempfile, unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
FOLDER='netatmo-weather-connect'

class CgiSecurity(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.root=pathlib.Path(self.t.name);self.stubs=self.root/'stubs';self.stubs.mkdir()
        # Only emulate request parameters and LoxBerry hosting; Config::Simple is real.
        (self.stubs/'CGI.pm').write_text('''package CGI; use Exporter 'import'; use JSON::PP; our @EXPORT_OK=qw(param header); our %EXPORT_TAGS=(standard=>[qw(param header)]); my $p=decode_json($ENV{TEST_PARAMS}||'{}'); sub param {return $p->{$_[0]}} sub header {return "Content-Type: text/html\\n\\n"} 1;''')
        (self.stubs/'File').mkdir();(self.stubs/'File/HomeDir.pm').write_text('package File::HomeDir; sub my_home {return $ENV{TEST_HOME}} 1;')
        (self.stubs/'HTML').mkdir();(self.stubs/'HTML/Entities.pm').write_text('''package HTML::Entities; use Exporter 'import'; our @EXPORT_OK=qw(encode_entities); sub encode_entities {my $s=$_[0];$s=~s/&/&amp;/g;$s=~s/</&lt;/g;$s=~s/>/&gt;/g;$s=~s/"/&quot;/g;return $s} 1;''')
        self.env=dict(os.environ,TEST_HOME=str(self.root),PERL5LIB=str(self.stubs)+os.pathsep+os.getenv('PERL5LIB',''))
        real=subprocess.run(['perl','-MConfig::Simple','-e','print $Config::Simple::VERSION'],env=self.env,capture_output=True,text=True)
        if real.returncode or not real.stdout.strip():self.skipTest('Reales Config::Simple nicht installiert')
        self.cfg=self.root/'config/plugins'/FOLDER;self.data=self.root/'data/plugins'/FOLDER
        self.cfg.mkdir(parents=True);self.data.mkdir(parents=True)
        (self.root/'config/system').mkdir();(self.root/'config/system/general.cfg').write_text('[BASE]\nLANG=de\nMINISERVERS=1\n[MINISERVER1]\nNAME=Test\nIPADDRESS=127.0.0.1\n')
        self.config=self.cfg/'netatmo.cfg';shutil.copy(ROOT/'config/netatmo.cfg',self.config)
        self.csrf='a'*64;(self.data/'csrf_token').write_text(self.csrf)
        self.cgi=self.root/'index.cgi';self.cgi.write_text((ROOT/'webfrontend/htmlauth/index.cgi').read_text().replace('REPLACEBYSUBFOLDER',FOLDER))
        self.params=dict(page='settings',save='1',csrf=self.csrf,miniserver='1',udpport='5012',interval='5',stale='15',heartbeat_failure_threshold='3',send_mode='all',log_level='INFO',enabled='1',udpenabled='1',heartbeat='1',localtime='1',client_id='testid',client_secret='TESTSECRET',refresh_token='TESTREFRESH')
    def run_cgi(self,params,method='POST'):
        env=dict(self.env,TEST_PARAMS=json.dumps(params),REQUEST_METHOD=method)
        res=subprocess.run(['perl',str(self.cgi)],env=env,capture_output=True,text=True,timeout=8)
        self.assertEqual(res.returncode,0,res.stderr)
        return res.stdout
    def test_save_success_private_and_no_secret_ui(self):
        out=self.run_cgi(self.params)
        self.assertIn('Einstellungen gespeichert.',out)
        self.assertNotIn('TESTSECRET',out);self.assertNotIn('TESTREFRESH',out)
        self.assertIn('UDPPORT=5012',self.config.read_text())
        self.assertEqual(json.loads((self.data/'auth.json').read_text())['refresh_token'],'TESTREFRESH')
        for p in (self.config,self.data/'auth.json'):
            self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600)
        self.assertEqual(list(self.data.glob('.nw-*')),[])
    def test_auth_write_failure_keeps_config_unchanged(self):
        (self.data/'auth.json').mkdir()
        before=self.config.read_bytes()
        out=self.run_cgi(self.params)
        self.assertIn('OAuth-Daten konnten nicht sicher gespeichert werden.',out)
        self.assertEqual(before,self.config.read_bytes())
        self.assertEqual(list(self.data.glob('.nw-*')),[])
    def test_get_and_bad_csrf_not_mutated(self):
        before=self.config.read_bytes()
        self.run_cgi(self.params,method='GET')
        self.assertEqual(before,self.config.read_bytes());self.assertFalse((self.data/'auth.json').exists())
    def test_upgrade_guard_blocks_settings_and_manual_sync(self):
        guard=self.data.parent/('.'+FOLDER+'.upgrade')
        guard.write_text('test-upgrade\n')
        before=self.config.read_bytes()
        self.assertIn('Plugin-Update',self.run_cgi(self.params))
        self.assertIn('Plugin-Update',self.run_cgi(dict(page='sync',run='1',csrf=self.csrf)))
        self.assertEqual(before,self.config.read_bytes())
        self.assertFalse((self.data/'auth.json').exists())
        self.run_cgi(dict(self.params,csrf='wrong'))
        self.assertEqual(before,self.config.read_bytes());self.assertFalse((self.data/'auth.json').exists())
    def test_udp_selection_write_preserves_other_keys(self):
        key='Haus.Büro.Temperature'
        (self.cfg/'udp_selection.json').write_text(json.dumps({key:True,'Other.Old.Temp':False}))
        (self.data/'discovered_udp.json').write_text(json.dumps({key:True}))
        out=self.run_cgi(dict(page='udp',save_udp='1',csrf=self.csrf,**{'u_'+key.encode().hex():'0'}))
        self.assertIn('UDP-Auswahl gespeichert.',out)
        self.assertEqual(json.loads((self.cfg/'udp_selection.json').read_text()),{key:False,'Other.Old.Temp':False})

if __name__=='__main__': unittest.main()
