#!/bin/bash
cd ~/android/lineage-20
source build/envsetup.sh >/dev/null 2>&1
lunch lineage_bln-userdebug >/dev/null 2>&1
m TelephonyProvider 2>&1 | tail -12
echo "=== artifact ==="
ls -l out/target/product/bln/system/priv-app/TelephonyProvider/TelephonyProvider.apk 2>/dev/null
