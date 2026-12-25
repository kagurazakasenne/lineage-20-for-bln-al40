#!/system/bin/sh
# BLN: 向 appvcom11 发送 AT 指令，输出原始响应（不过滤，便于人工判读）
CH="${1:-appvcom11}"
CMD="$2"
DEV="/dev/$CH"

[ -c "$DEV" ] || { echo "no dev $DEV"; exit 1; }
exec 3<>"$DEV" 2>/dev/null || { echo "open fail"; exit 1; }

timeout 1 dd bs=8192 count=64 <&3 2>/dev/null >/dev/null
printf '%s\r\n' "$CMD" >&3 2>/dev/null
timeout 3 cat <&3 2>/dev/null | tr -d '\r' | grep -v '^$' | head -25
exec 3<&-
