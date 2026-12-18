#!/bin/sh
set -e
umask 077
ARGV1=$1; ARGV3=$3; ARGV5=$5
BACKUP="/tmp/$ARGV1/_upgrade"
LIVE_DATA="$ARGV5/data/plugins/$ARGV3"
LIVE_CONFIG="$ARGV5/config/plugins/$ARGV3"
GUARD="$ARGV5/data/plugins/.$ARGV3.upgrade"

# The old 1.1.0/1.1.1 workers already honor these flock files. Drain them
# before the backup; do not kill a worker during Netatmo token rotation.
# The bounded keeper below retains the locks until the postupgrade hook
# completes. New versions also check the guard outside the replaced folder.
mkdir -p "$ARGV5/data/plugins"
guard_active() {
  [ -f "$GUARD" ] || return 1
  MT=$(stat -c %Y "$GUARD" 2>/dev/null) || return 1
  AGE=$(($(date +%s) - MT))
  [ "$AGE" -ge -60 ] && [ "$AGE" -lt 600 ]
}
if guard_active; then
  echo "Netatmo: Ein Plugin-Update ist bereits aktiv." >&2
  exit 1
fi
if [ -d "$LIVE_DATA" ]; then
  exec 5<>"$LIVE_DATA/scheduler.flock"
  flock -w 190 5 || { echo "Netatmo: Scheduler-Sperre nicht verfügbar." >&2; exit 1; }
  exec 6<>"$LIVE_DATA/worker.flock"
  flock -w 190 6 || { echo "Netatmo: Worker-Sperre nicht verfügbar." >&2; exit 1; }
fi
if [ -d "$LIVE_CONFIG" ]; then
  exec 7<>"$LIVE_CONFIG/netatmo.cfg.flock"
  flock -w 190 7 || exit 1
fi
if [ -d "$LIVE_DATA" ]; then
  exec 8<>"$LIVE_DATA/auth.json.flock"
  flock -w 190 8 || exit 1
fi
if [ -d "$LIVE_CONFIG" ]; then
  exec 9<>"$LIVE_CONFIG/udp_selection.json.flock"
  flock -w 190 9 || exit 1
fi
if guard_active; then
  echo "Netatmo: Ein Plugin-Update ist bereits aktiv." >&2
  exit 1
fi
guard_owned() { [ -f "$GUARD" ] && [ "$(cat "$GUARD" 2>/dev/null)" = "$ARGV1" ]; }
remove_owned_guard() {
  if guard_owned; then rm -f -- "$GUARD"; fi
}
TMP_GUARD=$(mktemp "$ARGV5/data/plugins/.netatmo-upgrade.XXXXXX")
printf '%s\n' "$ARGV1" > "$TMP_GUARD"
mv -f -- "$TMP_GUARD" "$GUARD"
trap 'remove_owned_guard' 0
trap 'exit 1' HUP INT TERM

mkdir -p "$BACKUP/config" "$BACKUP/data"
chmod 700 "$BACKUP" "$BACKUP/config" "$BACKUP/data"

# Preserve only persistent user configuration and small runtime state.
# Logs are intentionally not copied; they are not configuration and can make upgrades slow.
if [ -d "$ARGV5/config/plugins/$ARGV3" ]; then
  mkdir -p "$BACKUP/config/$ARGV3"
  chmod 700 "$BACKUP/config/$ARGV3"
  for F in netatmo.cfg udp_selection.json; do
    if [ -f "$ARGV5/config/plugins/$ARGV3/$F" ]; then
      cp -a "$ARGV5/config/plugins/$ARGV3/$F" "$BACKUP/config/$ARGV3/"
      chmod 600 "$BACKUP/config/$ARGV3/$F"
    fi
  done
  CFG="$BACKUP/config/$ARGV3/netatmo.cfg"
  if [ -f "$CFG" ]; then
    # No account credentials in the new backup; case and whitespace independent.
    chmod 600 "$CFG"
    sed -i -E '/^[[:space:]]*(USERNAME|PASSWORD)[[:space:]]*=/Id' "$CFG"
  fi
fi
for f in auth.json csrf_token status.json last_udp_values.json last_success.txt last_attempt.txt discovered_udp.json heartbeat_state.json last_udp_sent.json; do
  if [ -f "$ARGV5/data/plugins/$ARGV3/$f" ]; then
    cp -a "$ARGV5/data/plugins/$ARGV3/$f" "$BACKUP/data/"
    chmod 600 "$BACKUP/data/$f"
  fi
done

# Keep the old inode locks across the installer phases, even if the old
# plugin directory is replaced. No persistent service: after at most ten
# minutes an interrupted installation automatically releases all locks.
(
  trap - 0
  trap '' HUP
  I=0
  while guard_owned && guard_active && [ "$I" -lt 600 ]; do
    sleep 1
    I=$((I+1))
  done
  remove_owned_guard
) </dev/null >/dev/null 2>&1 &
# The lock keeper now owns the inherited descriptors.
trap - 0
exit 0
