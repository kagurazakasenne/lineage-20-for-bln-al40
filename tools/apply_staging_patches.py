#!/usr/bin/env python3
"""Apply the device-side fixes (verified on BLN-AL40) onto the built staging trees.

Run AFTER the ROM has been built normally, BEFORE repacking system/vendor images:

    python3 tools/apply_staging_patches.py \
        --product-out out/target/product/bln \
        --stock-libs-dir /path/to/extracted/perfgenius   # contains perfgenius1_64.so & perfgenius1_32.so

Then repack system & vendor images without re-installing modules over your edits:

    make snod vnod -j$(nproc)

Why a staging script instead of only device-tree makefiles: some fixes replace binary
blobs and generated prop files that come from prebuilt vendor blobs; patching staging
is deterministic and matches the flashable package released on GitHub.
"""
import argparse
import hashlib
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, 'bln_files')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--product-out', default='out/target/product/bln')
    ap.add_argument('--stock-libs-dir', required=True,
                    help='dir containing perfgenius1_64.so and perfgenius1_32.so')
    args = ap.parse_args()

    OUT = os.path.abspath(args.product_out)
    SYS = os.path.join(OUT, 'system')
    VEN = os.path.join(OUT, 'vendor')
    ODM = os.path.join(OUT, 'odm')
    for d in (SYS, VEN, ODM):
        if not os.path.isdir(d):
            sys.exit('Missing staging dir: ' + d)

    def read(p):
        with open(p, 'r', encoding='utf-8', newline='') as f:
            return f.read()

    def write(p, s):
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(s)

    def cp(src, dst, mode=0o644):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        os.chmod(dst, mode)
        print('COPY', dst)

    # 1. phone.prop global sed (properties merge across board-id sections)
    pp = os.path.join(VEN, 'phone.prop')
    s = read(pp)
    for pat, rep in [
        (r'ro\.config\.dsds_mode=cdma_gsm', 'ro.config.dsds_mode=umts_gsm'),
        (r'ro\.config\.hisi_cdma_supported=true', 'ro.config.hisi_cdma_supported=false'),
        (r'ro\.config\.support_wcdma_modem1=false', 'ro.config.support_wcdma_modem1=true'),
        (r'ro\.pwroff_card_if_tray_out=true', 'ro.pwroff_card_if_tray_out=false'),
        (r'ro\.cdma\.home\.operator\.numeric=46003', 'ro.cdma.home.operator.numeric='),
    ]:
        s, n = re.subn(pat, rep, s)
        print('phone.prop', pat, 'replaced', n)
    write(pp, s)

    # 2. vendor build.prop: telephony.lte_on_cdma_device=1 (fix SIM settings crash)
    vb = os.path.join(VEN, 'build.prop')
    s = read(vb)
    if 'telephony.lte_on_cdma_device' not in s:
        s = s.rstrip('\n') + '\ntelephony.lte_on_cdma_device=1\n'
    write(vb, s)

    # 3. fstab: /data on ext4, /metadata on reserved2 (idempotent)
    ft = os.path.join(VEN, 'etc', 'fstab.hi6250')
    s = read(ft)
    out, meta_done = [], False
    for line in s.splitlines():
        parts = line.split()
        if parts and parts[1] == '/metadata':
            if meta_done:
                continue
            meta_done = True
            line = '/dev/block/platform/hi_mci.0/by-name/reserved2    /metadata    ext4    noatime,nosuid,nodev,discard    wait,check,formattable'
        elif parts and parts[1] == '/data':
            line = '/dev/block/platform/hi_mci.0/by-name/userdata         /data                ext4     noatime,nosuid,nodev wait,check,latemount'
        out.append(line)
        if parts and parts[1] == '/odm' and not meta_done:
            out.append('/dev/block/platform/hi_mci.0/by-name/reserved2    /metadata    ext4    noatime,nosuid,nodev,discard    wait,check,formattable')
            meta_done = True
    write(ft, '\n'.join(out) + '\n')

    # 4. CameraDaemon hardcode BERLIN
    ic = os.path.join(VEN, 'etc/init/hw/init.hi6250.rc')
    s, n = re.subn(r'(service CameraDaemon /vendor/bin/CameraDaemon hi6250) \S+', r'\1 BERLIN', read(ic))
    write(ic, s)
    print('CameraDaemon lines fixed:', n)

    # 5. KM3 service runs as system (CFI/permission fixes)
    k3 = os.path.join(VEN, 'etc/init/android.hardware.keymaster@3.0-service.rc')
    s = read(k3).replace('user nobody', 'user system')
    s = re.sub(r'^\s*group .*\n', '    group system drmrpc log\n', s, count=1, flags=re.M)
    write(k3, s)

    # 6. Disable KM4 rc (its pure-soft impl has a CFI crash)
    k4 = os.path.join(VEN, 'etc/init/android.hardware.keymaster@4.0-service.rc')
    if os.path.exists(k4):
        dis = os.path.join(VEN, 'etc/init-disabled')
        os.makedirs(dis, exist_ok=True)
        shutil.move(k4, os.path.join(dis, 'android.hardware.keymaster@4.0-service.rc.bak'))

    # 7. Camera kernel patch module (see tools/hwcam_patch for source)
    ko_src = os.path.join(HERE, 'bln_files', 'hwcam_patch.ko')
    cp(ko_src, os.path.join(VEN, 'lib/modules/hwcam_patch.ko'))
    cp(os.path.join(FILES, 'hwcam_patch.rc'), os.path.join(VEN, 'etc/init/hwcam_patch.rc'))

    # 8. perfgenius@1.0 shared libs (missing on ROM, needed by hwcam.hi6250.m.BERLIN.so)
    cp(os.path.join(args.stock_libs_dir, 'perfgenius1_64.so'),
       os.path.join(VEN, 'lib64/vendor.huawei.hardware.perfgenius@1.0.so'))
    cp(os.path.join(args.stock_libs_dir, 'perfgenius1_32.so'),
       os.path.join(VEN, 'lib/vendor.huawei.hardware.perfgenius@1.0.so'))

    # 9. Copy sensor tuning .so from odm into vendor/lib64/hwcam (keep existing ddt/services)
    vd_hwcam = os.path.join(VEN, 'lib64/hwcam')
    os.makedirs(vd_hwcam, exist_ok=True)
    for f in sorted(os.listdir(os.path.join(ODM, 'lib64/hwcam'))):
        if f.endswith('.so'):
            cp(os.path.join(ODM, 'lib64/hwcam', f), os.path.join(vd_hwcam, f))
    print('vendor/lib64/hwcam .so count:', len([x for x in os.listdir(vd_hwcam) if x.endswith('.so')]))

    # 10. Vendor VINTF manifest (km 3.0 + sensors HAL declared)
    cp(os.path.join(FILES, 'vendor_manifest.xml'), os.path.join(VEN, 'etc/vintf/manifest.xml'))

    # 11. Remove stale preopt odex of TelephonyProvider (apk itself is patched from source patch)
    tp = os.path.join(SYS, 'priv-app/TelephonyProvider/TelephonyProvider.apk')
    print('TelephonyProvider.apk md5:', hashlib.md5(open(tp, 'rb').read()).hexdigest())
    oat = os.path.join(SYS, 'priv-app/TelephonyProvider/oat')
    if os.path.isdir(oat):
        shutil.rmtree(oat)

    # 12. vold: do not reboot whole phone when vold restarts
    vr = os.path.join(SYS, 'etc/init/vold.rc')
    s = re.sub(r'^(\s*)reboot_on_failure\b.*$', r'\1# BLN: reboot_on_failure removed to prevent auto-reboot loops.',
               read(vr), flags=re.M)
    write(vr, s)

    # 13. ro.zygote is missing in this build's build.prop (init imports init.${ro.zygote}.rc)
    sb = os.path.join(SYS, 'build.prop')
    s = read(sb)
    if not re.search(r'^ro\.zygote=', s, re.M):
        s = s.rstrip('\n') + '\nro.zygote=zygote64_32\n'
    else:
        s = re.sub(r'^ro\.zygote=.*$', 'ro.zygote=zygote64_32', s, flags=re.M)
    write(sb, s)

    # 14. Radio CP-crash workaround automation
    cp(os.path.join(FILES, 'bln_radio.rc'), os.path.join(SYS, 'etc/init/bln_radio.rc'))
    cp(os.path.join(FILES, 'bln_radio_arm.sh'), os.path.join(SYS, 'bin/bln_radio_arm.sh'), 0o755)
    cp(os.path.join(FILES, 'bln_radio_release.sh'), os.path.join(SYS, 'bin/bln_radio_release.sh'), 0o755)

    # 15. FCM matrices compatible with kernel 4.4.23+ (removes "device internal problem" dialog)
    for v in range(3, 8):
        cp(os.path.join(FILES, 'compatibility_matrix.%d.xml' % v),
           os.path.join(SYS, 'etc/vintf/compatibility_matrix.%d.xml' % v))

    # 16. Clean 3G PAP credentials on default ctnet APNs (LTE data fails with them)
    apn = os.path.join(SYS, 'product/etc/apns-conf.xml')
    if os.path.exists(apn):
        def clean(m):
            line = m.group(0)
            line = re.sub(r'\s+user="[^"]*"', '', line)
            line = re.sub(r'\s+password="[^"]*"', '', line)
            return line.replace('authtype="3"', 'authtype="0"')
        s, n = re.subn(r'<apn [^>]*apn="ctnet"[^>]*/>', clean, read(apn))
        write(apn, s)
        print('ctnet APNs cleaned:', n)

    print('ALL STAGING PATCHES APPLIED. Now run: make snod vnod -j$(nproc)')


if __name__ == '__main__':
    main()
