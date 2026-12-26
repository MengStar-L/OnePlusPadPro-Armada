grep -qx 'ID=armada' usr/lib/os-release
grep -qx 'distribution=armada' etc/caihong-rootfs-build-info
grep -q '^armada:x:1000:1000:' etc/passwd
test -x var/home/armada/.local/share/Steam/steamrtarm64/steam
test -f usr/share/wayland-sessions/plasma.desktop
test -d usr/share/applications
test -f usr/lib/firmware/novatek/DT-novatek-nt36532.bin
test -d usr/lib/modules/7.4.0-g13eb708bbb65
for f in bash blockdev kdialog ip sshd dnsmasq kscreen-doctor ss FEX gamescope; do test -x usr/bin/$f; done
echo 'base checked'
mkdir -p etc/systemd/system-generators etc/systemd/system/iio-sensor-proxy.service.d
for g in systemd-gpt-auto-generator bootc-systemd-generator; do ln -sf /dev/null etc/systemd/system-generators/$g; done
for u in caihong-adbd.service caihong-mark-boot-successful.service caihong-grow-rootfs.service caihong-greeter-autosleep.service armada-bootimg-sync.service armada-esp-rename.service armada-boot-hotkeys.service armada-update-reserve.service armada-session-default.service armada-mtp.service armada-splash-early.service armada-splash-stall.service armada-splash-poweroff-screen.service armada-splash-reboot-screen.service bootloader-update.service bootc-fetch-apply-updates.timer bootc-fetch-apply-updates.service bootc-generic-growpart.service bootc-finalize-staged.service systemd-repart.service systemd-growfs-root.service systemd-boot-update.service systemd-bless-boot.service udisks2.service sshd.service sshd.socket sshd@.service NetworkManager-wait-online.service; do
 f=etc/systemd/system/$u
 if test -f "$f" && ! test -L "$f"; then mkdir -p etc/opd-original; mv "$f" etc/opd-original/;fi
 ln -sfn /dev/null "$f"
 for dir in etc/systemd/system/*.wants; do if test -L "$dir/$u"; then unlink "$dir/$u"; fi;done
done
printf 'PARTUUID=@UUID@ / ext4 rw,noatime 0 1\n' >etc/fstab
sh /kit/storage.sh
sed -i 's/^Session=.*/Session=plasma.desktop/' etc/sddm.conf.d/armada.conf
grep -qx 'User=armada' etc/sddm.conf.d/armada.conf
grep -qx 'Session=plasma.desktop' etc/sddm.conf.d/armada.conf
