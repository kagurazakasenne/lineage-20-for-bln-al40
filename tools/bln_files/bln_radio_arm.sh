#!/system/bin/sh
# BLN: 开机尽早进入飞行模式
#
# 背景：本机基带固件（CP）在开机后 0~64 秒窗口内如果已经入网，会触发
#       "modem ccore enter system error" 崩溃，PS 域整体挂死，
#       表现为"有 IP、有路由、但零流量"。
#       8 次实测崩溃时刻：63.07 / 63.80 / 63.84 / 64.25 / 65.66 / 66.21 / 62.99 / 63.89 秒
#       崩溃地址全部落在 0x1f7d69 ~ 0x211a17（约 105KB）这一段代码里，是同一个模块的 bug。
#
# 对策：开机时保持飞行模式（射频不上电），等过了危险窗口再由
#       bln_radio_release.sh 放开射频。
#
# 本脚本由 /system/etc/init/bln_radio.rc 在 zygote 起来时启动，
# 目的是赶在 com.android.phone 给射频上电之前把飞行模式立起来。

export PATH=/system/bin:/system/xbin
LOG=/data/local/tmp/bln_radio.log

# 等 SettingsProvider 可用（settings 命令能返回即代表就绪）
i=0
while [ $i -lt 300 ]; do
    if settings get global airplane_mode_on >/dev/null 2>&1; then
        break
    fi
    sleep 0.2
    i=$((i+1))
done

BEFORE=$(settings get global airplane_mode_on 2>/dev/null)
echo "$(date '+%H:%M:%S') ARM   uptime=$(cut -d. -f1 /proc/uptime) before=$BEFORE" >> $LOG

settings put global airplane_mode_on 1

echo "$(date '+%H:%M:%S') ARM   done   uptime=$(cut -d. -f1 /proc/uptime) after=$(settings get global airplane_mode_on 2>/dev/null)" >> $LOG
