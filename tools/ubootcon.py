#!/usr/bin/env python3
"""U-Boot console helper for the 4G-AC53U (ASUS U-Boot 2012.07).

  ubootcon.py catch [-T 300]   listen passively; when the boot menu appears send ONLY '4'
                               (= "Entr boot command line interface", touches no flash),
                               then wait for the U-Boot prompt.
  ubootcon.py cmd "CMD" [-t 3] send one command at the U-Boot prompt, print the output.

Safety: commands that write flash or the environment are refused here
(saveenv, sf write/erase/update, nand write/erase, erase, protect, mtdparts, ubi write/create/remove,
 run, menu option keys). Read-only/RAM-only commands (help, printenv, version, loady, bootm, ...) pass.
"""
import argparse, re, serial, sys, time

FORBIDDEN = re.compile(r'\b(saveenv|env\s+save|erase|protect|mtdparts|run|reset|'
                       r'sf\s+(write|erase|update)|nand\s+(write|erase|scrub|markbad)|'
                       r'ubi\s+(write|create|remove|part)|ubifs|mw|nm|mm|cp|fatwrite|ext\w*write|'
                       r'tftpput|bootipq|setenv\s+bootcmd)\b')
MENU = b"Please choose the operation:"
PROMPT = re.compile(rb"\n[^\n]*# ?$")

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["catch", "cmd"])
ap.add_argument("command", nargs="?")
ap.add_argument("-p", "--port", default="/dev/ttyUSB0")
ap.add_argument("-t", "--idle", type=float, default=3.0)
ap.add_argument("-T", "--max", type=float, default=300.0)
ap.add_argument("-l", "--log", default="logs/uboot_console.txt")
ap.add_argument("--pre", help="(catch) shell command to send first, e.g. reboot")
a = ap.parse_args()

s = serial.Serial(a.port, 115200, timeout=0.05)
log = open(a.log, "ab")

def rd():
    d = s.read(4096)
    if d:
        log.write(d); log.flush()
        sys.stdout.write(d.decode("latin-1").replace("\r", "")); sys.stdout.flush()
    return d

if a.mode == "catch":
    log.write(b"\n### catch\n")
    if a.pre:
        s.write(a.pre.encode() + b"\n"); s.flush(); print("[ubootcon] sent pre-command %r" % a.pre)
    buf, start = b"", time.time()
    while MENU not in buf:
        buf = (buf + rd())[-4096:]
        if time.time() - start > a.max:
            sys.exit("\n[ubootcon] menu not seen within %ds; sent nothing" % a.max)
    time.sleep(0.05)
    buf += rd()
    s.write(b"4"); s.flush()
    print("\n[ubootcon] menu seen -> sent '4'")
    buf, t0 = b"", time.time()
    while time.time() - t0 < 10:
        buf += rd()
        if PROMPT.search(buf.replace(b"\r", b"")):
            print("\n[ubootcon] at U-Boot prompt"); sys.exit(0)
    sys.exit("\n[ubootcon] no prompt seen after '4' (check output above)")

cmd = a.command or ""
if FORBIDDEN.search(cmd):
    sys.exit("[ubootcon] refused (flash/env-writing or unsafe command): %r" % cmd)
log.write(b"\n### cmd %s\n" % cmd.encode())
s.reset_input_buffer()
s.write(cmd.encode() + b"\r"); s.flush()
buf, last, start = b"", time.time(), time.time()
while True:
    d = rd()
    if d:
        buf += d; last = time.time()
    elif time.time() - last > a.idle or time.time() - start > a.max:
        break
