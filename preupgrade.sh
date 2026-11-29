#!/bin/sh
ARGV1=$1; ARGV3=$3; ARGV5=$5
BACKUP="/tmp/$ARGV1/_upgrade"
mkdir -p "$BACKUP/config" "$BACKUP/data"

# Preserve only persistent user configuration and small runtime state.
# Logs are intentionally not copied; they are not configuration and can make upgrades slow.
[ -d "$ARGV5/config/plugins/$ARGV3" ] && cp -a "$ARGV5/config/plugins/$ARGV3" "$BACKUP/config/"
for f in netatmo_cookies.json auth.json csrf_token status.json last_udp_values.json last_success.txt last_attempt.txt discovered_udp.json heartbeat_state.json last_udp_sent.json; do
  [ -f "$ARGV5/data/plugins/$ARGV3/$f" ] && cp -a "$ARGV5/data/plugins/$ARGV3/$f" "$BACKUP/data/"
done
exit 0
