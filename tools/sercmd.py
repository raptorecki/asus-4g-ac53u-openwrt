#!/usr/bin/env python3
"""Send one shell command to the router console and print the output.

Usage: sercmd.py [-t idle_timeout] [-T max_time] [-l logfile] "command"
Output ends after the marker line, or after idle_timeout seconds of silence.
"""
import argparse, serial, sys, time, uuid

ap = argparse.ArgumentParser()
ap.add_argument("cmd")
ap.add_argument("-p", "--port", default="/dev/ttyUSB0")
ap.add_argument("-t", "--idle", type=float, default=3.0)
ap.add_argument("-T", "--max", type=float, default=60.0)
ap.add_argument("-l", "--log")
a = ap.parse_args()

s = serial.Serial(a.port, 115200, timeout=0.2, rtscts=False, dsrdtr=False)
s.reset_input_buffer()
mark = "__END_%s__" % uuid.uuid4().hex[:8]
# The marker is printed by echo and split in the command text, so the echoed command line does not match it.
line = "%s; echo '%s''%s'\n" % (a.cmd, mark[:6], mark[6:])
s.write(line.encode())
buf, last, start = b"", time.time(), time.time()
while True:
    d = s.read(4096)
    if d:
        buf += d; last = time.time()
        if mark.encode() in buf:
            break
    elif time.time() - last > a.idle or time.time() - start > a.max:
        break
out = buf.decode("utf-8", "replace").replace("\r", "")
lines = out.split("\n")
if lines and a.cmd[:20] in lines[0]:
    lines = lines[1:]                     # drop echoed command
out = "\n".join(l for l in lines if mark not in l)
if a.log:
    with open(a.log, "a") as f:
        f.write("### %s\n%s\n" % (a.cmd, out))
sys.stdout.write(out + "\n")
