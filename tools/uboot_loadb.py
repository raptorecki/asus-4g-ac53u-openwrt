#!/usr/bin/env python3
"""Load a file into U-Boot RAM with 'loadb ADDR' (Kermit). Writes RAM only.

Kermit escapes control bytes (incl. 0x00, which this U-Boot console appears to drop) as '#'+printable
and, with QBIN '&' negotiated, high-bit bytes as '&'+... so only printable 7-bit chars go on the wire
(plus the SOH packet mark and CR).
Usage: uboot_loadb.py FILE [ADDR]      env: MAXL (default 94), QBIN (default '&', 'N' = raw 8-bit)
"""
import os, serial, sys, time

fn = sys.argv[1]; addr = sys.argv[2] if len(sys.argv) > 2 else "0x84000000"
data = open(fn, "rb").read()
MAXL = int(os.environ.get("MAXL", "94")); QBIN = os.environ.get("QBIN", "&")
QCTL = ord('#'); MARK = 1; EOL = 13
s = serial.Serial("/dev/ttyUSB0", 115200, timeout=0.05)
log = open("logs/uboot_console.txt", "ab")

tochar = lambda x: x + 32
unchar = lambda c: c - 32
ctl = lambda c: c ^ 64

def chk1(b):
    t = sum(b)
    return tochar((t + ((t & 0xC0) >> 6)) & 0x3F)

def packet(seq, typ, payload):
    body = bytes([tochar(len(payload) + 3), tochar(seq % 64), ord(typ)]) + payload
    return bytes([MARK]) + body + bytes([chk1(body), EOL])

def read_packet(timeout):
    t = time.time(); buf = b""
    while time.time() - t < timeout:
        d = s.read(1)
        if not d: continue
        if d[0] == MARK: buf = b""; continue_mark = True; break
        buf += d
    else:
        return None, buf
    n = s.read(1)
    if not n: return None, buf
    ln = unchar(n[0]); rest = b""
    t = time.time()
    while len(rest) < ln and time.time() - t < timeout:
        rest += s.read(ln - len(rest))
    if len(rest) < ln: return None, buf
    body = n + rest[:-1]
    if chk1(body) != rest[-1]: return ("BADCHK", None, None), buf
    return (chr(rest[1]), unchar(rest[0]), rest[2:-1]), buf

use_qbin = False
def encode(chunk_iter_bytes, room):
    """Encode bytes from the front of the remaining data into <= room chars; return (encoded, used)."""
    out = bytearray(); used = 0
    for c in chunk_iter_bytes:
        e = bytearray()
        if use_qbin and c & 0x80:
            e.append(ord(QBIN)); c &= 0x7F
        c7 = c & 0x7F
        if c7 < 32 or c7 == 127:
            e += bytes([QCTL, ctl(c)])
        elif c7 == QCTL or (use_qbin and c7 == ord(QBIN)):
            e += bytes([QCTL, c])
        else:
            e.append(c)
        if len(out) + len(e) > room: break
        out += e; used += 1
    return bytes(out), used

def send(seq, typ, payload, tries=15):
    pkt = packet(seq, typ, payload)
    for i in range(tries):
        s.write(pkt); s.flush()
        r, junk = read_packet(3)
        if junk: log.write(junk)
        if r and r[0] == 'Y' and r[1] == seq % 64: return r[2]
        print("\n%s seq %d: reply %r junk %r (try %d)" % (typ, seq, r, junk[-60:], i + 1)); sys.stdout.flush()
    sys.exit("giving up on %s seq %d" % (typ, seq))

s.reset_input_buffer()
s.write(("loadb %s\r" % addr).encode()); time.sleep(1.0)
hello = s.read(4096); log.write(hello); print(hello.decode("latin-1").replace("\r", ""))
if b"kermit" not in hello: sys.exit("loadb not ready")

# S packet: MAXL TIME NPAD PADC EOL QCTL QBIN CHKT REPT
sinit = bytes([tochar(MAXL), tochar(5), tochar(0), ctl(0), tochar(EOL), QCTL, ord(QBIN), ord('1'), ord(' ')])
rp = send(0, 'S', sinit)
print("receiver params:", rp)
his_qbin = chr(rp[6]) if len(rp) > 6 else 'N'
use_qbin = QBIN not in ('N', 'Y') and his_qbin in ('Y', QBIN)
his_maxl = unchar(rp[0]) if rp else 80
print("8-bit prefixing:", use_qbin, "| receiver MAXL:", his_maxl)
room = min(MAXL, his_maxl) - 3 - 2       # minus SEQ,TYPE,CHECK and margin for a 2-3 char escape
seq = 1
send(seq, 'F', os.path.basename(fn).encode()[:room]); seq += 1
off, t0, last = 0, time.time(), 0
while off < len(data):
    enc, used = encode(data[off:off + room], room)
    send(seq, 'D', enc); seq += 1; off += used
    if time.time() - last > 15:
        last = time.time(); el = last - t0
        print("%8d / %d  %4.0fs  %.1f KiB/s  ETA %.0f min" % (off, len(data), el, off / 1024 / el, (len(data) - off) / (off / el) / 60))
        sys.stdout.flush()
send(seq, 'Z', b""); seq += 1
send(seq, 'B', b"")
time.sleep(1.5); out = s.read(4096); log.write(out)
print("\nsent %d bytes in %.0fs\n%s" % (len(data), time.time() - t0, out.decode("latin-1").replace("\r", "")))
