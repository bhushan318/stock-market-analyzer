#!/usr/bin/env bash
# Move the data image (sma.img: market.db, paper/exec DBs) from the USB disk to the Ubuntu server.
#
# The jobs keep running on the Pi; only the storage moves. The server exports a folder over NFS,
# the Pi mounts it at /mnt/nani (hard mount: if the Wi-Fi drops, disk I/O waits and resumes
# instead of failing like a pulled USB disk), and the same ext4 image is loop-mounted at /mnt/sma
# from there. SQLite sees a local ext4 file system, so its locking stays safe.
# The old image on the USB disk is left untouched as a fallback.
#
# ONE-TIME on the server (nani), as bhushan318:
#   sudo apt-get install -y nfs-kernel-server
#   sudo mkdir -p /srv/pi-data && sudo chown bhushan318:bhushan318 /srv/pi-data
#   sudo mkdir -p /etc/exports.d
#   echo '/srv/pi-data 192.168.29.0/24(rw,sync,no_subtree_check,all_squash,anonuid=1000,anongid=1000)' \
#     | sudo tee /etc/exports.d/pi-data.exports
#   sudo exportfs -ra
#   sudo ufw allow from 192.168.29.0/24 to any port nfs
#
# Then on the Pi (in tmux: it reads the whole 10 GB image off the USB disk):
#   bash deploy/move_data_to_server.sh
# Safe to re-run: every step checks before acting.
#
# Undo:  stop the timers, sudo umount /mnt/sma, sudo cp /etc/fstab.bak-nfs /etc/fstab,
#        sudo systemctl daemon-reload, sudo mount /mnt/sma, start the timers.
set -euo pipefail

SERVER="${SERVER:-192.168.29.129}"   # DHCP and the router can't reserve it: if it changes, fix it in /etc/fstab
EXPORT=/srv/pi-data
NANI=/mnt/nani
MNT=/mnt/sma
OLD_IMG=/mnt/ehd/pi-data/sma.img
IMG="$NANI/sma.img"
REPO="$HOME/stock-market-analyzer"
TIMERS="trader-collect-daily.timer trader-collect-news.timer trader-paper.timer trader-collect-hourly.timer
        trader-collect-extra.timer sipwatch-daily.timer sipwatch-weekly.timer sipwatch-disk.timer"

step() { echo; echo "==> $*"; }

step "NFS share $SERVER:$EXPORT -> $NANI (fstab: hard, nofail, automount)"
sudo mkdir -p "$NANI"
if ! grep -Fqs " $NANI " /etc/fstab; then
  sudo cp /etc/fstab /etc/fstab.bak-nfs
  echo "$SERVER:$EXPORT $NANI nfs4 rw,hard,noatime,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=30 0 0" \
    | sudo tee -a /etc/fstab
  sudo systemctl daemon-reload
fi
# daemon-reload only generates mnt-nani.automount; it is started at boot, so start it now
systemctl is-active -q mnt-nani.automount || sudo systemctl start mnt-nani.automount
ls "$NANI" >/dev/null   # wakes the automount
if ! findmnt -t nfs4 "$NANI" >/dev/null; then
  echo "automount did not bring up the share; mounting directly to see the error:"
  sudo mount -t nfs4 -o rw,hard,noatime "$SERVER:$EXPORT" "$NANI" \
    || { echo "!! $NANI did not mount - check the server steps at the top of this script"; exit 1; }
fi
findmnt "$NANI"
touch "$NANI/.write-test" && rm "$NANI/.write-test" || { echo "!! $NANI is not writable - check the export"; exit 1; }
df -h "$NANI" | tail -1

if [ ! -f "$IMG" ]; then
  step "Stop timers and wait for running jobs"
  systemctl --user stop $TIMERS
  for i in $(seq 1 120); do
    busy=$(systemctl --user list-units --state=activating,active --no-legend 'trader-*.service' 'sipwatch-*.service' | awk '{print $1}')
    [ -z "$busy" ] && break
    echo "  waiting for: $busy"; sleep 10
  done
  [ -z "$busy" ] || { echo "!! still running: $busy"; exit 1; }

  step "Unmount $MNT and copy the image to the server (reads 10 GB, sends only the used part)"
  mountpoint -q "$MNT" && sudo umount "$MNT"
  [ -f "$OLD_IMG" ] || { echo "!! $OLD_IMG not found - is the USB disk mounted?"; exit 1; }
  cp --sparse=always "$OLD_IMG" "$IMG.tmp"
  sync
  step "Check the copy"
  /sbin/e2fsck -fn "$IMG.tmp"
  mv "$IMG.tmp" "$IMG"
else
  step "Image already on the server: $IMG"
fi

step "Point $MNT at the server copy (fstab)"
if grep -Fqs "$OLD_IMG $MNT " /etc/fstab; then
  [ -f /etc/fstab.bak-nfs ] || sudo cp /etc/fstab /etc/fstab.bak-nfs
  mountpoint -q "$MNT" && sudo umount "$MNT"
  sudo sed -i "s|^$OLD_IMG $MNT .*|$IMG $MNT ext4 loop,noatime,nofail,_netdev,x-systemd.requires-mounts-for=$NANI 0 0|" /etc/fstab
  sudo systemctl daemon-reload
fi
grep -E " ($NANI|$MNT) " /etc/fstab
mountpoint -q "$MNT" || sudo mount "$MNT"
losetup -a | grep -F "$IMG" || { echo "!! $MNT is not backed by $IMG"; exit 1; }
df -h "$MNT" | tail -1

step "Database check"
cd "$REPO"
ls -l data/
sqlite3 data/market.db 'PRAGMA quick_check;'
.venv/bin/python -m trader collect status

step "Restart timers"
systemctl --user start $TIMERS
systemctl --user list-timers 'trader-*' 'sipwatch-*' --no-pager

cat <<EOF

Done. The old image stays on the USB disk ($OLD_IMG) as a fallback; delete it after a week or two.
Reboot once to confirm both mounts come back by themselves:
  sudo reboot      then:  df -h $NANI $MNT && ls -l $REPO/data/
EOF
