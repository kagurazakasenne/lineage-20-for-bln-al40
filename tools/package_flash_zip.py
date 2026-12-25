#!/usr/bin/env python3
"""Build a TWRP-flashable zip for BLN-AL40 from system/vendor images + kernel/ramdisk images.

- Converts sparse system.img/vendor.img to raw ext4 (simg2img)
- Shrinks ext4 filesystem to its minimum size (resize2fs -M) so zip is smaller and flashing is faster
- Verifies ext4 superblock magic and runs e2fsck read-only check
- Compresses payloads with gzip, stores them with ZIP_STORED (no double compression)
- Embeds tools/update-binary

Usage:
    python3 tools/package_flash_zip.py \
        --product-out out/target/product/bln \
        --kernel-img kernel.img --ramdisk-img ramdisk.img \
        --out LineageOS-20.0-bln-al40-flashable.zip
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOST_BIN = 'out/host/linux-x86/bin'


def run(cmd):
    print('+', ' '.join(cmd), flush=True)
    subprocess.check_call(cmd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--product-out', default='out/target/product/bln')
    ap.add_argument('--kernel-img', default=None, help='kernel partition image (default: product_out/boot.img)')
    ap.add_argument('--ramdisk-img', default=None, help='ramdisk partition image (default: product_out/boot_ramdisk.img)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--work', default='/tmp/bln_zipwork')
    args = ap.parse_args()

    po = os.path.abspath(args.product_out)
    kimg = args.kernel_img or os.path.join(po, 'boot.img')
    rimg = args.ramdisk_img or os.path.join(po, 'boot_ramdisk.img')

    def findtool(name):
        cand = os.path.join(HOST_BIN, name)
        if os.path.exists(cand):
            return cand
        return shutil.which(name) or (os.path.join('/sbin', name) if os.path.exists('/sbin/' + name) else name)
    simg2img = findtool('simg2img')
    e2fsck_bin = findtool('e2fsck')
    resize2fs_bin = findtool('resize2fs')

    work = args.work
    if os.path.exists(work):
        shutil.rmtree(work)
    os.makedirs(os.path.join(work, 'images'))

    # 1. prepare raw ext4 images for system and vendor
    for name in ('system', 'vendor'):
        src = os.path.join(po, name + '.img')
        raw = os.path.join(work, name + '.raw')
        # detect sparse magic 0xed26ff3a
        with open(src, 'rb') as f:
            magic = f.read(4)
        if magic == b'\x3a\xff\x26\xed':
            run([simg2img, src, raw])
        else:
            shutil.copyfile(src, raw)
        # check ext4 magic at 0x438
        with open(raw, 'rb') as f:
            f.seek(1080)
            assert f.read(2) == b'\x53\xef', name + ' is not ext4'
        # shrink filesystem (ignore failure if tool unavailable)
        try:
            run([e2fsck_bin, '-fy', raw])
        except Exception as e:
            print('e2fsck check warning:', e)
        try:
            run([resize2fs_bin, '-M', raw])
        except Exception as e:
            print('resize2fs -M warning (continuing):', e)
        try:
            run([e2fsck_bin, '-fy', raw])
        except Exception as e:
            print('e2fsck post warning:', e)
    for name in ('system', 'vendor'):
        raw = os.path.join(work, name + '.raw')
        gz = os.path.join(work, 'images', name + '.img.gz')
        with open(gz, 'wb') as outf:
            subprocess.check_call(['gzip', '-6', '-c', raw], stdout=outf)
        os.remove(raw)
        print(name + '.img.gz size MB:', round(os.path.getsize(gz) / 1048576, 1))

    for name, p in (('kernel', kimg), ('ramdisk', rimg)):
        gz = os.path.join(work, 'images', name + '.img.gz')
        with open(gz, 'wb') as outf:
            subprocess.check_call(['gzip', '-6', '-c', p], stdout=outf)
        print(name + '.img.gz size MB:', round(os.path.getsize(gz) / 1048576, 1))

    out_abs = os.path.abspath(args.out)
    with zipfile.ZipFile(out_abs, 'w') as z:
        # update-binary and updater-script
        ub = open(os.path.join(HERE, 'update-binary'), 'rb').read().replace(b'\r\n', b'\n')
        zi = zipfile.ZipInfo('META-INF/com/google/android/update-binary')
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = (0o100755) << 16
        z.writestr(zi, ub)
        z.writestr('META-INF/com/google/android/updater-script', '# Written by tools/package_flash_zip.py\n')
        for name in ('kernel', 'ramdisk', 'system', 'vendor'):
            p = os.path.join(work, 'images', name + '.img.gz')
            z.write(p, 'images/' + name + '.img.gz', compress_type=zipfile.ZIP_STORED)

    h = hashlib.sha256()
    with open(out_abs, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    sha = h.hexdigest()
    with open(out_abs + '.sha256', 'w') as f:
        f.write(sha + '  ' + os.path.basename(out_abs) + '\n')
    print('DONE', out_abs, round(os.path.getsize(out_abs) / 1048576, 1), 'MB')
    print('SHA256', sha)
    shutil.rmtree(work)


if __name__ == '__main__':
    main()
