 mkdir -p usr/local/sbin etc/systemd/system/sysinit.target.wants etc/systemd/system/graphical.target.wants
 cat >usr/local/sbin/opd-storage <<'END'
#!/usr/bin/bash
set -eu
export PATH=/usr/bin:/usr/sbin
grep -Fq 'root=PARTUUID=@UUID@' /proc/cmdline || exit 1
for part in /sys/block/sd?/*/partition; do
  p=$(dirname "$part")
  if grep -qx 'PARTNAME=linux' "$p/uevent"; then
    test "$(cat "$p/size")" = 134217728
    test "$(cat "$p/start")" = 356229080
    grep -q " $(cat "$p/dev") / / " /proc/self/mountinfo
    rootdev=$(basename "$(dirname "$p")")
  fi
done
test -n "$rootdev"
for disk in /sys/block/sd?; do
  if (( $(cat "$disk/device/queue_depth") > 8 )); then echo 8 > "$disk/device/queue_depth"; fi
  for f in "$disk"/*/partition; do
    test -f "$f" || continue
    part=$(dirname "$f")
    if ! grep -qx 'PARTNAME=linux' "$part/uevent"; then
      blockdev --setro "/dev/$(basename "$part")"
    fi
  done
  if [[ "$(basename "$disk")" != "$rootdev" ]]; then blockdev --setro "/dev/$(basename "$disk")"; fi
done
echo linux > /run/opd-storage-ok
END
 cat >etc/systemd/system/opd-storage.service <<'END'
[Unit]
Description=Protect non-Linux volumes and limit UFS queue depth
DefaultDependencies=no
Before=systemd-udev-trigger.service sysinit.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/opd-storage
RemainAfterExit=yes
END
 ln -s ../opd-storage.service etc/systemd/system/sysinit.target.wants/opd-storage.service
 cat >usr/local/sbin/opd-status <<'END'
#!/usr/bin/bash
set -eu
export PATH=/usr/bin:/usr/sbin
test "$(uname -r)" = 7.4.0-g13eb708bbb65
grep -Fq 'root=PARTUUID=@UUID@' /proc/cmdline || exit 1
test -e /run/opd-storage-ok
test -d /sys/kernel/config/usb_gadget
shopt -s nullglob
devs=(/sys/class/udc/*)
(( ${#devs[@]} == 1 ))
test -z "$(ls -A /sys/kernel/config/usb_gadget)"
cd /sys/kernel/config/usb_gadget
mkdir opd
cd opd
echo 0x1d6b >idVendor
echo 0x0104 >idProduct
mkdir strings/0x409
echo OPDARMADA1 >strings/0x409/serialnumber
echo 'Caihong' >strings/0x409/manufacturer
echo 'Armada 44' >strings/0x409/product
mkdir configs/c.1 functions/ncm.usb0
ln -s functions/ncm.usb0 configs/c.1/
basename "${devs[0]}" >UDC
sleep 25
echo '' >UDC
rm configs/c.1/ncm.usb0
rmdir functions/ncm.usb0 configs/c.1 strings/0x409
cd ..
rmdir opd
END
 cat >etc/systemd/system/opd-status.service <<'END'
[Unit]
Description=Brief USB boot indication without a login or storage export
Wants=sys-kernel-config.mount
After=sys-kernel-config.mount multi-user.target
[Service]
Type=simple
ExecStart=/usr/local/sbin/opd-status
END
 mkdir -p etc/NetworkManager/conf.d
 printf '[device-opd-usb]\nmatch-device=interface-name:usb0\nmanaged=0\n' >etc/NetworkManager/conf.d/99-opd-usb.conf
 ln -s ../opd-status.service etc/systemd/system/graphical.target.wants/opd-status.service
 chmod 755 usr/local/sbin/opd-storage usr/local/sbin/opd-status
