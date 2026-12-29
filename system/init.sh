#!/bin/sh
# Runs inside the isolated x86_64 image builder only.
export PATH=/sbin:/usr/sbin:/usr/bin:/bin HOME=/root LC_ALL=C PYTHONUTF8=1
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t proc proc /proc
mount -t sysfs sysfs /sys
(
 set -eu
 sh /load.sh
 test "$(cat /sys/block/vda/serial)" = OPD-KIT
 test "$(cat /sys/block/vda/size)" = @LINUX_SECTORS@
 test "$(cat /sys/block/vda/ro)" = 0
 test ! -e /dev/vdb
 apk --repositories-file /dev/null --no-network --no-progress add --force-non-repository /apk/*.apk
 e2fsck -fn /dev/vda
 resize2fs /dev/vda
 mount -t ext4 -o noatime,nosuid,nodev /dev/vda /mnt
 cd /mnt
 sh -eu /kit/base.sh
 mkdir -p etc/xdg/autostart var/home/armada/.config
 chown 1000:1000 var/home/armada/.config
 cp /kit/opd-display-session usr/local/bin/
 chmod 755 usr/local/bin/opd-display-session
 cp /kit/opd-display.desktop etc/xdg/autostart/
 cp /kit/90-opd-stop.conf etc/systemd/system/iio-sensor-proxy.service.d/
 cp /kit/kwinoutputconfig.json var/home/armada/.config/
 chown 1000:1000 var/home/armada/.config/kwinoutputconfig.json
 python3 -IB /kit/apps/install.py --vm
 test -x usr/local/sbin/opd-storage
 test -L etc/systemd/system/sysinit.target.wants/opd-storage.service
 test "$(readlink etc/systemd/system/armada-bootimg-sync.service)" = /dev/null
 test -x usr/lib/systemd/systemd
 sync
 cd /
 umount /mnt
 e2fsck -fn /dev/vda
 echo OPD_KIT_COMPLETE
)
sync
poweroff -f
