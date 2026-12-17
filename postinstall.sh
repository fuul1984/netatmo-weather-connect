#!/bin/sh
ARGV2=$2; ARGV3=$3; ARGV5=$5
for f in "$LBHOMEDIR/system/cron/cron.01min/$ARGV2" "$LBPHTMLAUTH/$ARGV3/index.cgi"; do
  [ -f "$f" ] && /bin/sed -i "s#REPLACEBYSUBFOLDER#$ARGV3#g" "$f"
done
chmod 600 "$LBPCONFIG/$ARGV3/netatmo.cfg" 2>/dev/null || true
chmod 700 "$LBPHTMLAUTH/$ARGV3/index.cgi" 2>/dev/null || true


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
# Safely disable known old suffixed duplicates, preserving their files/data.
# Do NOT disable an intentional independent install with its own PLUGIN_FOLDER.
for CF in "$LBHOMEDIR"/system/cron/cron.01min/netatmo-weather-connect_[0-9]*; do
  [ -f "$CF" ] || continue
  BASE=$(basename "$CF")
  OLDLIB="$LBHOMEDIR/data/plugins/$BASE/netatmo_lib.py"
  [ -f "$OLDLIB" ] || continue
  if grep -Fq 'PLUGIN_FOLDER = "netatmo-weather-connect"' "$OLDLIB"; then
    mkdir -p "$LBHOMEDIR/data/plugins/$ARGV3/disabled-cron"
    DEST="$LBHOMEDIR/data/plugins/$ARGV3/disabled-cron/$BASE"
    if [ -e "$DEST" ]; then
      DEST="$DEST.$(date +%s)"
    fi
    mv -- "$CF" "$DEST" 2>/dev/null || true
  fi
done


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
[ -n "$VER" ] || VER="1.1.0"
mkdir -p "$LBHOMEDIR/data/plugins/$ARGV3"
printf '%s\n' "$VER" > "$LBHOMEDIR/data/plugins/$ARGV3/version"
chmod 600 "$LBHOMEDIR/data/plugins/$ARGV3/version" 2>/dev/null || true

exit 0
