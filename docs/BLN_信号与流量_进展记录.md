# BLN-AL40 信号与流量 —— 本轮排查进展记录

> 记录时间：2026-12-10 21:40，**22:10 重大更新**
> 设备：Honor 6X（BLN-AL40 / hi6250 BERLIN），LineageOS 20 (Android 13)，userdebug
> 前置文档：`BLN_SIM信号修复记录.md`、`BLN_相机与锁屏修复记录.md`

> ⚠️ **本文第三节已被实测推翻并重写。** 21:40 版本的"RAB ID 为 0xFF 导致静默丢弃"
> 是错误推断，实测 RAB 有效（=5）。真正根因见第三节（22:10 更新）。

---

## 一、本轮最重要的一条改动（已生效，保留）

**把 `ro.config.dsds_mode` 从 `umts_gsm` 回退成 `cdma_gsm`，`ro.config.hisi_cdma_supported` 从 `false` 回退成 `true`。**

| 指标 | 回退前（umts_gsm） | 回退后（cdma_gsm） |
|---|---|---|
| PDP 类型 | IPv4 only（`protocolType=0`） | **IPv4V6 双栈**（`protocolType=2`） |
| `^DCONN` 回报 | 仅 `^DCONN:1,"IPV4"` | `^DCONN:1,"IPV4"` + **`^DCONN:1,"IPV6"`** |
| 全局 IPv6 地址 | ❌ 从来没有 | ✅ 有（如 `240e:441:410:1fb1:.../64`） |
| `rmnet0` rx 计数 | 恒为 0 | 5~15（仅开机握手阶段） |

改动位置 `/vendor/phone.prop`（全文 sed）：

```bash
mount -o rw,remount /vendor
sed -i 's/ro\.config\.dsds_mode=umts_gsm/ro.config.dsds_mode=cdma_gsm/g;
        s/ro\.config\.hisi_cdma_supported=false/ro.config.hisi_cdma_supported=true/g' /vendor/phone.prop
sync && reboot
```

- 备份：`/data/local/tmp/phone.prop.before_dsds`
- 保留的其它修复不动：`ro.pwroff_card_if_tray_out=false`、`ro.config.support_wcdma_modem1=true`、
  `ro.cdma.home.operator.numeric` 置空

---

## 二、APN 协议必须是 IPV4V6（实测，保留）

| APN protocol | 结果 |
|---|---|
| `IPV4V6` | ✅ PDP 建立成功，双栈 |
| `IPV4` | ❌ `SETUP_DATA_CALL error: GENERIC_FAILURE ... cause=ERROR_UNSPECIFIED` |
| `IPV6` | ❌ `AT^NDISDUP` 返回 OK 但无 `^DCONN` |

APN 行：`content://telephony/carriers/6583`（ctnet，carrier_id=2237）

```bash
adb shell content update --uri content://telephony/carriers/6583 --bind protocol:s:IPV4V6
```

> ⚠️ `AT+CGDCONT` 会写入 modem NV 并持久化。若实验时把 cid1 写成 IPV6，重启后仍会用 IPV6 拨号。
> 恢复：APN protocol 设回 IPV4V6 后重启，RIL 会重新下发 `AT+CGDCONT=1,"IPV4V6","ctnet"` 覆盖。

---

## 三、根因（22:10 重写）：基带侧 IPF 数据引擎在 PDP 建立后立即停摆

### 3.1 排查手段：自编内核模块直接读驱动内部状态

内核没开 kprobe/ftrace，改用和相机 `hwcam_patch.ko` 同样的路子：
out-of-tree 模块 + `kallsyms_lookup_name()` 调用驱动自带的 debug 打印函数。

| 脚本 | 作用 | 调用的符号 |
|---|---|---|
| `build_rnicdbg.sh` | dump RNIC PDP/UL 统计 | `RNIC_ShowRnicPdpStats` / `RNIC_ShowULProcStats` |
| `build_rnicdbg2.sh` | 加 dump DL 统计 + rmnet 配置校验 | `RNIC_ShowDLProcStats` / `RNIC_ShowRmnetConfigCheckInfo` |
| `build_adsdbg.sh` | dump ADS 层 8 组统计 | `ADS_ShowEntityStats` / `ADS_ShowULPktProcStats` / `ADS_ShowDLPktProcStats` / `ADS_ShowDLRdProcStats` / `ADS_ShowDLAdProcStats` / `ADS_ShowEventProcStats` / `ADS_ShowULBdProcStats` / `ADS_FILTER_ShowStatisticInfo` |
| `build_ipfdbg.sh` | 直接读 IPF 硬件寄存器 | `g_ipf_ctx` + `readl()` + `mdrv_ipf_get_uldesc_num` |

用法（产物 `.ko` 放 `/data/local/tmp/`，`adb root` 后）：

```bash
adb shell "dmesg -c >/dev/null; insmod /data/local/tmp/adsdbg.ko; sleep 1; dmesg | sed 's/\[[^]]*\]\[[^]]*\]//'"
```

### 3.2 先推翻旧结论：RAB ID 完全正常

`RNIC_ShowRnicPdpStats(0)` 实测输出：

```
RNIC 0 IPV4 PDP STATUS      1        RNIC 0 IPV4 PDP RABID      5     ← 有效，不是 0xFF
RNIC 0 IPV6 PDP STATUS      1        RNIC 0 IPV6 PDP RABID      5     ← 有效
RNIC 0 IPV4V6 PDP STATUS    0        RNIC 0 IPV4V6 PDP RABID  255
```

（`ucPdnId` 恒为 255 是**正常**的：`RnicCtx.c` 里只初始化从不赋值，驱动本身不使用它。）

RNIC 上行统计同样全绿：

```
RNIC 0 IPV4 (收到)      785      RNIC 0 IPV6 (收到)      174
RNIC 0 ADS (已发)       479      RNIC 0 ADS (失败)         0
RAB ID 错误              0        PDN ID 错误              0
MAC 头移除失败           0        IMM_ZC 失败              0
流控丢弃                 0        modem id 丢弃            0
```

**结论：RNIC 把包 100% 干净地交给了 ADS 层。旧文档"驱动静默丢弃"的判断是错的。**

### 3.3 真正的断点：ADS 上行队列满、基带不消费

`ADS_ShowULPktProcStats` / `ADS_ShowULBdProcStats`：

```
ULRmnetRxPktNum            785
ULRmnetEnQueSuccNum        644
ULRmnetEnQueFailNum        141     ← 队列满，丢包
ULBuffPktNum[MDOEM:0]      500     ← 队列容量 500，已满，从不下降
ULBdqCfgIpfHaveNoBd      92188     ← 每次尝试拿 BD 都拿到 0 个
ULBdqCfgBdSuccNum          144
```

对应源码 `ADS/Src/AdsUpLink.c:910`：

```c
ulIpfUlBdNum = mdrv_ipf_get_uldesc_num();
if (0 == ulIpfUlBdNum) {
    ADS_DBG_UL_BDQ_CFG_IPF_HAVE_NO_BD_NUM(1);   /* 92188 次 */
    ADS_UL_SET_SENDING_FLAG(VOS_FALSE);
    ADS_StartTimer(TI_ADS_UL_SEND, ...);        /* 10ms 后再试，永远拿不到 */
    break;
}
```

`mdrv_ipf_get_uldesc_num()` 读的是 **IPF 硬件寄存器里的 ADQ 读写指针差**，
即"基带 IPF 当前愿意接收多少个上行描述符"。它**恒为 0**。

### 3.4 下行同样为零，且 IPF 中断只来过 5~6 次

`ADS_ShowDLPktProcStats` / `ADS_ShowDLRdProcStats` / `ADS_ShowDLAdProcStats`：

```
DLRmnetTxPktNum             5      ← 开机至今只往 rmnet0 送过 5 个包
DLRdqRxRdNum                8
DLRdqRxNormPktNum           6
DLAdqCfgAdNum             262      ← AP 准备了 262 个下行缓冲描述符
DLAdqCfgIpfSuccNum          8      ← 只成功交给 IPF 8 批，之后基带不再收
DLAdqGetFreeAdSuccNum       7      ← 缓冲全被基带扣着不还
DLAdqRcvAd0EmptyIntNum      0      ← 基带从不发"缓冲用完"中断
```

`/proc/interrupts`：

```
103:   5   0 0 0 0 0 0 0   GIC 254 Level   ipf     ← 开机至今 5 次，之后再也不来
```

**基带收走 262 个下行缓冲后再也不归还、也不产生任何数据中断；上行描述符则一个都不给。
两个方向同时停摆 —— 基带的 IPF 数据引擎在 PDP 建立后立刻死了。**

### 3.5 排除"AP 侧没初始化好"：IPF 硬件状态是健康的

`ipfdbg` 读寄存器（基址 `0xFF031000`，来自 DTS `ipf1@E0472000`）：

```
VERSION      = 0x31333062  ("130b"，与驱动 IPF_VERSION_130b 匹配)
CH_EN        = 0x00000003  (CH0/CH1 都使能)
EN_STATE     = 0x00000003  (硬件确认都使能)
CH0_BDQ_BADDR= 0x3ec8ec00  CH0_BDQ_SIZE = 0x3f (64)
CH0_BDQ_WPTR = 0x10        CH0_BDQ_RPTR = 0x10   ← 指针相等，队列空
CH0_RDQ_WPTR = 0x10        CH0_RDQ_RPTR = 0x10
CH1_ADQ0_WPTR= 0x0         CH1_ADQ0_RPTR = 0x0
mdrv_ipf_get_ulbd_num()   = 0
mdrv_ipf_get_uldesc_num() = 0
```

开机 dmesg：

```
[13.088775] ipf ff031000.ipf1: reset_peri_crg fff35000, 94, 2
[13.088836]  ipf version is 0x31333062
[13.088836] ipf ff031000.ipf1: ipf init success
```

**版本识别正确、初始化成功、双通道使能、中断号注册正常、DTS 与内核源码
`arch/arm64/boot/dts/auto-generate/config/hi6250/modem/hisi_modem_ipf_balong.dtsi`
逐字段一致。AP 侧没有任何问题。**

### 3.6 基带 AT 侧状态也完全正常

`logcat -b all | grep ' AT '`：

```
m0_10<^SYSINFOEX:2,2,0,1,,6,"LTE",101,"LTE"      ← srv_status=2 全业务，LTE
m0_10<+CGREG: 2,1,"E33C","011EB431",7             ← PS 已注册，AcT=7(E-UTRAN)
m0_10<+CREG: 2,0                                   ← CS 未注册（无 VoLTE，符合预期）
m0_7 >AT^CHDATA=1,1
m0_7 >AT^NDISDUP=1,1,"ctnet","ctnet@mycdma.cn","vnet.mobi",1,,36
m0_7 <^DCONN:1,"IPV4"   /   ^DCONN:1,"IPV6"        ← 双栈都回报已连接
m0_7 <+CGACT: 1,1                                  ← cid1 确实 ACTIVE
m0_7 <+CGDCONT: 0,"IPV4V6","ctnet","",0,0,0,0,1,1
m0_7 <+CGDCONT: 1,"IPV4V6","ctnet","",0,0,0,0,0,0
m0_7 <^CERSSI:0,0,255,-93,-7,13,...                ← RSRP 实测 -93dBm，信号真实存在
```

RIL 拿到的 `DataCallResponse` 里 DNS 是电信真实地址
（`222.222.222.222` / `240e:4c:4008::1`）、IPv6 网关 `fe80::9791:898:2920:c853`，
说明**网络侧确实受理了这次 PDP 激活**。

### 3.7 已排除的方向（本轮新增，避免重复劳动）

| 假设 | 验证方式 | 结论 |
|---|---|---|
| RAB ID 为 0xFF 被静默丢弃（旧结论） | `RNIC_ShowRnicPdpStats` 实测 | ❌ **RAB=5，有效** |
| RNIC 层丢包 | UL 统计 479 发/0 失败 | ❌ 全绿 |
| IPF 未初始化/版本识别错误 | 读 IPF 寄存器 + dmesg | ❌ 130b 正确，init success |
| DTS 的 ipf 节点被改坏 | 与内核 dtsi 源码逐字段对比 | ❌ 完全一致 |
| 基带固件被刷错 | `modem_fw` 前 32MB md5 与备份比对 | ❌ 完全一致（`ddd915d1…`） |
| `modem_om` 分区被改坏 | 全量 md5 + 字节 diff | ❌ 1.15MB 差异全是运行期时间戳（`/modem_log` 区），正常 |
| APN 认证参数错误 | 对照 `apns-conf.xml` 460/11 条目 | ❌ 与 AOSP 默认一致（authtype=3 + `ctnet@mycdma.cn`/`vnet.mobi`） |
| DSDS 仲裁把数据面绑到 modem1 | `m0_ps_allow=1` / `m1_ps_allow=0`，PDP 在 modem0 | ⚠️ 未完全排除，见方案 D |
| 快速休眠导致数据面睡死 | `hw_dormancy_t1=600000`(600s)、`hw_fastdorm_time=1000` | ❌ 数据面 1 秒内就死，不是休眠 |
| `svc data disable/enable` 能救回 | 实测：地址不变、IPF 中断仍是 5 | ❌ 框架开关不会重拨 PDP |
| 路由/网关异常 | 网关 = 本机 IP（`10.x/32` 点对点 PDP 的正常形态） | ❌ 本机 ping 网关 0.4ms 通，路由无问题 |

### 3.8 结论

> **断点在基带固件的 IPF（IP Front-End）数据引擎，不在 Android / RIL / 内核驱动。**
>
> AP 侧把上行包干净地排队、把下行缓冲干净地交给 IPF，基带却在 PDP 激活后
> 立刻停止消费上行描述符、停止归还下行缓冲、停止产生数据中断。
> 这是一个**基带侧数据面未真正跑起来**的问题，等价于"PDP 建起来了但承载面是空的"。

---

## 四、另一个独立问题：IPv6 只有地址，没有路由

`rmnet0` 上有全局 IPv6（`240e:.../64`），但：

```
ip -6 route show default   → 空
LinkProperties             → 只有 IPv4 的 DNS 和 Routes
```

`DataCallResponse` 里有时给全（含 `240e:4c:4008::1` DNS 和 `fe80::9791:...` 网关），
有时只给地址，`netd` 因此加不上 IPv6 默认路由。属于第三节同一根因的次要表现。

---

## 五、建议的下一步（按性价比排序，22:10 重排）

### 方案 A：找同平台（hi6250）已跑通数据面的 LineageOS 设备树对比 ★最高优先

同 SoC 的机型（P8 Lite 2017 / P9 Lite / Honor 8 Lite 等）已有成熟 LineageOS 20 移植。
重点比对这些文件里与数据面相关的差异：

- `init.hi6250.rc` / `init.balong_modem.rc`（modem 数据通道相关 service 与属性）
- `vendor/phone.prop` 的 `commril_mode` / `modem.cap` / `nv_match_by_card`
- 内核 `.config` 里 `CONFIG_HISI_MODEM_*` / `CONFIG_IPF` / `CONFIG_IMM` 相关项
- 是否有额外的 IPF/ADS 补丁

这是最可能一次定位到"少做了什么"的路径。

### 方案 B：对比内核 .config 与官方 defconfig

`out/target/product/bln/obj/KERNEL_OBJ/.config` vs
`kernel/huawei/hi6250-8/arch/arm64/configs/*defconfig`，
确认没有把 IPF/IMM/ADS 的缓冲数量、内存池大小之类的宏改小。

### 方案 C：核对 IPF 缓冲区的物理地址是否在基带可寻址范围内

`CH0_BDQ_BADDR=0x3ec8ec00`、`CH1_ADQ0_BASE=0x3ec8c400` 都在 1GB 以内，
表面上没问题，但需确认基带 DMA 窗口。若这些缓冲是启动时 `memblock` 分配、
恰好落在基带不可达区域，基带 DMA 会静默失败 —— 与现象完全吻合。

### 方案 D：排除 DSDS 仲裁（低成本物理实验）

拔掉联通卡（modem1，本来 `m1_ps_allow=0` 且无服务），只留电信卡单卡启动，
看 `ipf` 中断数和 `rmnet0 rx` 是否变化。若单卡就通 → 是双卡仲裁 bug。

### 方案 E（不推荐）：继续在内核里打补丁

第三节已证明 RNIC/ADS 层没有 bug，改内核 RAB 宏之类的补丁**不会有效**，别浪费时间。

---

## 六、当前设备状态（2026-12-10 22:10，重启后复测）

| 项 | 状态 |
|---|---|
| 系统启动 | ✅ `sys.boot_completed=1`，无弹窗，无崩溃循环 |
| 相机 | ✅ 2 个设备（后置 13MP / 前置） |
| 锁屏 PIN / 指纹 | ✅ PIN `<已脱敏>` 可验证 |
| SIM | ✅ 两张卡 `LOADED`，电信驻留 LTE 46011，RSRP -93dBm |
| 数据 PDP | ✅ 双栈建立，IPv4 `10.64.175.125/32` + 全局 IPv6 |
| **流量** | ❌ 基带 IPF 不消费上行、不产生下行，`rx=3`（仅开机握手） |
| `ipf` 中断 | ❌ 开机至今 **5** 次 |
| 信号格 | ❌ RIL 只上报 `rssnr`，`rssi/rsrp` 报 `INT_MAX` → 框架算出 0 格 |
| 通话 | ❌ 无 IMS/VoLTE（架构级缺口，未变） |

---

## 七、验证命令速查

```bash
# 一键 dump 全部数据面状态（需先 adb root）
adb shell "dmesg -c >/dev/null; insmod /data/local/tmp/adsdbg.ko; sleep 1; \
           dmesg | sed 's/\[[^]]*\]\[[^]]*\]//' | grep -E 'UL|DL|ADS'"

# IPF 硬件寄存器
adb shell "dmesg -c >/dev/null; insmod /data/local/tmp/ipfdbg.ko; sleep 1; dmesg"

# 基带是否还在给数据面干活（最关键的单条判据）
adb shell "grep ' ipf$' /proc/interrupts"      # 只涨到 5~6 就不再涨 = 基带停摆

# 上下行计数
adb shell "R=/sys/class/net/rmnet0/statistics; \
  echo tx=\$(cat \$R/tx_packets) rx=\$(cat \$R/rx_packets)"

# 基带 AT 侧是否健康
adb shell "logcat -b all -d | grep -E 'm0_10<\+CGREG|m0_7<\+CGACT|DCONN' | tail -6"

# 双栈是否建立
adb shell "ip addr show rmnet0 | grep inet"

# 属性是否生效
adb shell "getprop ro.config.dsds_mode; getprop ro.config.hisi_cdma_supported"
```

---

*文档结束。*

---

## 八、本轮改动记录（2026-12-10 22:50 ~ 23:25）

### 8.1 已确认修改并保留：修好「SIM 卡设置点进去就退出」

**现象**：设置 → 网络和互联网 → SIM 卡，点进去 Settings 直接闪退回桌面。

**崩溃栈**（`logcat -b crash`）：

```
FATAL EXCEPTION: main
Process: com.android.settings
java.lang.RuntimeException: Unable to resume activity {com.android.settings/com.android.settings.SubSettings}:
    java.lang.IllegalArgumentException: Not supported enabled network types.
  at EnabledNetworkModePreferenceController$PreferenceEntriesBuilder.setPreferenceEntries(...:362)
  at ...MobileNetworkSettings.onResume(...:260)
```

**根因**：
电信卡被 RIL 判定为 **CDMA 制式**（`RILJ: setPhoneType=2 [PHONE1]`），
而 `EnabledNetworkModePreferenceController.getEnabledNetworkType()` 对 CDMA 机型的第一个判断是：

```java
if (phoneType == PHONE_TYPE_CDMA) {
    if (mTelephonyManager.isLteCdmaEvdoGsmWcdmaEnabled()) {   /* ← 返回 false，整个 if 不成立 */
        ... 赋值 enabledNetworkType ...
    }
    /* 没有 else，enabledNetworkType 保持 ENABLED_NETWORKS_UNKNOWN */
}
...
default: throw new IllegalArgumentException("Not supported enabled network types.");
```

`isLteCdmaEvdoGsmWcdmaEnabled()` → `getLteOnCdmaMode() == LTE_ON_CDMA_TRUE`，
而 `GsmCdmaPhone.getLteOnCdmaMode()` 读的是系统属性：

```java
int currentConfig = TelephonyProperties.lte_on_cdma_device()   /* 读 telephony.lte_on_cdma_device */
        .orElse(PhoneConstants.LTE_ON_CDMA_FALSE);
```

**本 ROM 从来没有设置过 `telephony.lte_on_cdma_device`**（整个 lineage-20 源码树里
`build/` `device/` `vendor/` `system/core/rootdir/` 都搜不到），
所以恒为 0 = `LTE_ON_CDMA_FALSE` → CDMA 机型拿不到网络模式菜单 → 抛异常。

日志佐证（修复前）：`EnabledNetworkMode: enabledNetworkType: ENABLED_NETWORKS_UNKNOWN`
修复后：`EnabledNetworkMode: enabledNetworkType: ENABLED_NETWORKS_EXCEPT_GSM_CHOICES`

**修改内容**（已生效，重启后仍有效）：

```bash
mount -o rw,remount /vendor
printf 'telephony.lte_on_cdma_device=1\n' >> /vendor/build.prop
chmod 644 /vendor/build.prop
sync
```

- 备份：`/data/local/tmp/build.prop.bak_ltecdma`
- 验证：`getprop telephony.lte_on_cdma_device` → `1`
- 效果：`Settings$MobileNetworkActivity` 正常显示，不再闪退

> 注意：`>>` 追加后文件权限会变成 `600`，必须 `chmod 644`，否则 init 读取失败。

---

### 8.2 正在修改 / ⚠️ 当前设备处于**降级状态**（重要）

**目标**：让电信卡恢复 CS 注册（打电话）。当前 `CS = NOT_REG_OR_SEARCHING`，
只有 `PS = HOME / LTE`，即**只做了 PS 附着、没有 CS**，所以无法通话。

**判断**：电信 LTE 打电话要么 VoLTE（本移植无 IMS 实现），要么 CSFB 回落到 CDMA 1x。
回落到 1x 的前提是网络模式里**允许 CDMA**，而当前模式是 `9`（LTE|GSM|WCDMA），**不含 CDMA**。

**已做的实验（⚠️ 出问题了，需要回滚）**：

```bash
# 1) 读当前允许的网络制式
adb shell cmd phone get-allowed-network-types-for-users -s 1
#    GPRS|EDGE|UMTS|HSDPA|HSUPA|HSPA|LTE|HSPA+|GSM|LTE_CA

# 2) 尝试加入 CDMA（参数是二进制字符串，不是整数）
adb shell cmd phone set-allowed-network-types-for-users -s 1 01001111101111111111
```

**结果**：framework 侧确实变成了
`GPRS|EDGE|UMTS|CDMA|EvDo0|EvDoA|1xRTT|HSDPA|HSUPA|HSPA|EvDoB|LTE|eHRPD|HSPA+|GSM|LTE_CA`
（LTE 和 CDMA 都在），**但 RIL 把它翻译成了错误的 RAT 串**：

```
RIL_GU: [makeRatCmdForDsdsEx] get cmd string:AT^SYSCFGEX="03",40000000,1,2,40000000,0,0
```

正常应该是 `AT^SYSCFGEX="0704030201",40000000,1,2,40000000,0,0`（5 个 RAT：07/04/03/02/01）。

`"03"` 只有一个 RAT 且不含 LTE → **基带丢失 LTE，两张卡都变成 `NOT_REG_SEARCHING`，
`gsm.operator.alpha` 为空，`rmnet0` 没有 IPv4 地址，数据 PDP 也没了。**

**结论**：`libbalong-ril.so` 的 `makeRatCmdForDsdsEx` 无法把 CDMA 制式位正确映射成
`^SYSCFGEX` 的 acqorder 串。**通过 allowed-network-types 这条路开 CDMA 是行不通的，
而且会把 LTE 搞掉。不要再重复这个实验。**

**恢复尝试的实际进展（截至 23:40，⚠️ 未恢复成功）**：

| 步骤 | 命令 | 结果 |
|---|---|---|
| ① 设回原始集合 | `cmd phone set-allowed-network-types-for-users -s 1 10011100111000001110` | ⚠️ 前两次**超时/挂死**（该命令要等基带回 `^SYSCFGEX` 的 OK，实测会阻塞 1~2 分钟）；第三次返回 `completed`，但读回的值与原始集合**不一致** |
| ② 退一步只留 LTE | `cmd phone set-allowed-network-types-for-users -s 1 01000001000000000000` | 读回 `LTE\|LTE_CA`，但日志里**仍然出现 `AT^SYSCFGEX="03"`** → 基带没被改回来 |
| ③ 重启 | `reboot` | ❌ 无效。重启后基带保持 `"07040201"`/`"03"`（RAT 串持久化在 modem NV 里） |
| ④ `restart-modem` | `cmd phone restart-modem` | ❌ 返回 `false`，rc=255，本机不可用 |

**为什么这条路走不通（机理）**：
`allowed-network-types` 是 **framework 层**的白名单，最终要靠 `libbalong-ril.so` 的
`makeRatCmdForDsdsEx()` 把位图翻成 `^SYSCFGEX` 的 acqorder 串。这个 RIL 里 CDMA 位
（`RADIO_TECH_IS95A/1xRTT/EVDO`）**没有对应的 acqorder 编码分支**，一旦位图里出现 CDMA，
它就退化输出单 RAT 的 `"03"`，把 LTE 一起丢掉。**所以这不是"设错了值"，而是 RIL 的翻译表缺项。**

**恢复方法（按优先级，下次动手机时照此执行）**：

1. **首选：直接把 RAT 串写回基带**，绕开 framework 白名单：
   ```
   AT^SYSCFGEX="0704030201",40000000,1,2,40000000,0,0
   ```
   下发通道：modem0 的 `m0_7`（`/dev/appvcom` 的 rild 虚拟通道）。
   注意 modem0 上电后 `^SYSCFGEX` 只有**开机阶段**会被 RIL 重下，运行期手工下发即持久化到 NV。

2. **次选：把 framework 白名单设回原始集合**，让 RIL 重新走正常路径（会阻塞 1~2 分钟）：
   ```bash
   # 原始集合（不含 CDMA）：GPRS|EDGE|UMTS|HSDPA|HSUPA|HSPA|LTE|HSPA+|GSM|LTE_CA
   adb shell cmd phone set-allowed-network-types-for-users -s 1 10011100111000001110
   ```
   设完**必须读回确认**，并用 `logcat -b all | grep SYSCFGEX` 确认下发的串是 `"0704030201"`
   而不是 `"03"`。读回正确但日志仍是 `"03"` = 无效，转第 1 步。

3. **保底：刷回备份的 modem NV / 重刷 `modem_om` 分区**（`backup/` 下有全量 img）。
   重启**不能**代替这一步 —— 已实测无效。

> ⚠️ 无论用哪条，恢复后都要用第三节的判据复核：`grep ' ipf$' /proc/interrupts` 是否重新增长、
> `rmnet0` 是否有 IPv4、`+CGREG` 是否回到 `2,1,...,7`。仅仅"运营商名字出现了"不算恢复成功。

---

### 8.3 本轮新增的结论（补充到第三节）

| 结论 | 依据 |
|---|---|
| 本 ROM 缺 `telephony.lte_on_cdma_device`，CDMA 机型 Settings 必崩 | 源码 + 实测修复 |
| 电信卡被 RIL 判为 CDMA 制式（`setPhoneType=2`） | `logcat \| grep setPhoneType` |
| 当前只有 PS 附着、无 CS 附着 → 无法通话 | `dumpsys telephony.registry`：`CS=NOT_REG_OR_SEARCHING`、`PS=HOME/LTE` |
| 网络模式 `9` 不含 CDMA，CSFB 到 1x 无路径 | `settings get global preferred_network_mode` = `11,9` |
| RIL 不能把 CDMA 制式位翻译成 `^SYSCFGEX` | 实测写出 `"03"`，导致丢网 |
| `cmd phone restart-modem` 在本机不可用 | 返回 `false` |

---

### 8.4 当前设备状态（2026-12-10 23:45，⚠️ 降级，恢复未验证）

> **停止操作声明**：从这里开始不再对手机做任何修改，只写文档。
> 下面记录的是**最后一次操作之后**的状态，未做二次复核 —— 最后一条命令是设成 LTE-only，
> 读回 `LTE|LTE_CA`，但日志里 `AT^SYSCFGEX="03"` 仍在，因此**不能认为已恢复**。

| 项 | 状态 | 说明 |
|---|---|---|
| 系统启动 | ✅ 正常 | `sys.boot_completed=1`，无崩溃循环 |
| SIM 卡设置页 | ✅ **已修好，不再闪退** | `telephony.lte_on_cdma_device=1`，重启后仍有效 |
| 两张 SIM | ⚠️ `LOADED` 但**无运营商** | `gsm.operator.alpha` 为空 |
| PS 注册 | ❌ `NOT_REG_SEARCHING` | 原本是 `HOME/LTE`，被 `"03"` 打掉了 |
| CS 注册 | ❌ `NOT_REG_SEARCHING` | 原本也未注册，但当时 LTE 在线 |
| 数据 PDP | ❌ 无 | `rmnet0` 无 IPv4 地址 |
| 基带 RAT | ⚠️ `AT^SYSCFGEX="03"` | 应为 `"0704030201"`（07/04/03/02/01 五模） |
| `ipf` 中断 | ❌ 不再增长 | 与第三节同一根因，但现在连 PDP 都没了 |
| 通话 | ❌ 不可用 | 无 IMS/VoLTE + CS 未注册 |

**降级的直接原因**：8.2 的 `allowed-network-types` 实验。**这是本轮唯一的自伤，与 8.1 的修复无关，
8.1 的修复是干净的、可保留的。**

---

## 九、本轮收尾总结（交接用）

### 9.1 已改并应保留的改动（全部落在 `/vendor` 分区，可回滚）

| # | 文件 | 改动 | 作用 | 备份 |
|---|---|---|---|---|
| 1 | `/vendor/phone.prop` | `ro.config.dsds_mode=cdma_gsm`<br>`ro.config.hisi_cdma_supported=true` | PDP 从 IPv4-only 变双栈 | `/data/local/tmp/phone.prop.before_dsds` |
| 2 | `/vendor/build.prop` | `telephony.lte_on_cdma_device=1` | **修好 SIM 卡设置闪退** | `/data/local/tmp/build.prop.bak_ltecdma` |
| 3 | carriers 6583 | `protocol=IPV4V6` | PDP 能建立（IPV4/IPV6 都失败） | 可用 `content update` 改回 |

其它早前保留项（不动）：`ro.pwroff_card_if_tray_out=false`、
`ro.config.support_wcdma_modem1=true`、`ro.cdma.home.operator.numeric` 置空。

### 9.2 三个用户诉求的当前结论

| 用户诉求 | 状态 | 结论 |
|---|---|---|
| **打电话** | ❌ 不可用 | **架构级缺口**。电信 LTE 通话需要 VoLTE（本移植无 IMS 栈）或 CSFB 回 CDMA 1x；而 RIL 无法把 CDMA 制式翻成 `^SYSCFGEX`（8.2 已证）。要真正修，得补 IMS 或换/改 RIL，不是改属性级别的工作。 |
| **SIM 卡设置点进去会退出** | ✅ **已修复** | 根因是 ROM 缺 `telephony.lte_on_cdma_device`，加 `=1` 即可，已验证重启后仍生效。 |
| **流量上网** | ❌ 不可用 | **根因已定位到基带侧**：PDP 建立成功、AP 侧 RNIC/ADS 全部正常、IPF 硬件初始化正确，但基带 IPF 引擎在 PDP 激活后立刻停摆（上行描述符恒 0、下行缓冲不归还、`ipf` 中断只来 5~6 次）。详见第三节。 |

### 9.3 下次接手时的第一件事

1. **先恢复网络**（8.2 的恢复方法第 1 步：直接下发 `AT^SYSCFGEX="0704030201",40000000,1,2,40000000,0,0`），
   把设备从降级状态拉回"LTE 在线、数据 PDP 能建立"的基线。
2. 基线确认后再按第五节方案 A（对比同平台 hi6250 设备树）推进流量问题。
3. **不要再碰** `cmd phone set-allowed-network-types-for-users` 里的 CDMA 位。

### 9.4 本轮新增的排查资产（可复用）

| 文件 | 用途 |
|---|---|
| `build_rnicdbg.sh` / `build_rnicdbg2.sh` | dump RNIC PDP/UL/DL 统计 |
| `build_adsdbg.sh` | dump ADS 层 8 组统计（**最关键的一个**，能直接看出 BD 队列满） |
| `build_ipfdbg.sh` | 直读 IPF 硬件寄存器 + `mdrv_ipf_get_uldesc_num()` |
| 本文档第三节 | 完整判据链，复现只需一条 `grep ' ipf$' /proc/interrupts` |

---

*文档结束。*


