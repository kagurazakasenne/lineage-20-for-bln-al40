#!/bin/bash
set -e
cd ~/android/lineage-20
source build/envsetup.sh >/dev/null 2>&1
lunch lineage_bln-userdebug >/dev/null 2>&1
echo "=== TARGET_PRODUCT=$TARGET_PRODUCT ==="
m -j"$(nproc)" android.hardware.camera.provider@2.4-service_64 2>&1 | tail -40
echo "=== ARTIFACT ==="
ls -l out/target/product/bln/vendor/bin/hw/ | grep -i camera.provider || echo "NOT FOUND"
find out/target/product/bln/vendor/etc/init -name '*camera.provider*' -exec ls -l {} \; 2>/dev/null || true
