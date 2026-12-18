#!/bin/sh
set -e
umask 077
ARGV1=$1; ARGV2=$2; ARGV3=$3; ARGV5=$5
OLD="/tmp/$ARGV1/_upgrade"
GUARD="$ARGV5/data/plugins/.$ARGV3.upgrade"
LIVE_DATA="$ARGV5/data/plugins/$ARGV3"
LIVE_CONFIG="$ARGV5/config/plugins/$ARGV3"
# Some installations may execute an older preupgrade hook. Protect the
# restoration phase in that case too; never wait on our own live keeper.
if [ ! -f "$GUARD" ] || [ "$(cat "$GUARD" 2>/dev/null)" != "$ARGV1" ]; then
  if [ -f "$GUARD" ]; then
    MT=$(stat -c %Y "$GUARD" 2>/dev/null || echo 0)
    AGE=$(($(date +%s) - MT))
    if [ "$AGE" -ge -60 ] && [ "$AGE" -lt 600 ]; then
      echo "Netatmo: Ein anderes Plugin-Update ist aktiv." >&2
      exit 1
    fi
  fi
  mkdir -p "$LIVE_DATA"
  exec 5<>"$LIVE_DATA/scheduler.flock"
  flock -w 190 5 || exit 1
  exec 6<>"$LIVE_DATA/worker.flock"
  flock -w 190 6 || exit 1
  if [ -d "$LIVE_CONFIG" ]; then
    exec 7<>"$LIVE_CONFIG/netatmo.cfg.flock"
    flock -w 190 7 || exit 1
  fi
  exec 8<>"$LIVE_DATA/auth.json.flock"
  flock -w 190 8 || exit 1
  if [ -d "$LIVE_CONFIG" ]; then
    exec 9<>"$LIVE_CONFIG/udp_selection.json.flock"
    flock -w 190 9 || exit 1
  fi
  TMP_GUARD=$(mktemp "$ARGV5/data/plugins/.netatmo-upgrade.XXXXXX")
  printf '%s\n' "$ARGV1" > "$TMP_GUARD"
  mv -f -- "$TMP_GUARD" "$GUARD"
fi
# Ensure installed files use the actual LoxBerry subfolder on upgrade too.
for f in "$LBHOMEDIR/system/cron/cron.01min/$ARGV2" "$LBPHTMLAUTH/$ARGV3/index.cgi"; do
  [ -f "$f" ] && /bin/sed -i "s#REPLACEBYSUBFOLDER#$ARGV3#g" "$f"
done
[ -f "$LBPHTMLAUTH/$ARGV3/index.cgi" ] && chmod 700 "$LBPHTMLAUTH/$ARGV3/index.cgi" 2>/dev/null || true

if [ -d "$OLD/config/$ARGV3" ]; then
  chmod 700 "$OLD" "$OLD/config" "$OLD/config/$ARGV3"
  for F in netatmo.cfg udp_selection.json; do
    if [ -f "$OLD/config/$ARGV3/$F" ]; then
      chmod 600 "$OLD/config/$ARGV3/$F"
      if [ "$F" = netatmo.cfg ]; then
        sed -i -E '/^[[:space:]]*(USERNAME|PASSWORD)[[:space:]]*=/Id' "$OLD/config/$ARGV3/$F"
      fi
      cp -a "$OLD/config/$ARGV3/$F" "$ARGV5/config/plugins/$ARGV3/"
    fi
  done
fi
# Older upgrade hooks may have backed up a browser cookie. Never restore it.
if [ -d "$OLD/data" ]; then
  chmod 700 "$OLD" "$OLD/data"
  for F in auth.json csrf_token status.json last_udp_values.json last_success.txt last_attempt.txt discovered_udp.json heartbeat_state.json last_udp_sent.json; do
    if [ -f "$OLD/data/$F" ]; then
      chmod 600 "$OLD/data/$F"
      if [ "$F" = auth.json ]; then
        # If the installer has retained an equally recent or newer valid
        # refresh token, do not overwrite it with the backup. Never log data.
        if [ -f "$LIVE_DATA/$F" ] && /usr/bin/python3 - "$OLD/data/$F" "$LIVE_DATA/$F" <<'PY'
import json, os, sys
def stamp(path):
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        if not isinstance(obj, dict) or not isinstance(obj.get("refresh_token"), str) or not obj["refresh_token"].strip():
            return None
        try:
            return float(obj.get("updated_at") or os.stat(path).st_mtime)
        except (ValueError, TypeError):
            return os.stat(path).st_mtime
    except (OSError, ValueError, TypeError):
        return None
backup, current = map(stamp, sys.argv[1:])
sys.exit(0 if current is not None and (backup is None or current >= backup) else 1)
PY
        then
          chmod 600 "$LIVE_DATA/$F"
        else
          TMP_AUTH=$(mktemp "$LIVE_DATA/.nw-auth.XXXXXX")
          if cp "$OLD/data/$F" "$TMP_AUTH" && chmod 600 "$TMP_AUTH" && mv -f -- "$TMP_AUTH" "$LIVE_DATA/$F"; then
            :
          else
            rm -f -- "$TMP_AUTH"
            exit 1
          fi
        fi
      else
        cp -a "$OLD/data/$F" "$LIVE_DATA/"
      fi
    fi
  done
fi

CFG="$ARGV5/config/plugins/$ARGV3/netatmo.cfg"
if [ -f "$CFG" ]; then
  add(){ grep -qiE "^[[:space:]]*$1[[:space:]]*=" "$CFG" 2>/dev/null || printf '%s=%s\n' "$1" "$2" >> "$CFG"; }
  add LOCALTIME 1
  add INTERVAL 5
  add UDPENABLED 1
  add HEARTBEAT 1
  add HEARTBEAT_KEY Netatmo.Heartbeat
  add HEARTBEAT_FAILURE_THRESHOLD 3
  add STALE_MINUTES 15
  add SEND_MODE all
  add LOG_MAX_KB 2560
  add LOG_LEVEL INFO
  # Legacy login removed: purge stored account credentials and session.
  chmod 600 "$CFG"
  sed -i -E -e '/^[[:space:]]*(USERNAME|PASSWORD)[[:space:]]*=/Id' -e 's/^[[:space:]]*AUTH_MODE[[:space:]]*=.*/AUTH_MODE=oauth/I' "$CFG"
  add AUTH_MODE oauth
  chmod 600 "$CFG" 2>/dev/null || true
fi

rm -f "$ARGV5/system/cron/cron.05min/$ARGV2" 2>/dev/null || true
rm -f "$ARGV5/data/plugins/$ARGV3/netatmo_cookies.json"
for F in auth.json csrf_token; do
  [ ! -f "$ARGV5/data/plugins/$ARGV3/$F" ] || chmod 600 "$ARGV5/data/plugins/$ARGV3/$F"
done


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
[ -n "$VER" ] || VER="1.2.0"
mkdir -p "$LBHOMEDIR/data/plugins/$ARGV3"
printf '%s\n' "$VER" > "$LBHOMEDIR/data/plugins/$ARGV3/version"
chmod 600 "$LBHOMEDIR/data/plugins/$ARGV3/version" 2>/dev/null || true

# Only release the guard after successful migration; do not delete another
# installer's guard. On an interrupted update the bounded keeper expires.
rm -rf "$OLD"
if [ -f "$GUARD" ] && [ "$(cat "$GUARD" 2>/dev/null)" = "$ARGV1" ]; then
  rm -f -- "$GUARD"
fi

exit 0
