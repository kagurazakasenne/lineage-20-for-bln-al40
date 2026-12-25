#!/system/bin/sh
# BLN: 开机后延迟放开射频
#
# 由 bln_radio_arm.sh 在开机早期把系统置入飞行模式，本脚本等过了基带危险窗口
# （开机后约 64 秒）再关闭飞行模式，让射频正常上电。
#
# 实测：t=80 秒放开是安全的；t=57 秒放开仍会崩。
#
# 注意：飞行模式切换之后，框架不一定会主动重建 PDP（实测 mDataConnectionState=-1
# 且日志里没有 SETUP_DATA_CALL），所以这里要再踢一次数据开关。

export PATH=/system/bin:/system/xbin
LOG=/data/local/tmp/bln_radio.log

echo "$(date '+%H:%M:%S') REL   start  uptime=$(cut -d. -f1 /proc/uptime)" >> $LOG

# 等危险窗口过去
while [ "$(cut -d. -f1 /proc/uptime)" -lt 80 ]; do
    sleep 3
done

echo "$(date '+%H:%M:%S') REL   releasing uptime=$(cut -d. -f1 /proc/uptime)" >> $LOG

# 1) 放开射频
settings put global airplane_mode_on 0
cmd connectivity airplane-mode disable
sleep 12

# 2) 踢一下数据开关，强制重建 PDP
svc data disable
sleep 6
svc data enable
sleep 30

HTTP=$(curl -s -m 10 -o /dev/null -w '%{http_code}' https://www.baidu.com/ 2>/dev/null)
IP=$(ip -4 addr show rmnet0 2>/dev/null | grep inet | head -1 | sed 's/.*inet \([0-9.]*\).*/\1/')
echo "$(date '+%H:%M:%S') REL   done   uptime=$(cut -d. -f1 /proc/uptime) ip=$IP http=$HTTP" >> $LOG
