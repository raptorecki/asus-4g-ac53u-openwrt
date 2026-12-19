# OpenWrt on the ASUS 4G-AC53U: device tree and helper scripts

Companion repository for the blog post *"OpenWrt on the ASUS 4G-AC53U: porting a 4G router without breaking its modem"*.

The ASUS 4G-AC53U is an IPQ4019 AC1200 router with an internal LTE module (ASKEY WWHC050, Qualcomm MDM9635) and two LAN
ports. Upstream OpenWrt support is under review. Once it's merged, install the official images instead of building from here.

| Upstream submission | Link |
|---|---|
| OpenWrt device support | https://github.com/openwrt/openwrt/pull/27658 |
| `qmi_wwan` entry (Linux netdev) | https://lore.kernel.org/netdev/20261218234326.2473304-1-marek@vanilla.pl/ |
| Wi-Fi board data (firmware_qca-wireless) | https://github.com/openwrt/firmware_qca-wireless/pull/218 (merged) |

> **Protect the LTE module.** Its RF calibration and IMEI live on the module's own flash and are unique to each unit.
> Nothing here writes to the module. Don't send firmware-update AT commands, don't write NV/EFS items, and don't raw-read
> the module's protected partitions.

## Contents

| Path | What it is |
|---|---|
| `dts/qcom-ipq4019-4g-ac53u.dts` | Device tree of the upstream port (OpenWrt main, kernel 6.18). |
| `patches/` | The three commits of the OpenWrt pull request, as `git format-patch` files. Apply them to OpenWrt main with `git am`. |
| `openwrt-main/files/` | Optional add-ons for the upstream port: LTE module power cycle, automatic LTE recovery, signal bar LEDs. |
| `openwrt-25.12-manual/files/` | The scripts of the manual install on OpenWrt 25.12 described in Part 1 of the post. Historical; superseded by the upstream port. |
| `tools/` | Host-side helpers for the serial console and the ASUS U-Boot. |

### Device tree and patches
* `0001` backports `lines-initial-states` for the `gpio-74x164` driver (Linux 7.3) to 6.18. The two 74HC595 shift registers
  drive most LEDs and the LTE module's power and control lines. With this property they come up in the stock pattern,
  and the module powers up by itself.
* `0002` adds `qmi_wwan` support for the module (05c6:9026 interface 6, with DTR). It's the same patch as sent to netdev.
* `0003` adds the device: DTS, image recipe (including `initramfs-factory.trx` for ASUS rescue mode), LEDs, network.
  The commit message has the hardware details, installation and revert steps, and the MAC address layout.

### `openwrt-main/files/` (optional add-ons for the upstream port)
| File | Purpose |
|---|---|
| `usr/sbin/ac53u-modem-cycle [SECONDS]` | Power-cycles the LTE module: `modem_power`, `modem_ctl2` and `modem_ctl3` low, wait (default 10 s), control lines high, then power. Switching only `modem_power` leaves the module half-powered through the control lines. |
| `usr/sbin/ac53u-lte-recover` + `etc/hotplug.d/usb/20-ac53u-lte-recover` | Works around an intermittent fault where the data call is "connected" but no traffic passes. Each time the module appears on USB, a checker waits 120 s. If `wwan_4` has no address by then, it power-cycles the module, at most twice per boot. Expects a `qmi` interface named `wwan` with IPv4 (`pdptype ip`). |
| `usr/sbin/ac53u-signal-leds` + `etc/init.d/ac53u-signal-leds` | Shows the LTE signal on the front signal bars. Every 30 s, while `wwan` is up, it reads RSRP with one read-only `uqmi --get-signal-info` and lights 1-4 blue bars (thresholds −90/−100/−110 dBm). LTE down or no reading lights all bars red. |

Install (on the router, as root, after copying the `files/` tree to `/`):
```sh
chmod 755 /usr/sbin/ac53u-* /etc/init.d/ac53u-signal-leds
/etc/init.d/ac53u-signal-leds enable && /etc/init.d/ac53u-signal-leds start
cat >> /etc/sysupgrade.conf <<'EOF'
/usr/sbin/ac53u-modem-cycle
/usr/sbin/ac53u-lte-recover
/etc/hotplug.d/usb/20-ac53u-lte-recover
/usr/sbin/ac53u-signal-leds
/etc/init.d/ac53u-signal-leds
EOF
```
The recovery checker logs to the system log (`logread -e ac53u-lte-recover`).

### `openwrt-25.12-manual/files/` (historical)
These ran on OpenWrt 25.12 with a hand-made device tree derived from the RT-AC58U (kernel 6.12, no 74x164 driver):
* `usr/sbin/ac53u-595` + `etc/init.d/ac53u-595`: bit-bang the 74HC595 chain from userspace at boot (power the LTE module, LEDs).
  The built-in `boot` and `cycle` sequences switch the module fully off first, then follow the stock pattern. Words passed
  in by hand must keep the module's control lines (Q2, Q3) and the USB power (Q5) high.
* `etc/hotplug.d/usb/20-ac53u-modem`: uses USB interface authorization so that only the AT ports and QMI are ever bound.
  DIAG and ADB stay unauthorized. Also binds `qmi_wwan` with the DTR quirk and starts `wwan`.
* `etc/board.d/04_ac53u_network`: puts the two LAN ports into `br-lan` (on 25.12 they were `lan3` and `lan4`).
* `usr/sbin/ac53u-lte-recover`: the recovery checker, using `ac53u-595` for the power cycle.

They don't apply to the upstream port, where the kernel handles all of this.

### `tools/` (host side, Python 3 + pyserial, default port `/dev/ttyUSB0`, 115200 8N1)
| Tool | Purpose |
|---|---|
| `sercmd.py "CMD"` | Runs one shell command on the router's serial console and prints the output. |
| `ubootcon.py catch` / `ubootcon.py cmd "CMD"` | Catches the U-Boot menu and answers only `4` (command line, writes nothing); runs U-Boot commands and refuses any that write flash or the environment. |
| `uboot_loadb.py FILE [ADDR]` | Loads a file into U-Boot's RAM with `loadb` (Kermit). YMODEM (`loady`) doesn't work on this U-Boot: its console drops NUL bytes. Check with `crc32` before `bootm`. |
| `pushfile.py` | Pushes a file to the router's shell over the serial console (gzip + printf), for when there's no network. |

The tools append console output to `logs/uboot_console.txt` (relative to the working directory). Create `logs/` first.

The serial header is J15 on the bottom side of the board: RX, TX, GND, VCC, 3.3 V. Connect GND, TX and RX only.

## License
* `dts/`: GPL-2.0-or-later OR MIT (see the SPDX header).
* `patches/`: the licences of the files they modify (OpenWrt and the Linux kernel: GPL-2.0).
* Everything else: GPL-2.0-or-later.

Texts in `LICENSES/`.
