#!/usr/bin/perl
use strict; use warnings;
use utf8;
no strict 'refs'; # required for LoxBerry template placeholders
use CGI qw/:standard/;
use Config::Simple;
use File::HomeDir;
use HTML::Entities qw(encode_entities);
use JSON::PP;
use Encode qw(encode_utf8);
use IO::Socket::INET;
use POSIX qw(strftime);
use Fcntl qw(O_RDWR O_CREAT O_NOFOLLOW :flock);
use File::Temp qw(tempfile);
use File::Basename qw(dirname);
umask 0077;

my $home=File::HomeDir->my_home;
our $psubfolder='REPLACEBYSUBFOLDER';
our $template_title='Netatmo Weather Connect';
our $lang='de';
my $systemcfg=Config::Simple->new("$home/config/system/general.cfg");
my $installfolder=$systemcfg ? ($systemcfg->param('BASE.INSTALLFOLDER') || $home) : $home;
$lang=$systemcfg ? ($systemcfg->param('BASE.LANG') || 'de') : 'de';
$lang =~ tr/a-z//cd; $lang=substr($lang,0,2);
$lang='de' unless -e "$installfolder/templates/system/$lang/header.html";
my $cfgfile="$home/config/plugins/$psubfolder/netatmo.cfg";
my $datafolder="$home/data/plugins/$psubfolder";
my $logfolder="$home/log/plugins/$psubfolder";
my $pluginfile="$home/system/plugins/$psubfolder/plugin.cfg";
# Do not write settings or launch a worker while files are being migrated.
my @upgrade_stat=stat("$home/data/plugins/.$psubfolder.upgrade");
if (@upgrade_stat && time-$upgrade_stat[9]>=-60 && time-$upgrade_stat[9]<600) {
  print header(-type=>'text/plain',-charset=>'UTF-8',-status=>'503 Service Unavailable');
  print "Plugin-Update laeuft. Bitte danach die Seite neu laden.\n";
  exit 0;
}
my $page=param('page') || 'status';
my $is_post=($ENV{REQUEST_METHOD}||'GET') eq 'POST';
my $msg=''; my $err='';

sub read_json { my($f,$def)=@_; return $def unless -e $f; local $/; open my $h,'<',$f or return $def; my $t=<$h>; close $h; my $v=eval{decode_json($t)}; return ref($v) eq 'HASH' ? $v : $def; }
# Secrets (auth.json) pass through here: create the temp file with 0600 from the start.
sub lock_file {
  my($f)=@_;
  sysopen(my $h,$f,O_RDWR|O_CREAT|O_NOFOLLOW,0600) or die "Sperre konnte nicht geöffnet werden";
  flock($h,LOCK_EX) or die "Sperre fehlgeschlagen";
  return $h;
}
sub write_text {
  my($f,$text)=@_; my($h,$tmp)=tempfile('.nw-XXXXXX',DIR=>dirname($f),UNLINK=>0);
  my $ok=eval {
    binmode($h,':raw') or die "Dateimodus";
    print {$h} $text or die "Schreibfehler";
    close($h) or die "Schreibfehler";
    rename($tmp,$f) or die "Datei konnte nicht ersetzt werden";
    1;
  };
  if (!$ok) { close($h); unlink($tmp); die "Datei konnte nicht sicher gespeichert werden"; }
}
sub write_json {
  my($f,$obj)=@_; write_text($f,JSON::PP->new->utf8->pretty->canonical->encode($obj));
}
sub save_config {
  my($conf,$f)=@_; my($h,$tmp)=tempfile('.nw-cfg-XXXXXX',DIR=>dirname($f),UNLINK=>0);
  close($h) or die "Konfiguration konnte nicht vorbereitet werden";
  my $ok=eval {
    $conf->write($tmp) or die "Konfiguration konnte nicht geschrieben werden";
    chmod(0600,$tmp)==1 or die "Dateirechte";
    rename($tmp,$f) or die "Konfiguration konnte nicht ersetzt werden";
    1;
  };
  if (!$ok) { unlink($tmp); die "Konfiguration konnte nicht sicher gespeichert werden"; }
}
sub esc { return encode_entities(defined $_[0] ? $_[0] : ''); }
# CGI form identifiers use ASCII only; JSON keys and UDP names stay unchanged.
sub udp_form_field { my ($key)=@_; return 'u_'.unpack('H*', encode_utf8($key)); }
sub fmt_time { my($v)=@_; return '—' unless $v && $v =~ /^\d+$/; return strftime('%d.%m.%Y %H:%M:%S',localtime($v)); }
sub fmt_age { my($v)=@_; return '—' unless $v; my $d=time-$v; return int($d).' s' if $d<60; return int($d/60).' min' if $d<3600; return sprintf('%.1f h',$d/3600); }

sub authfile { return "$datafolder/auth.json"; }
sub read_auth { my $a=read_json(authfile(),{}); return ref($a) eq "HASH" ? $a : {}; }
sub oauth_ready {
  my $a=read_auth();
  return ($a->{client_id} && $a->{client_secret} && $a->{refresh_token}) ? 1 : 0;
}
sub csrf_token {
  my $f="$datafolder/csrf_token"; my $lk=lock_file("$f.flock");
  if (-e $f && open(my $h,'<',$f)) {
    my $t=<$h>; close $h; $t =~ s/[\r\n]+$// if defined $t;
    if (defined($t) && $t =~ /\A[a-f0-9]{64}\z/) { close $lk; return $t; }
  }
  open(my $r,'<:raw','/dev/urandom') or die "CSRF-Zufall konnte nicht gelesen werden";
  read($r,my $bytes,32)==32 or die "CSRF-Zufall unvollständig";
  close $r;
  my $t=unpack('H*',$bytes);
  write_text($f,$t);
  close $lk;
  return $t;
}
sub csrf_ok {
  my $given=param('csrf') // '';
  my $want=csrf_token();
  return 0 unless length($given)==length($want);
  my $diff=0;
  for(my $i=0;$i<length($want);$i++){
    $diff |= ord(substr($given,$i,1)) ^ ord(substr($want,$i,1));
  }
  return $diff==0;
}
sub valid_secret_input {
  my ($v)=@_;
  return 0 if !defined($v) || length($v)>4096 || $v =~ /[\r\n\0]/;
  return 1;
}

sub save_auth_fields {
  my (%new)=@_;
  my $lk=lock_file(authfile().".flock");
  my $a=read_auth();
  for my $k (qw(client_id client_secret access_token refresh_token)) {
    $a->{$k}=$new{$k} if defined($new{$k}) && length($new{$k});
  }
  # A manually entered access token may be valid for up to ~3h. Treat it conservatively;
  # the worker will refresh automatically when required.
  $a->{expires_at}=time+9000 if defined($new{access_token}) && length($new{access_token});
  $a->{updated_at}=time;
  write_json(authfile(),$a);
  close $lk;
}


my $conf_lock;
if ($is_post && (($page eq 'settings' && param('save')) || ($page eq 'udp' && param('save_replacements')))) {
  $conf_lock=lock_file("$cfgfile.flock");
}
my $conf=Config::Simple->new($cfgfile) or die "Config fehlt";
sub cv { my($k,$def)=@_; my $v=$conf->param("NETATMO.$k"); return defined($v)?$v:$def; }

# Save settings. Netatmo account credentials are no longer accepted (OAuth only).
if ($is_post && ($page eq 'settings') && param('save')) {
  if (!csrf_ok()) { $err='Sicherheitsprüfung fehlgeschlagen. Seite neu laden und erneut versuchen.'; }
  else {
  my $enabled=(param('enabled')||'0') eq '1' ? '1':'0';
  my $udp=(param('udpenabled')||'0') eq '1' ? '1':'0';
  my $hb=(param('heartbeat')||'0') eq '1' ? '1':'0';
  my $local=(param('localtime')||'0') eq '1' ? '1':'0';
  my $ms=param('miniserver')||''; my $port=param('udpport')||''; my $interval=param('interval')||''; my $stale=param('stale')||''; my $hb_failures=param('heartbeat_failure_threshold')||'';
  my $mode=param('send_mode')||'all'; my $loglevel=param('log_level')||cv('LOG_LEVEL','INFO');
  my $client_id=param('client_id')||''; my $client_secret=param('client_secret')||'';
  my $access_token=param('access_token')||''; my $refresh_token=param('refresh_token')||'';
  if (!valid_secret_input($client_id) || !valid_secret_input($client_secret) || !valid_secret_input($access_token) || !valid_secret_input($refresh_token)) { $err='Ungültige OAuth-Eingabe.'; }
  elsif ($ms !~ /^\d+$/ || $port !~ /^\d+$/ || $port<1 || $port>65535 || $interval !~ /^\d+$/ || $interval<1 || $interval>1440 || $stale !~ /^\d+$/ || $stale<1 || $stale>1440 || $hb_failures !~ /^\d+$/ || $hb_failures<1 || $hb_failures>20 || $mode !~ /^(all|changes)$/ || $loglevel !~ /^(INFO|DEBUG)$/) { $err='Ungültige Einstellung. Bitte Werte prüfen.'; }
  else {
    $conf->param('NETATMO.ENABLED',$enabled); $conf->param('NETATMO.UDPENABLED',$udp); $conf->param('NETATMO.HEARTBEAT',$hb);
    $conf->param('NETATMO.LOCALTIME',$local); $conf->param('NETATMO.MINISERVER',$ms); $conf->param('NETATMO.UDPPORT',$port);
    $conf->param('NETATMO.INTERVAL',$interval); $conf->param('NETATMO.STALE_MINUTES',$stale); $conf->param('NETATMO.HEARTBEAT_FAILURE_THRESHOLD',$hb_failures); $conf->param('NETATMO.SEND_MODE',$mode); $conf->param('NETATMO.LOG_LEVEL',$loglevel);
    # Purge credentials left over from the removed legacy login.
    $conf->delete('NETATMO.USERNAME'); $conf->delete('NETATMO.PASSWORD');
    $conf->param('NETATMO.AUTH_MODE','oauth');
    $conf->param('NETATMO.HEARTBEAT_KEY','Netatmo.Heartbeat') unless cv('HEARTBEAT_KEY','');
    if (length($client_id) || length($client_secret) || length($access_token) || length($refresh_token)) {
      eval { save_auth_fields(client_id=>$client_id,client_secret=>$client_secret,access_token=>$access_token,refresh_token=>$refresh_token); };
      $err='OAuth-Daten konnten nicht sicher gespeichert werden.' if $@;
    }
    unless ($err) {
      eval { save_config($conf,$cfgfile); };
      if ($@) { $err='Konfiguration konnte nicht gespeichert werden. Bereits gespeicherte OAuth-Daten bleiben erhalten.'; }
      else { $msg='Einstellungen gespeichert.'; }
    }
    if ($err) { $conf=Config::Simple->new($cfgfile) or die "Config fehlt"; }
  }
}

  }

if ($is_post && ($page eq 'udp') && param('save_udp')) {
  if (!csrf_ok()) { $err='Sicherheitsprüfung fehlgeschlagen. Seite neu laden und erneut versuchen.'; }
  else {
  my $disc=read_json("$datafolder/discovered_udp.json",{});
  # Same lock as the worker (netatmo_lib.add_new_selection_keys).
  my $selfile="$home/config/plugins/$psubfolder/udp_selection.json";
  my $lk=lock_file("$selfile.flock");
  my $current=read_json($selfile,{});
  $current={} unless ref($current) eq "HASH";
  my %sel=%$current;
  for my $k (sort keys %$disc) {
    my $v=param(udp_form_field($k));
    if (!defined($v) || ($v ne '0' && $v ne '1')) {
      $err='UDP-Auswahl unvollständig. Bitte Seite neu laden und erneut speichern.';
      last;
    }
    $sel{$k}=($v eq '1') ? JSON::PP::true : JSON::PP::false;
  }
  unless ($err) {
    eval { write_json($selfile,\%sel); };
    $err='UDP-Auswahl konnte nicht gespeichert werden.' if $@;
    $msg='UDP-Auswahl gespeichert.' unless $err;
  }
  close $lk;
}

  }

if ($is_post && ($page eq 'udp') && param('save_replacements')) {
  if (!csrf_ok()) { $err='Sicherheitsprüfung fehlgeschlagen. Seite neu laden und erneut versuchen.'; }
  else {
    my %types=(temperature=>'TEMPERATURE',humidity=>'HUMIDITY',co2=>'CO2',pressure=>'PRESSURE',noise=>'NOISE',rain=>'RAIN',wind=>'WIND',direction=>'DIRECTION',battery=>'BATTERY',radio=>'RADIO',trend=>'TREND',other=>'OTHER');
    my %vals;
    for my $key (keys %types) {
      my $value=param('stale_'.$key);
      if (!defined($value) || length($value)>16 || $value !~ /^-?(?:\d+(?:\.\d+)?|\.\d+)$/ || abs($value)>1000000) {
        $err='Ersatzwerte müssen endliche numerische Werte sein.'; last;
      }
      $vals{$types{$key}}=$value;
    }
    if (!$err) {
      for my $key (keys %vals) { $conf->param('NETATMO.STALE_VAL_'.$key,$vals{$key}); }
      eval { save_config($conf,$cfgfile); };
      if ($@) { $err='Ersatzwerte konnten nicht gespeichert werden.'; $conf=Config::Simple->new($cfgfile) or die "Config fehlt"; }
      else { $msg='Ersatzwerte gespeichert.'; }
    }
  }
}

close $conf_lock if defined $conf_lock;

if ($is_post && $page eq 'sync' && param('run')) {
  if (!csrf_ok()) { $err='Sicherheitsprüfung fehlgeschlagen. Seite neu laden und erneut versuchen.'; }
  else {
  my $worker="$datafolder/netatmo.py"; my $log="$logfolder/netatmo-weather-connect.log";
  my $rc=system('/usr/bin/timeout','--kill-after=5s','180s','/usr/bin/python3',$worker,'--configfile',$cfgfile,'--logfile',$log,'--source','manual');
  if ($rc==0) { $msg='Manueller Abruf abgeschlossen.'; }
  elsif ($rc==(2<<8)) { $err='Worker läuft bereits. Bitte den laufenden Abruf abwarten.'; }
  elsif ($rc==(3<<8)) { $err='Plugin ist deaktiviert.'; }
  else { $err='Manueller Abruf mit Fehler oder Zeitlimit beendet. Details im Log.'; }
  $page='status';
}

  }

# LoxBerry system config + miniserver list
my @minis;
my $gj=read_json("$home/config/system/general.json",{});
if (ref($gj->{Miniserver}) eq 'HASH') {
  for my $id (sort {$a <=> $b} keys %{$gj->{Miniserver}}) { my $m=$gj->{Miniserver}{$id}; push @minis,[$id,$m->{Name}||"Miniserver $id",$m->{Ipaddress}||$m->{IPAddress}||'']; }
}
if (!@minis) { my $general=Config::Simple->new("$home/config/system/general.cfg"); if ($general) { my $n=$general->param('BASE.MINISERVERS')||0; for(my $i=1;$i<=$n;$i++){ push @minis,[$i,$general->param("MINISERVER$i.NAME")||"Miniserver $i",$general->param("MINISERVER$i.IPADDRESS")||'']; } } }

if ($is_post && $page eq 'udptest' && param('test')) {
  if (!csrf_ok()) { $err='Sicherheitsprüfung fehlgeschlagen. Seite neu laden und erneut versuchen.'; }
  else {
  my $ms=cv('MINISERVER','1'); my ($m)=grep { $_->[0] eq $ms } @minis; my $port=cv('UDPPORT','5005');
  if (!$m || !$m->[2]) { $err='Miniserver nicht gefunden.'; }
  else { my $sock=IO::Socket::INET->new(PeerAddr=>$m->[2],PeerPort=>$port,Proto=>'udp'); if($sock){ print $sock "Netatmo.UDPTest=1"; close $sock; $msg="UDP-Test gesendet an $m->[1] ($m->[2]:$port)."; } else {$err='UDP-Test konnte nicht gesendet werden.';} }
}

  }

# Runtime version is installed from the central package plugin.cfg by postinstall/postupgrade.
# This avoids hardcoding a release number in the CGI while remaining independent of
# LoxBerry's internal plugin database format.
my $version='unbekannt';
my $versionfile="$datafolder/version";
if (-e $versionfile && open(my $vf,'<',$versionfile)) {
  my $v=<$vf>;
  close $vf;
  if (defined $v) {
    $v =~ s/[\r\n\s]+$//;
    $version=$v if $v =~ /^\d+\.\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9._-]+)?$/;
  }
}
my $status=read_json("$datafolder/status.json",{});
my $csrf=csrf_token();
binmode STDOUT, ':encoding(UTF-8)';
print header(-type=>'text/html',-charset=>'UTF-8');

# Native LoxBerry header: keeps the LoxBerry main menu and plugin integration.
if (open(my $lh, '<:encoding(UTF-8)', "$installfolder/templates/system/$lang/header.html")) {
  while (my $line=<$lh>) { $line =~ s/<!--\$(.*?)-->/${$1}/g; print $line; }
  close $lh;
} else {
  print '<!doctype html><html lang="de"><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>Netatmo Weather Connect</title></head><body>';
}
print <<'HTML';
<style>
:root{--nw-blue:#245f8f;--nw-blue-dark:#163f61;--nw-border:#d6dde4;--nw-text:#1f2933;--nw-muted:#667085;--nw-bg:#f3f5f7;--nw-ok:#16753a;--nw-bad:#b42318}
body{font-family:Arial,sans-serif;margin:0;background:var(--nw-bg);color:var(--nw-text)}
.wrap{max-width:1050px;margin:auto;padding:14px}.head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}.head h1{margin-bottom:2px}
.nav{display:flex;gap:7px;flex-wrap:wrap;margin:14px 0}.nav a,.btn{appearance:none;-webkit-appearance:none;display:inline-flex;align-items:center;justify-content:center;min-height:42px;padding:9px 14px;border:2px solid var(--nw-blue);border-radius:7px;background:var(--nw-blue)!important;color:#fff!important;text-decoration:none!important;font-weight:700;line-height:1.2;cursor:pointer;box-sizing:border-box;text-shadow:none!important}
.nav a:visited,.nav a:hover,.nav a:focus,.btn:hover,.btn:focus{background:var(--nw-blue-dark)!important;border-color:var(--nw-blue-dark)!important;color:#fff!important;text-decoration:none!important;outline:2px solid transparent}.nav a.active,.nav a:active,.btn:active{background:#102f49!important;border-color:#102f49!important;color:#fff!important}.btn:disabled{background:#7d8994!important;border-color:#7d8994!important;color:#fff!important;cursor:not-allowed;opacity:1}
.card{background:#fff;border:1px solid var(--nw-border);border-radius:9px;padding:16px;margin:10px 0;box-shadow:0 1px 3px rgba(0,0,0,.04)}.card h2{margin-top:0}.status-section{margin-top:18px}.status-section:first-of-type{margin-top:4px}.status-section h3{margin:0 0 9px;font-size:1.05rem;color:#344054}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px}.stat{padding:12px;background:#f8fafb;border-radius:8px;min-height:62px}.stat b{display:block;margin-bottom:5px}.ok{color:var(--nw-ok);font-weight:700}.bad{color:var(--nw-bad);font-weight:700}.muted{color:var(--nw-muted)}.msg{background:#e8f5e9;padding:10px;border-radius:7px}.err{background:#fdecec;color:#a61b1b;padding:10px;border-radius:7px}
label{font-weight:600;display:block;margin-bottom:4px}input,select{width:100%;box-sizing:border-box;padding:10px;border:1px solid #aeb8c2;border-radius:6px;background:#fff;color:#111}.row{display:grid;grid-template-columns:minmax(190px,1fr) 2fr;gap:12px;align-items:center;margin:12px 0}
.udp-list{border:1px solid var(--nw-border);border-radius:8px;overflow:hidden}
.udpitem{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:14px;padding:11px 12px;margin:0;border-bottom:1px solid #e8edf1;background:#fff}
.udpitem:last-child{border-bottom:0}
.udpitem:hover{background:#f8fafb}
.udp-key{font-family:monospace;font-weight:400;line-height:1.35;word-break:break-word}
.nw-switch{appearance:none!important;-webkit-appearance:none!important;position:relative;display:inline-block;width:54px!important;height:30px!important;min-width:54px!important;min-height:30px!important;padding:0!important;margin:0!important;border:1px solid #7d8994!important;border-radius:999px!important;background:#98a2b3!important;box-shadow:none!important;cursor:pointer;vertical-align:middle}
.nw-switch:before{content:"";position:absolute;width:22px;height:22px;left:3px;top:3px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.28);transition:.15s ease}
.nw-switch[data-on="1"]{background:var(--nw-blue)!important;border-color:var(--nw-blue)!important}
.nw-switch[data-on="1"]:before{transform:translateX(24px)}
.nw-switch:hover,.nw-switch:focus{outline:2px solid #8fc3eb!important;outline-offset:2px}
.nw-switch:active{transform:none!important}
@media(max-width:650px){.udpitem{grid-template-columns:minmax(0,1fr) auto;gap:10px}.nw-switch{width:50px!important;height:28px!important;min-width:50px!important;min-height:28px!important}.nw-switch:before{width:20px;height:20px}.nw-switch[data-on="1"]:before{transform:translateX(22px)}}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#111827;color:#e5e7eb;padding:12px;border-radius:8px;max-height:520px;overflow:auto}
@media(max-width:650px){.row{grid-template-columns:1fr;gap:5px}.wrap{padding:9px}.nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.nav a,.btn{width:100%;min-width:0;text-align:center}.card{padding:12px}.head h1{font-size:1.4rem}.udpitem{padding:11px 9px;gap:8px}.udp-key{font-size:.88rem}}
</style></head><body><div class="wrap">
HTML
print '<div class="head"><div><h1>Netatmo Weather Connect</h1><div class="muted">Version '.esc($version).'</div></div></div>';
my %nav=(status=>'Status',settings=>'Einstellungen',udp=>'UDP',sync=>'Jetzt abrufen',udptest=>'UDP-Test',log=>'Log');
print '<div class="nav">'; for my $k (qw(status settings udp sync udptest log)){ my $cl=$page eq $k?'active':''; print '<a class="'.$cl.'" href="?page='.$k.'">'.$nav{$k}.'</a>'; } print '</div>';
print '<div class="msg">'.esc($msg).'</div>' if $msg; print '<div class="err">'.esc($err).'</div>' if $err;

if ($page eq 'status') {
  my $api=$status->{api_ok};
  my $oauth=oauth_ready();
  my $hbtxt=cv('HEARTBEAT','1') eq '1' ? 'Netatmo.Heartbeat = API/Plugin-Status' : 'Deaktiviert';

  print '<div class="card"><h2>Status</h2>';

  print '<div class="status-section"><h3>Plugin & Verbindung</h3><div class="grid">';
  print '<div class="stat"><b>Plugin</b>'.(cv('ENABLED','0') eq '1'?'<span class="ok">Aktiv</span>':'<span class="bad">Inaktiv</span>').'</div>';
  print '<div class="stat"><b>Netatmo API</b>'.(defined $api ? ($api?'<span class="ok">Erreichbar</span>':'<span class="bad">Fehler</span>'):'—').'</div>';
  print '<div class="stat"><b>Authentifizierung</b>'.($oauth?'<span class="ok">OAuth / Refresh aktiv</span>':'<span class="bad">Nicht eingerichtet – OAuth in den Einstellungen eintragen</span>');
  if ($oauth && $status->{oauth_token_expires_at}) { print '<br><span class="muted">Access Token bis: '.fmt_time($status->{oauth_token_expires_at}).'</span>'; }
  print '</div>';
  print '<div class="stat"><b>Heartbeat</b>'.$hbtxt.(cv('HEARTBEAT','1') eq '1' ? '<br><span class="muted">Zuletzt gesendet: '.fmt_time($status->{heartbeat_last_sent}).'<br>Status: '.(defined($status->{heartbeat_state}) ? esc($status->{heartbeat_state}) : '—').'<br>API-Fehler in Folge: '.esc($status->{heartbeat_failures}||0).' / '.esc(cv('HEARTBEAT_FAILURE_THRESHOLD','3')).'</span>' : '').'</div>';
  print '</div></div>';

  print '<div class="status-section"><h3>Datenaktualität</h3><div class="grid">';
  print '<div class="stat"><b>Letzter erfolgreicher API-Abruf</b>'.fmt_time($status->{last_success}).'</div>';
  print '<div class="stat"><b>Letzte aktuelle Messung</b>'.fmt_time($status->{last_current_measurement}).'<br><span class="muted">Alter: '.fmt_age($status->{last_current_measurement}).'</span></div>';
  print '<div class="stat"><b>Aktuelle / veraltete Werte</b>'.esc($status->{values_current}||0).' / '.esc($status->{values_stale}||0).'<br><span class="muted">Übersprungene ungültige Werte: '.esc($status->{values_skipped}||0).'</span></div>';
  print '<div class="stat"><b>Aktualitätsgrenze</b>'.esc(cv('STALE_MINUTES','15')).' min</div>';
  print '</div></div>';

  print '<div class="status-section"><h3>UDP & Laufzeiten</h3><div class="grid">';
  print '<div class="stat"><b>Letzter UDP-Versand</b>'.fmt_time($status->{last_udp}).'</div>';
  print '<div class="stat"><b>UDP-Telegramme</b>'.esc($status->{udp_sent}||0).'</div>';
  print '<div class="stat"><b>Nächster Abruf</b>'.fmt_time($status->{next_run}).'</div>';
  print '<div class="stat"><b>Abrufintervall</b>'.esc(cv('INTERVAL','5')).' min</div>';
  print '<div class="stat"><b>Letzter Worker-Start</b>'.fmt_time($status->{worker_started_at}).'</div>';
  print '<div class="stat"><b>Letzte Worker-Laufzeit</b>'.(defined($status->{duration_ms})?sprintf('%.2f s',$status->{duration_ms}/1000):'—').'</div>';
  print '</div></div>';

  print '<div class="status-section"><h3>Erkannte Geräte & Werte</h3><div class="grid">';
  print '<div class="stat"><b>Geräte</b>'.esc($status->{devices}||0).'</div>';
  print '<div class="stat"><b>Module</b>'.esc($status->{modules}||0).'</div>';
  print '<div class="stat"><b>Ausgewählte UDP-Werte</b>';
  my $sel=read_json("$home/config/plugins/$psubfolder/udp_selection.json",{});
  my $cnt=0; for my $k (keys %$sel) { $cnt++ if $sel->{$k}; }
  print esc($cnt).'</div>';
  print '</div></div>';

  if($status->{error}){print '<p class="err"><b>Letzter Fehler:</b><br>'.esc($status->{error}).'</p>';}
  print '</div>';
}
elsif ($page eq 'settings') {
  print '<div class="card"><h2>Einstellungen</h2><form method="post"><input type="hidden" name="page" value="settings"><input type="hidden" name="save" value="1"><input type="hidden" name="csrf" value="'.esc($csrf).'">';
  my $en=cv('ENABLED','0'); my $ue=cv('UDPENABLED','1'); my $hb=cv('HEARTBEAT','1'); my $lt=cv('LOCALTIME','1');
  print '<div class="row"><label>Plugin aktiv</label><select name="enabled"><option value="1"'.($en eq '1'?' selected':'').'>Ja</option><option value="0"'.($en ne '1'?' selected':'').'>Nein</option></select></div>';
  my $oa=read_auth(); my $ord=oauth_ready();
  print '<div class="card" style="box-shadow:none"><h3>Netatmo OAuth</h3>';
  print '<p class="'.($ord?'ok':'muted').'">'.($ord?'OAuth ist vollständig eingerichtet. Access Tokens werden automatisch erneuert.':'Für den dauerhaften Betrieb Client ID, Client Secret sowie Access- und Refresh-Token aus der Netatmo Developer App eintragen.').'</p>';
  print '<div class="row"><label>Client ID</label><input type="password" name="client_id" value="" placeholder="'.($oa->{client_id}?'Gespeichert – leer lassen zum Beibehalten':'Client ID').'" autocomplete="off"></div>';
  print '<div class="row"><label>Client Secret</label><input type="password" name="client_secret" value="" placeholder="'.($oa->{client_secret}?'Gespeichert – leer lassen zum Beibehalten':'Client Secret').'" autocomplete="new-password"></div>';
  print '<div class="row"><label>Access Token</label><input type="password" name="access_token" value="" placeholder="'.($oa->{access_token}?'Gespeichert – leer lassen zum Beibehalten':'Access Token').'" autocomplete="off"></div>';
  print '<div class="row"><label>Refresh Token</label><input type="password" name="refresh_token" value="" placeholder="'.($oa->{refresh_token}?'Gespeichert – leer lassen zum Beibehalten':'Refresh Token').'" autocomplete="off"></div>';
  print '<p class="muted">Benötigter Scope: <code>read_station</code>. Tokens und Client Secret werden niemals offen angezeigt oder protokolliert.</p></div>';
  if (!$ord) {
    print '<div class="card" style="box-shadow:none"><h3>OAuth einrichten</h3><ol class="muted">'
      .'<li>Auf <code>dev.netatmo.com</code> unter „My apps“ eine App anlegen.</li>'
      .'<li>Client ID und Client Secret oben eintragen.</li>'
      .'<li>Im „Token generator“ der App den Scope <code>read_station</code> wählen, Token erzeugen und Access- sowie Refresh-Token oben eintragen.</li>'
      .'</ol><p class="muted">Das Netatmo-Kontopasswort wird nicht benötigt und nicht gespeichert.</p></div>';
  }
  print '<div class="row"><label>Loxone Miniserver</label><select name="miniserver">'; my $cur=cv('MINISERVER','1'); $cur=~s/MINISERVER//; for my $m(@minis){print '<option value="'.$m->[0].'"'.($cur eq $m->[0]?' selected':'').'>'.esc($m->[1]).' ('.esc($m->[2]).')</option>';} print '</select></div>';
  print '<div class="row"><label>UDP aktiv</label><select name="udpenabled"><option value="1"'.($ue eq '1'?' selected':'').'>Ja</option><option value="0"'.($ue ne '1'?' selected':'').'>Nein</option></select></div>';
  print '<div class="row"><label>UDP-Port</label><input type="number" name="udpport" min="1" max="65535" value="'.esc(cv('UDPPORT','5005')).'"></div>';
  print '<div class="row"><label>Abrufintervall (Minuten)</label><input type="number" name="interval" min="1" max="1440" value="'.esc(cv('INTERVAL','5')).'"></div>';
  print '<div class="row"><label>Aktualitätsgrenze (Minuten)</label><input type="number" name="stale" min="1" max="1440" value="'.esc(cv('STALE_MINUTES','15')).'"><div class="muted">Ältere Messwerte erhalten die im Reiter UDP konfigurierten Ersatzwerte.</div></div>';
  print '<div class="row"><label>Heartbeat</label><select name="heartbeat"><option value="1"'.($hb eq '1'?' selected':'').'>Ja</option><option value="0"'.($hb ne '1'?' selected':'').'>Nein</option></select><div class="muted">Netatmo.Heartbeat meldet den Plugin/API-Status. Temporäre API-Fehler werden bis zur eingestellten Fehlerschwelle toleriert. Die Messwert-Aktualität bleibt davon unabhängig.</div></div>';
  print '<div class="row"><label>Heartbeat – Fehler bis Störung</label><input type="number" name="heartbeat_failure_threshold" min="1" max="20" value="'.esc(cv('HEARTBEAT_FAILURE_THRESHOLD','3')).'"><div class="muted">Anzahl aufeinanderfolgender temporärer API-Fehler, bevor der Heartbeat auf 0 gesetzt wird. Empfehlung: nicht unter 3, damit kurze Netatmo-Aussetzer keinen unnötigen Alarm auslösen.</div></div>';
  print '<div class="row"><label>Sendeverhalten</label><select name="send_mode"><option value="all"'.(cv('SEND_MODE','all') eq 'all'?' selected':'').'>Alle ausgewählten Werte</option><option value="changes"'.(cv('SEND_MODE','all') eq 'changes'?' selected':'').'>Nur Änderungen</option></select></div>';
  print '<div class="row"><label>Log-Detailgrad</label><select name="log_level"><option value="INFO"'.(cv('LOG_LEVEL','INFO') eq 'INFO'?' selected':'').'>Normal (INFO)</option><option value="DEBUG"'.(cv('LOG_LEVEL','INFO') eq 'DEBUG'?' selected':'').'>Detailliert (DEBUG)</option></select><div class="muted">DEBUG protokolliert zusätzlich einzelne Messwerte, UDP-Telegramme und unveränderte Heartbeats.</div></div>';
  print '<div class="row"><label>Loxone-Zeitformat lokal</label><select name="localtime"><option value="1"'.($lt eq '1'?' selected':'').'>Ja</option><option value="0"'.($lt ne '1'?' selected':'').'>Nein</option></select></div>';
  print '<button class="btn" type="submit">Einstellungen speichern</button></form></div>';
}
elsif ($page eq 'udp') {
  my $disc=read_json("$datafolder/discovered_udp.json",{}); my $sel=read_json("$home/config/plugins/$psubfolder/udp_selection.json",{});
  print '<div class="card"><h2>UDP-Werte</h2><p class="muted">Bestehendes Format: <code>[Station].[Modul].[Sensor]=[Wert]</code>. Senderadresse im virtuellen UDP-Eingang auf die LoxBerry-IP begrenzen.</p>';
  if(!keys %$disc){print '<p>Noch keine Werte erkannt. Bitte zuerst „Jetzt abrufen“ ausführen.</p>';} else { print '<form method="post"><input type="hidden" name="page" value="udp"><input type="hidden" name="save_udp" value="1"><input type="hidden" name="csrf" value="'.esc($csrf).'"><div class="udp-list">'; for my $k(sort keys %$disc){my $on=exists($sel->{$k})?$sel->{$k}:1; my $id='udp_'.unpack('H*',encode_utf8($k)); my $field=udp_form_field($k); print '<div class="udpitem"><span class="udp-key">'.esc($k).'</span><span><input type="hidden" id="'.esc($id).'" name="'.esc($field).'" value="'.($on?'1':'0').'"><button class="nw-switch" type="button" data-target="'.esc($id).'" data-on="'.($on?'1':'0').'" aria-label="UDP-Wert '.($on?'aktiv':'inaktiv').'" title="'.($on?'Aktiv':'Inaktiv').'"></button></span></div>';} print '</div><br><button class="btn" type="submit">UDP-Auswahl speichern</button></form><script>document.querySelectorAll(".nw-switch").forEach(function(b){b.addEventListener("click",function(){var i=document.getElementById(b.dataset.target);var on=i.value==="1"?"0":"1";i.value=on;b.dataset.on=on;b.title=on==="1"?"Aktiv":"Inaktiv";b.setAttribute("aria-label","UDP-Wert "+(on==="1"?"aktiv":"inaktiv"));});});</script>'; }
  print '<div class="card"><details><summary style="cursor:pointer;font-weight:700;padding:8px 0">Ersatzwerte bei veralteten Messdaten konfigurieren</summary><h3>Ersatzwerte bei veralteten Messdaten</h3>';
  print '<p class="muted">Bei Überschreitung der Aktualitätsgrenze wird unter dem bestehenden UDP-Namen ein typabhängiger Ersatzwert gesendet. Diese Werte erscheinen auch in Loxone-Statistiken. Zeitstempel werden nicht künstlich ersetzt. Digitale Erreichbarkeit wird immer als 0 gesendet.</p>';
  print '<form method="post"><input type="hidden" name="page" value="udp"><input type="hidden" name="save_replacements" value="1"><input type="hidden" name="csrf" value="'.esc($csrf).'">';
  print '<div class="row"><label>Temperatur (°C)</label><input type="number" step="any" name="stale_temperature" value="'.esc(cv('STALE_VAL_TEMPERATURE','-30')).'"></div>';
  print '<div class="row"><label>Luftfeuchtigkeit (%)</label><input type="number" step="any" name="stale_humidity" value="'.esc(cv('STALE_VAL_HUMIDITY','-1')).'"></div>';
  print '<div class="row"><label>CO₂ (ppm)</label><input type="number" step="any" name="stale_co2" value="'.esc(cv('STALE_VAL_CO2','300')).'"></div>';
  print '<div class="row"><label>Luftdruck (hPa)</label><input type="number" step="any" name="stale_pressure" value="'.esc(cv('STALE_VAL_PRESSURE','900')).'"></div>';
  print '<div class="row"><label>Geräusch (dB)</label><input type="number" step="any" name="stale_noise" value="'.esc(cv('STALE_VAL_NOISE','-1')).'"></div>';
  print '<div class="row"><label>Regen (mm)</label><input type="number" step="any" name="stale_rain" value="'.esc(cv('STALE_VAL_RAIN','-0.1')).'"></div>';
  print '<div class="row"><label>Wind und Böen</label><input type="number" step="any" name="stale_wind" value="'.esc(cv('STALE_VAL_WIND','-1')).'"></div>';
  print '<div class="row"><label>Windrichtung (°)</label><input type="number" step="any" name="stale_direction" value="'.esc(cv('STALE_VAL_DIRECTION','-1')).'"></div>';
  print '<div class="row"><label>Batterie (%)</label><input type="number" step="any" name="stale_battery" value="'.esc(cv('STALE_VAL_BATTERY','-1')).'"></div>';
  print '<div class="row"><label>WLAN / Funk</label><input type="number" step="any" name="stale_radio" value="'.esc(cv('STALE_VAL_RADIO','-1')).'"></div>';
  print '<div class="row"><label>Temperatur- und Drucktrend</label><input type="number" step="any" name="stale_trend" value="'.esc(cv('STALE_VAL_TREND','-2')).'"></div>';
  print '<div class="row"><label>Sonstige Analogwerte</label><input type="number" step="any" name="stale_other" value="'.esc(cv('STALE_VAL_OTHER','-1')).'"></div>';
  print '<button class="btn" type="submit">Ersatzwerte speichern</button></form></details></div>';
  print '</div>';
}
elsif ($page eq 'sync') { print '<div class="card"><h2>Manueller Abruf</h2><p>Startet den Worker sofort, unabhängig vom Intervall.</p><form method="post"><input type="hidden" name="page" value="sync"><input type="hidden" name="run" value="1"><input type="hidden" name="csrf" value="'.esc($csrf).'"><button class="btn" type="submit">Netatmo jetzt abrufen</button></form></div>'; }
elsif ($page eq 'udptest') { print '<div class="card"><h2>UDP-Test</h2><p>Sendet <code>Netatmo.UDPTest=1</code> an den konfigurierten Miniserver. Die produktiven Netatmo-Keys werden dadurch nicht verändert.</p><form method="post"><input type="hidden" name="page" value="udptest"><input type="hidden" name="test" value="1"><input type="hidden" name="csrf" value="'.esc($csrf).'"><button class="btn" type="submit">UDP-Test senden</button></form></div>'; }
elsif ($page eq 'log') {
  my $previous=(param('previous')||'0') eq '1';
  my $lf="$logfolder/netatmo-weather-connect.log".($previous?'.1':'');
  my $txt='Noch keine Logdatei vorhanden.';
  if(-e $lf && open(my $h,'<:encoding(UTF-8)',$lf)) {
    my @l=<$h>; close $h; @l=@l[-300..-1] if @l>300; $txt=join('',@l);
  }
  print '<div class="card"><h2>Log</h2><p>Detailgrad: ' . esc(cv('LOG_LEVEL','INFO')) . ' · Letzte 300 Zeilen je Datei</p><p class="muted">Stations-/Modulnamen können private Adressen enthalten. Vor dem Teilen von Logs und UDP-Listen persönliche Angaben entfernen.</p><p><a href="?page=log">Aktuelles Log</a> | <a href="?page=log&amp;previous=1">Vorheriges Log (.1)</a></p><pre>'.esc($txt).'</pre></div>';
}
print '</div>';

# Native LoxBerry footer.
if (open(my $lf, '<:encoding(UTF-8)', "$installfolder/templates/system/$lang/footer.html")) {
  while (my $line=<$lf>) { $line =~ s/<!--\$(.*?)-->/${$1}/g; print $line; }
  close $lf;
} else {
  print '</body></html>';
}
