#!/bin/bash
set -e
SRC=~/android/lineage-20/frameworks/base/core/java/android/util
DST=~/android/lineage-20/device/huawei/bln/cts_stub/json
mkdir -p "$DST/com/android/json/stream" "$DST/com/android/internal/util"

for f in JsonReader JsonWriter JsonScope JsonToken MalformedJsonException; do
  sed 's/^package android\.util;/package com.android.json.stream;/' "$SRC/$f.java" > "$DST/com/android/json/stream/$f.java"
done
cp ~/android/lineage-20/frameworks/base/core/java/com/android/internal/util/StringPool.java "$DST/com/android/internal/util/StringPool.java"

echo "已复制:"
find "$DST" -name "*.java" | sed "s|$HOME/android/lineage-20/||"
echo "--- 包名确认 ---"
head -20 "$DST/com/android/json/stream/JsonReader.java" | grep -E "^package|^import"

# 替换 cts_stub 里的 jsonlib 定义
python3 - <<'PY'
import re, os
p = os.path.expanduser('~/android/lineage-20/device/huawei/bln/cts_stub/Android.bp')
s = open(p).read()
s = re.sub(r'// jsonlib[^\n]*\njava_import_host \{\n    name: "jsonlib",\n    jars: \["json-prebuilt\.jar"\],\n\}\n',
           '// jsonlib：由 android.util 的 JSON 类改名而来（与 AOSP 的 com.android.json.stream 等价）\n'
           'java_library_host {\n    name: "jsonlib",\n    srcs: ["json/**/*.java"],\n}\n', s)
open(p, 'w').write(s)
print('--- jsonlib 定义 ---')
for line in s.splitlines():
    if 'jsonlib' in line:
        print(line)
PY
rm -f ~/android/lineage-20/device/huawei/bln/cts_stub/json-prebuilt.jar
