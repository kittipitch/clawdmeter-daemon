---
name: smalltv-ota-flash-verify
description: Use when proving a SmallTV OTA flash landed on the unit.
category: firmware
---

# SmallTV OTA: prove the flash by sha and settings export

Directive: a flash counts as done only when the unit's own `/api/status` reports the expected sha and the settings export matches the pre-flash copy. The curl exit code proves nothing.

- Resolve the unit by its `.local` name right before flashing (`dscacheutil -q host -a name <unit>.local`). Never trust a written IP.
- Save `/api/export` to scratch before the upload. Delete the copies after the check.
- Upload the `firmware.bin` from the build directory with `curl -F firmware=@... http://<ip>/update`, then poll `/api/status` every 5 s for up to 3 min until `sha` equals the commit short sha. Record `oom`; it must be 0.
- Re-export and `cmp` against the pre-flash copy. Identical means settings survived.
- Run the gate and audit rules in `playbook/flash.md` before the upload; this skill covers only the proof after it.
- `.local` can time out right after a flash while the IP answers. Before calling a unit down, check it by IP and the Pi-hole DHCP log.
- Stock unit, two hops: hop 1 joins the `SmallTV-Loader` AP and sends the image; hop 2 verifies on the `SmallTV-Setup` AP. Hold hop 1 until the link test passes 30/30. Join the AP with `sudo nmcli` over ssh. Borrow Wi-Fi only when the ssh session runs over Ethernet.
- Stock firmware can keep the home Wi-Fi password on flash. Verify no saved passwords after the flash, and warn the owner before giving a unit away.
