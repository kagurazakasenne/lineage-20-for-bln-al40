#!/usr/bin/env python3
"""Extract vendor.huawei.hardware.perfgenius@1.0.so (64-bit & 32-bit) from a stock BLN-AL40 vendor.img.

The ROM ships perfgenius@2.0, while the camera stack library (hwcam.hi6250.m.BERLIN.so)
still links against perfgenius@1.0. Both files are pulled from your own stock firmware image
so no Huawei proprietary library is redistributed in this git repository.

Usage:
    python3 extract_perfgenius.py /path/to/stock_vendor.img /tmp/pf1

Requires: debugfs (part of e2fsprogs). Works on non-root user.
"""
import os
import subprocess
import sys


def dump(img, src, dst):
    subprocess.check_call(['debugfs', '-R', 'dump %s %s' % (src, dst), img],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    img, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    f64 = os.path.join(outdir, 'perfgenius1_64.so')
    f32 = os.path.join(outdir, 'perfgenius1_32.so')
    dump(img, '/lib64/vendor.huawei.hardware.perfgenius@1.0.so', f64)
    dump(img, '/lib/vendor.huawei.hardware.perfgenius@1.0.so', f32)
    for p in (f64, f32):
        if not os.path.exists(p) or os.path.getsize(p) < 10000:
            sys.exit('Extraction failed for ' + p)
        print('OK', p, os.path.getsize(p), 'bytes')


if __name__ == '__main__':
    main()
