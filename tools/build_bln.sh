#!/bin/bash
# LineageOS 20 (Android 13) build for Honor 6X / BLN-AL40
export JAVA_HOME=/opt/jdk-11
export PATH=$JAVA_HOME/bin:$HOME/.local/bin:$PATH
export CCACHE_DIR=$HOME/.ccache
export CCACHE_EXEC=/usr/bin/ccache
export USE_CCACHE=1
export CCACHE_MAXSIZE=20G
export LC_ALL=C
export JACK_SERVER_VM_ARGUMENTS="-Dfile.encoding=UTF-8 -XX:+TieredCompilation"

ccache -M 20G >/dev/null 2>&1

cd "$HOME/android/lineage-20" || exit 1

source build/envsetup.sh
breakfast bln || exit 1

echo "=== BUILD START $(date) ==="
mka bacon -j6
echo "=== BUILD END $(date) rc=$? ==="
