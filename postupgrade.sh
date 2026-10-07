#!/bin/sh
ARGV1=$1; ARGV2=$2; ARGV3=$3; ARGV5=$5
OLD="/tmp/$ARGV1/_upgrade"

[ -d "$OLD/config/$ARGV3" ] && cp -a "$OLD/config/$ARGV3/." "$ARGV5/config/plugins/$ARGV3/"
[ -d "$OLD/data" ] && cp -a "$OLD/data/." "$ARGV5/data/plugins/$ARGV3/"

CFG="$ARGV5/config/plugins/$ARGV3/netatmo.cfg"
if [ -f "$CFG" ]; then
  add(){ grep -q "^$1=" "$CFG" 2>/dev/null || printf '%s=%s\n' "$1" "$2" >> "$CFG"; }
  add LOCALTIME 1
  add INTERVAL 5
  add UDPENABLED 1
  add HEARTBEAT 1
  add HEARTBEAT_KEY Netatmo.Heartbeat
  add HEARTBEAT_FAILURE_THRESHOLD 3
  add STALE_MINUTES 15
  add SEND_MODE all
  add LOG_MAX_KB 1024
  add AUTH_MODE auto
  chmod 600 "$CFG" 2>/dev/null || true
fi

rm -f "$ARGV5/system/cron/cron.05min/$ARGV2" 2>/dev/null || true


# Remove legacy/duplicate cron entries for this plugin. LoxBerry can leave an
# older copy in another cron interval after upgrades. Remove every cron file
# with this plugin ID outside the canonical cron.01min slot. As a fallback,
# also remove legacy Netatmo worker/scheduler commands with a different filename.
cleanup_netatmo_cron() {
  CRONROOT="$LBHOMEDIR/system/cron"
  CANON="$CRONROOT/cron.01min/$ARGV2"
  [ -d "$CRONROOT" ] || return 0
  find "$CRONROOT" -mindepth 2 -maxdepth 2 -type f 2>/dev/null | while IFS= read -r CF; do
    [ "$CF" = "$CANON" ] && continue
    if [ "$(basename "$CF")" = "$ARGV2" ] || \
       grep -Eq 'netatmo-weather-connect/.+(netatmo|scheduler)\.py|data/plugins/netatmo-weather-connect/(netatmo|scheduler)\.py' "$CF" 2>/dev/null; then
      rm -f -- "$CF"
    fi
  done
}
cleanup_netatmo_cron

rm -rf "$OLD"

# Store the installed version for the CGI. The value is derived from plugin.cfg,
# never maintained separately in CGI source.
VER=""
for PF in \
  "$LBHOMEDIR/system/plugins/$ARGV3/plugin.cfg" \
  "$LBHOMEDIR/system/plugins/$ARGV2/plugin.cfg" \
  "$LBHOMEDIR/data/plugins/$ARGV3/plugin.cfg"
do
  if [ -f "$PF" ]; then
    VER="$(sed -n 's/^[[:space:]]*VERSION[[:space:]]*=[[:space:]]*//p' "$PF" | head -n1 | tr -d '\r')"
    [ -n "$VER" ] && break
  fi
done
# LoxBerry's installer does not guarantee that plugin.cfg remains in the plugin runtime folder.
# Package version fallback is injected here at build time from the same central plugin.cfg.
[ -n "$VER" ] || VER="0.9.0"
mkdir -p "$LBHOMEDIR/data/plugins/$ARGV3"
printf '%s\n' "$VER" > "$LBHOMEDIR/data/plugins/$ARGV3/version"
chmod 600 "$LBHOMEDIR/data/plugins/$ARGV3/version" 2>/dev/null || true

exit 0
