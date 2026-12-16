#!/usr/bin/env bash
# Point the Pi's NFS share (/mnt/nani, which holds sma.img for /mnt/sma) at a new server address.
# Used for the direct cable Pi <-> nani (169.254.10.1, fixed), or if nani's Wi-Fi IP ever changes.
#   bash deploy/nani_set_address.sh 169.254.10.1
# Stops the timers, remounts, checks, restarts the timers. Safe to re-run.
set -euo pipefail
NEW="${1:?usage: $0 <server-address>}"
NANI=/mnt/nani
MNT=/mnt/sma
EXPORT=/srv/pi-data
REPO="$HOME/stock-market-analyzer"
TIMERS="trader-collect-daily.timer trader-collect-news.timer trader-paper.timer trader-collect-hourly.timer
        trader-collect-extra.timer sipwatch-daily.timer sipwatch-weekly.timer sipwatch-disk.timer"
step() { echo; echo "==> $*"; }

step "Server reachable at $NEW?"
timeout 5 bash -c "</dev/tcp/$NEW/2049" || { echo "!! no NFS on $NEW:2049 (export / ufw / cable?)"; exit 1; }

step "Stop timers and wait for running jobs"
systemctl --user stop $TIMERS
for i in $(seq 1 120); do
  busy=$(systemctl --user list-units --state=activating,active --no-legend 'trader-*.service' 'sipwatch-*.service' | awk '{print $1}')
  [ -z "$busy" ] && break
  echo "  waiting for: $busy"; sleep 10
done
[ -z "$busy" ] || { echo "!! still running: $busy"; exit 1; }

step "Unmount, change /etc/fstab, remount"
mountpoint -q "$MNT" && sudo umount "$MNT"
findmnt -t nfs4 "$NANI" >/dev/null && sudo umount "$NANI"
[ -f /etc/fstab.bak-nfs-addr ] || sudo cp /etc/fstab /etc/fstab.bak-nfs-addr
sudo sed -i -E "s|^[^ #]+:$EXPORT $NANI |$NEW:$EXPORT $NANI |" /etc/fstab
grep -E " ($NANI|$MNT) " /etc/fstab
sudo systemctl daemon-reload
sudo systemctl restart mnt-nani.automount
ls "$NANI" >/dev/null
findmnt -t nfs4 "$NANI"
sudo mount "$MNT"
losetup -a | grep -F "$NANI/sma.img"
ls -l "$REPO/data/"

step "Restart timers"
systemctl --user start $TIMERS
systemctl --user list-timers 'trader-*' 'sipwatch-*' --no-pager
