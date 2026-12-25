# BLN-AL40 LineageOS 20 —— SIM / 蜂窝网络问题记录

> 记录时间：2026-12-10
> 设备：Honor 6X（BLN-AL40），LineageOS 20 (Android 13)，userdebug
> 状态：**已完成修复，详见 `BLN_SIM信号修复记录.md`**（本文档保留为原始排查过程记录）

---

## 一、用户现象

插入 SIM 卡后，状态栏显示无信号，无法通话/上网。

---

## 二、排查过程中的关键事实

### 1. SIM 卡本身是能识别的

```
gsm.sim.state = READY,READY          # 两张卡都读到且已解锁
gsm.operator.numeric = 46001          # 中国联通
gsm.operator.alpha = 中国电信          # 卡槽1 是电信
```

订阅信息也正常（`dumpsys isub`）：

| 卡槽 | 运营商 | 号码 | ICCID | subId |
|---|---|---|---|---|
| 0 | 中国联通 | +86132****7010 | 898601**********4361 | 2 |
| 1 | 中国电信 | +86177****5291 | 898611**********5597 | 1 |

默认数据卡 = 1（电信），`preferred_network_mode = 9,9`（LTE/GSM/WCDMA，正确）。

### 2. 基带（modem）是活的

- `AT+CGSN` 正常返回，两个 IMEI 都在：
  - PHONE0: `864647******280`
  - PHONE1: `864647******400`
- `AT+CGREG?` 曾返回 `+CGREG: 2,1,"E33C","011EB431",7`
  → **已注册 LTE 归属网**，带真实小区 ID，access tech 7 = LTE
- 移动数据一度建立成功：

```
UNSOL_DATA_CALL_LIST_CHANGED [{.active=2, .type=IPV4V6, .ifname=rmnet0,
  .addresses = 10.131.130.35 240e:440:40c:c59:...,
  .dnses = 222.222.222.222 222.222.202.202, .gateways = 10.131.130.35}]

Active default network: 103
MOBILE[LTE] CONNECTED extra: ctnet
Routes: [ 0.0.0.0/0 -> 10.131.130.35 rmnet0 ]
Transports: CELLULAR Capabilities: ... INTERNET ...
```

但实际 HTTP 请求超时（`curl` 45 秒无响应），说明**承载建立但数据不通**。

### 3. modem 自身报「无服务」

```
AT^SYSINFOEX:0,0,0,1,,0,"NO SERVICE",0,"NO SERVICE"
```

字段含义：`srv_status=0`（无服务）、`srv_domain=0`（无域）、`reg_status=0`（未注册且未搜索）。

### 4. 信号强度始终无效

```
E CellSignalStrengthLte: convertRssiAsuToDBm: invalid RSSI in ASU=63
```

`ASU=63` 在 LTE 中代表「信号不可测」。所有 `mSignalStrength` 字段都是 `2147483647`（INT_MAX = 未知）。

### 5. 状态在「注册成功」和「无服务」之间反复跳

```
+CGREG: 0    → 未注册
+CGREG: 2    → 搜索中
+CGREG: 1,"E33C","011EB431",7  → 注册成功
+CGREG: 0    → 又掉回未注册
```

---

## 三、已定位并修复的问题

### ✅ 问题 1：SIM 卡反复掉线（已修复）

**现象**：`gsm.sim.state` 在 `READY` 和 `ABSENT` 之间反复跳，约 90 秒内必掉一次。

**根因**：
- 内核 SIM 托盘检测节点始终报「无卡」：
  ```
  /sys/kernel/sim/sim0_hotplug_state = 0
  /sys/kernel/sim/sim1_hotplug_state = 0
  ```
- 系统属性 `ro.pwroff_card_if_tray_out=true`（意思是「检测到托盘拔出就给卡断电」）
- RIL 库 `libbalong-ril*.so` 读到「托盘不在位」→ 周期性给 SIM 断电 → SIM 掉线

**判断**：设备树的 SIM 托盘检测 GPIO 配置不对（可能来自不同机型变体），硬件上卡是插着的，但内核永远报无卡。

**修复**：强制写内核节点为 1

```sh
echo 1 > /sys/kernel/sim/sim0_hotplug_state
echo 1 > /sys/kernel/sim/sim1_hotplug_state
```

**效果**：写入后连续 80 秒以上保持 `READY,READY`，不再掉线。已验证有效。

**持久化方案**（已部署，防止重启丢失）：

- `/system/etc/simfix.sh` —— 开机后循环 60 次（每 2 秒）把两个节点写回 1
- `/system/etc/init/zzsimfix.rc` —— `on boot` 启动上述脚本

```sh
# zzsimfix.rc
service simfix /system/bin/sh /system/etc/simfix.sh
    user root
    group root
    class core
    disabled
    oneshot

on boot
    start simfix
```

> 注意：这是权宜之计。根本解法是在设备树里修正 SIM 热插拔 GPIO 配置，或把
> `ro.pwroff_card_if_tray_out` 设为 false。

### ✅ 问题 2：air mode（射频断电）被反复打开（已缓解）

**现象**：`persist.radio.airmode_sim0/1` 反复被置为 `true`。

**根因**：RIL 库里的逻辑是
- 收到 `RADIO_POWER off` → 发 `AT+CFUN=0`，并写 `persist.radio.airmode_simN=true`
- 收到 `RADIO_POWER on` → 发 `AT+CFUN=1`，并写 `false`

字符串证据（`strings /vendor/lib64/libbalong-ril.so`）：
```
persist.radio.airmode_sim
AT+CFUN=0
AT+CFUN=1
requestRadioPower,modem_power_on failed,reset
radio_power prop_enable = %s, g_is_first_power_on = %d
```

**修复**：手动置 false 并重启 RIL 后，`AT+CFUN=1` 能正常下发，modem 状态从
`cur_radio_state 0 → 2 → 4`（射频开启）。air mode 不再持续为 true（但仍会偶发跳变）。

---

## 四、仍未解决的问题

**modem 能开射频、能读 NV、能读到 SIM，但搜不到网 / 注册不上。**

### 已排除的可能

| 怀疑项 | 验证结果 |
|---|---|
| IMEI 丢失 | ❌ 已排除，两个 IMEI 都在（`AT+CGSN` 正常） |
| `nvme` NV 分区损坏 | ❌ 已从原厂备份恢复，md5 一致（`2b0ba78c...`），重启后未被改写 |
| `modemnvm_factory` / `modemnvm_backup` / `modemnvm_system` / `modemnvm_update` | ✅ 与原厂备份完全一致 |
| `persist` 分区 | ✅ 与原厂备份一致 |
| `oeminfo` | ✅ 仅 3 个 4K 块差异，且只是 `OEM_INFO` 头里的版本计数器 |
| modem 固件 `modem_fw` | ✅ 与原厂备份 md5 完全一致（`249f2d3d...`），未被改动 |
| `fw_lpm3` / `fw_hifi` | ✅ 与原厂一致 |
| RIL 库 `libbalong-ril*.so` | ✅ 与原厂 vendor 完全一致（`42f66661...` / `7591440e...` / `820baa21...`） |
| 网络模式配置 | ✅ `preferred_network_mode = 9,9`，`ro.telephony.default_network = 9,9`，正确 |
| 飞行模式 | ✅ Android 层 `airplane_mode_on = 0` |
| NV 文件系统 | ✅ `/mnvm2:0` 挂在 `modemnvm_img` 上，`drv_nv` 正常读写 `nv.bin`（1.9 MB），说明 NV 通路正常 |

### 仍存在的疑点

1. **RIL 在轮询 CDMA 信号命令**
   ```
   AT^CDMACSQ?
   ^CDMACSQ: 1,3,3,3,0,0
   AT^HDRCSQ?
   ^HDRCSQ: 1,3,3,3,10,32767,32767,32767
   ```
   这是 CDMA 专用的信号查询，对 GSM/LTE 设备不正常。没有看到 `AT+CSQ`。
   可能与 `persist.radio.modem.cap = 09B9F`（RIL 运行时自己检测写入
   `/data/property/persistent_properties`）有关，导致 modem 被配成混合模式。

2. **`modemnvm_img` 与原厂备份不同**
   - 当前 `beaca5bd...` / 原厂 `e736a9f2...`
   - 但它挂在 `/mnvm2:0` 且被 modem 持续读写（时间戳一直在更新），属于运行时工作区
   - 里面结构：`SC/Pers/{ImeiFile_I0.bin, ImeiFile_I1.bin, AKFile.bin, DKFile.bin, CKFile.bin, PIFile.bin}` + `modem_nv/nv.bin`
   - 尚未尝试恢复（因为 NV 通路看起来是正常的）

3. **`modem_om` 与原厂备份不同**
   - 当前 `3918394d...` / 原厂 `a61ae279...`
   - 实测 15 秒内 md5 就变（`3918394d` → `b505a00b`），确认是运行时改写区
   - 未挂载，由 modem 直接按块设备访问

4. **内核报 `no modem1 pid`**
   ```
   AT_GetDestPid: usClientId is 13, ulRcvPid is 222 no modem1 pid.
   ```
   双卡时 AT 分发找不到 modem1 的目标进程。

5. **`modem_log` 里的文件时间戳全是 2017 年**（出厂数据），说明 modem 当前没有在写诊断日志，
   拿不到基带侧的失败原因。

---

## 五、下一步可以尝试的方向

按优先级：

1. **只插一张卡测试**（单卡 vs 双卡）
   排除双卡 `dsds` 配置导致的 AT 分发问题（对应疑点 4）。

2. **强制 GSM 模式测试**
   ```sh
   settings put global preferred_network_mode 1   # GSM only
   setprop ctl.restart ril-daemon
   ```
   如果 2G 能注册，说明 LTE 侧有问题（band / VoLTE / 载波配置）；
   如果 2G 也不行，说明是 RF 收发或校准问题。

3. **恢复 `modemnvm_img` 原厂备份**
   在 TWRP 里 dd 覆盖，验证 RF 校准是否在里面。
   风险：该分区是 modem 运行时工作区，覆盖后 modem 可能重新生成。
   备份已在设备上：`/data/local/tmp/modemnvm_img_stock.img`（md5 `e736a9f2...`）。

4. **检查 `persist.radio.modem.cap` 的正确值**
   对比 EMUI 时代的值（可从 `persist` 分区备份或原厂资料确认），
   尝试改成非 CDMA 能力值，看 RIL 是否改用 `AT+CSQ`。

5. **对比 Lineage 内核与原厂内核的 modem / RF 相关 DTS 配置**
   重点看 SIM 热插拔 GPIO、RF 前端供电、天线开关。

6. **考虑是否与 `ro.pwroff_card_if_tray_out` 相关**
   该属性只在 `libbalong-ril*.so` 中被引用，来源未定位（不在任何 build.prop 里）。

---

## 六、涉及的文件与备份位置

| 用途 | 路径 |
|---|---|
| SIM 修复脚本 | `/system/etc/simfix.sh` |
| SIM 修复 rc | `/system/etc/init/zzsimfix.rc` |
| 原厂 `modemnvm_img`（待用） | `/data/local/tmp/modemnvm_img_stock.img` |
| 原厂 `nvme` | `/data/local/tmp/nvme_stock.img` |
| nvme 恢复前状态 | `/data/local/tmp/nvme_before.img` |
| Windows 侧完整原厂备份 | `C:\Android\backup\BLN-AL40_20261203_1925\` |
| 原厂 vendor 镜像（VM 内挂载） | `/tmp/vendor_stock.img` → `/mnt/vstock` |

---

## 七、重要结论

**SIM 卡不是没插好，也不是 IMEI 丢了。** 卡读得到、IMEI 在、基带能开射频、NV 能读写，
问题出在「modem 无法完成网络注册」这一层。

已修掉的是「SIM 被周期性断电」这个真实 bug（内核托盘检测误报），
剩下的是 modem 侧注册失败，需要按上面第五节的顺序继续排查。
