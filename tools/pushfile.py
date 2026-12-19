#!/usr/bin/env python3
"""Push a binary file to the router shell over the serial console: gzip, then short printf-octal lines,
waiting for the prompt after each line; finally gunzip and compare md5.  Usage: pushfile.py SRC DST"""
import gzip, hashlib, re, serial, sys, time
src, dst = sys.argv[1], sys.argv[2]
raw = open(src, "rb").read(); data = gzip.compress(raw, 9); CH = 48
s = serial.Serial("/dev/ttyUSB0", 115200, timeout=0.05)
def cmd(line, timeout=10):
    s.reset_input_buffer(); s.write(line.encode() + b"\n"); buf = b""; t = time.time()
    while time.time() - t < timeout:
        buf += s.read(4096)
        if re.search(rb"# $", buf.replace(b"\r", b"")): return buf
    raise SystemExit("no prompt after: %r ... got %r" % (line[:60], buf[-120:]))
cmd("rm -f %s.gz %s" % (dst, dst))
for i in range(0, len(data), CH):
    cmd("printf '%s' >>%s.gz" % ("".join("\\%03o" % b for b in data[i:i + CH]), dst))
out = cmd("gunzip -c %s.gz > %s && rm %s.gz && md5sum %s" % (dst, dst, dst, dst), 30).decode("latin-1")
want = hashlib.md5(raw).hexdigest()
print("gz %d bytes, %d lines; remote md5 %s" % (len(data), -(-len(data) // CH), "OK" if want + "  " + dst in out else "MISMATCH:\n" + out))
