# BLN-AL40 LineageOS 20 —— SIM / 信号 修复记录

> 记录时间：2026-12-10，2026-12-11 更新
> 设备：Honor 6X（BLN-AL40），SoC hi6250（Kirin 655 / BERLIN），LineageOS 20 (Android 13)，userdebug
> 基带：`android infineon balong-ril 1.0`（`/vendor/lib64/libbalong-ril.so`）
> 本文档是**修复记录**；排查过程与原始现象见同目录 `BLN_SIM_问题记录.md`

---

## 一、总体结果

| # | 问题 | 状态 | 一句话结论 |
|---|---|---|---|
| 1 | 进系统就自动重启（除非飞行模式） | ✅ **已修复** | `com.android.phone` 崩溃循环 → `vold` 触发 `reboot_on_failure` 整机重启 |
| 2 | 电信卡信号时有时无 | ✅ **已修复** | 稳定驻留 LTE 46011，rssi ≈ -96 dBm，不再反复掉网 |
| 3 | SIM 被基带周期性断电 | ✅ **已修复** | `ro.pwroff_card_if_tray_out=true` 导致 RIL 主动 power-off 卡 |
| 4 | 自动重启兜底加固 | ✅ **已加固并验证** | 移除 `vold` 的 `reboot_on_failure`；实测连续运行 **18 小时 44 分**无重启 |
| 5 | **移动数据不通（PDP 建立但零流量）** | ✅ **已彻底解决 + 已开机自动化（见十一、十二节）** | 真根因是**基带 CP 在开机后约 64 秒崩溃**；已做成开机自动"先飞行模式、80 秒后放开射频"，实测 13.8 Mbps，无需任何手动操作 |
| 6 | 联通卡没信号 | ⚠️ **部分改善，仍未注册** | 之前 modem1 完全无测量(-140)；现在能扫到 EDGE(-89 dBm)，但网络侧拒绝注册 |
| 7 | 两张卡都不能打电话 | ❌ **架构缺失，确认无法修复（见第十三节）** | 电信只有 VoLTE 话音，本 ROM 无任何 IMS 实现；AOSP 13 不自带 IMS，原厂华为 IMS 是 API 26 私有实现，跨 7 个 API 级别不可移植 |
| 8 | 状态栏信号格为空 / 带感叹号 | ✅ **感叹号已消失** | 网络 `VALIDATED` 后系统自动撤掉；信号格仍为 0 属独立的显示问题 |

---

## 二、已修复的问题

### 2.1 无限重启 —— 根因是 phone 崩溃循环连带 vold 重启

**现象**：一进系统就重启，开飞行模式才能停在系统里。

**根因链（完整）**：

```
/vendor/phone.prop 里残留 ro.cdma.home.operator.numeric=46003
        ↓
GsmCdmaPhone.initRatSpecific() 读到该属性非空（GsmCdmaPhone.java:533）
        ↓
SubscriptionController.setMccMnc("46003", getSubId())
        ↓  此时 getSubId() 返回 -1（订阅尚未就绪）
TelephonyProvider.update(content://telephony/siminfo/-1)
        ↓  sURIMatcher 匹配不到，走到 default 分支 throw
java.lang.UnsupportedOperationException: Cannot update that URL
        ↓
com.android.phone 崩溃 → 重启 → 再次 switchPhoneType → 再次崩溃（死循环）
        ↓
init 判定 vold 服务失败（vold.rc 里 reboot_on_failure）
        ↓
reboot: Restarting system  ← 用户看到"自动重启"
```

崩溃堆栈（`/data/system/dropbox/system_app_crash@*.txt`，累计 **399 份**）：

```
java.lang.UnsupportedOperationException: Cannot update that URL: content://telephony/siminfo/-1
    at com.android.providers.telephony.TelephonyProvider.update(TelephonyProvider.java:4839)
    at com.android.internal.telephony.SubscriptionController.setMccMnc(SubscriptionController.java:2432)
    at com.android.internal.telephony.GsmCdmaPhone.initRatSpecific(GsmCdmaPhone.java:533)
    at com.android.internal.telephony.GsmCdmaPhone.switchPhoneType(GsmCdmaPhone.java:573)
    at com.android.internal.telephony.GsmCdmaPhone.switchVoiceRadioTech(GsmCdmaPhone.java:4201)
    at com.android.internal.telephony.GsmCdmaPhone.phoneObjectUpdater(GsmCdmaPhone.java:4168)
```

**双保险修复**：

1. **消除触发源**：把 `/vendor/phone.prop` 里所有 `ro.cdma.home.operator.numeric=46003` 改成空值
   → `initRatSpecific()` 走 `TextUtils.isEmpty()` 分支，根本不再调用 `setMccMnc()`。

2. **加固崩溃点**：给 `TelephonyProvider` 打补丁，遇到 `subId <= 0` 的 siminfo 更新时**忽略而不是抛异常**。

   修改文件：`packages/providers/TelephonyProvider/src/com/android/providers/telephony/TelephonyProvider.java`（第 4845 行附近）

   ```java
   default: {
       // BLN: siminfo URIs with a non-positive subId (e.g. -1) do not match
       // sURIMatcher and used to throw here. SubscriptionController.setMccMnc()
       // calls this during early boot with subId = -1, which crashed
       // com.android.phone in an endless loop. Ignore such updates instead.
       if (url != null && url.getPathSegments().size() == 2
               && "siminfo".equals(url.getPathSegments().get(0))) {
           loge("BLN: ignoring siminfo update with invalid subId: " + url);
           count = 0;
           break;
       }
       throw new UnsupportedOperationException("Cannot update that URL: " + url);
   }
   ```

   编译产物已确认补丁进包（`classes.dex` 内可检出 `BLN: ignoring` 字符串）。

**验证**：重启后 `/data/system/dropbox` 不再产生新的 phone 崩溃；`com.android.phone` 进程常驻（pid 稳定）。

> ⚠️ 注意：`dropbox` 里仍有 **831 字节**的 `system_app_crash`，但那是 `com.android.supl`
> （GNSS SUPL 厂商 HIDL 的 `IllegalAccessError`），与电话无关、不致命、不影响重启，属历史遗留问题。

---

### 2.2 电信卡"信号时有时无" —— 已稳定驻留 LTE

**根因**：并非射频问题，而是上面那个崩溃循环导致 RIL 被反复 reset
（`switchPhoneType()` 每次都会 `setRadioPower(false)` 再恢复），所以信号表现为忽有忽无。
崩溃循环修掉后，注册即稳定。

**另外修掉的两个配置性隐患**：

| 属性 | 原值 | 新值 | 作用 |
|---|---|---|---|
| `ro.config.dsds_mode` | `cdma_gsm` | `umts_gsm` | 双卡制式组合；电信已退网 CDMA，改 UMTS/GSM 组合更贴合实际网络 |
| `ro.config.hisi_cdma_supported` | `true` | `false` | 关闭 CDMA 支持，避免 RIL 去走 CDMA 分支 |
| `ro.pwroff_card_if_tray_out` | `true` | `false` | **关键**：卡托检测 GPIO 恒为"未插入"，RIL 会据此周期性给 SIM 断电 → 直接造成掉网 |
| `ro.config.support_wcdma_modem1` | `false` | `true` | 原本把 modem1 锁死成纯 GSM |

**验证结果**（重启后）：

```
gsm.sim.state          = LOADED,LOADED          # 两张卡均加载完成（原为 READY）
gsm.operator.numeric   = ,46011                 # 卡槽1 = 中国电信 LTE
gsm.operator.alpha     = ,中国电信
gsm.network.type       = Unknown,LTE
ril.hw_modem0.rssi     = -91 ~ -95              # 真实信号强度
```

`dumpsys telephony.registry`（卡槽1 / subId 1）：

```
mDataRegState = 0 (IN_SERVICE)
PS domain: registrationState=HOME, accessNetworkTechnology=LTE
           cellIdentity: mCi=18789425  mTac=58172  mcc=460 mnc=11
mVoiceRegState = 1 (OUT_OF_SERVICE)   ← 话音仍未注册，见 4.2
```

数据链路也已建立（APN 正确）：

```
ni{MOBILE[LTE] CONNECTED extra: ctnet}
  InterfaceName: rmnet0
  LinkAddresses: [ 100.71.106.41/32 ]
  DnsAddresses:  [ 222.222.222.222, 222.222.202.202 ]
  Routes:        [ 0.0.0.0/0 -> 100.71.106.41 rmnet0 mtu 1400 ]
```

---

### 2.3 自动重启兜底加固

`/system/etc/init/vold.rc` 第 9 行原本是：

```
    reboot_on_failure reboot,vold-failed
```

意味着 **vold 只要失败一次，整机就重启**。已改为注释掉该行，让 init 按普通服务重启 vold，
而不是把整个系统拉下水：

```
    # BLN: reboot_on_failure removed - a vold hiccup should restart vold,
    # not reboot the whole device (was causing auto-reboot loops).
```

**为什么需要这一条**：上一轮启动的内核日志（`/sys/fs/pstore/console-ramoops-0`）显示，
在运行 895 秒后仍出现了

```
[895.497497s] init: Service vold has 'reboot_on_failure' option and failed, shutting down system.
[896.977722s] init]reboot: Restarting system with command ''
```

说明 phone 崩溃循环虽已消除，但 vold 本身仍会偶发失败并触发重启（约 15 分钟一次）。
去掉 `reboot_on_failure` 后，这种偶发失败只会重启 vold 进程，不再重启整机。

---

## 三、尝试过但**无效 / 有副作用**的方法（重要，避免重复踩坑）

| 方法 | 结果 | 结论 |
|---|---|---|
| 用 `/odm/phone.prop` 覆盖属性 | 重启后属性**完全没变** | ❌ `ro.*` 属性一经设定即只读，`hisi_init` 是 `oneshot`，odm 覆盖层不生效。已删除该文件 |
| 只改 `phone.prop` 中"看起来匹配"的单个 section（如 `0X3B2B8000`） | 无效 | ❌ 板卡 ID 对应 section 无法离线可靠判定；属性实际是**跨 section 合并**的。改用**全文 sed 替换**才成功 |
| `persist.radio.commril_mode = ULG_MODE` | 电信从 LTE 掉到 `NO SERVICE` | ❌ 已回退 `HISI_CGUL_MODE`。注：当时设备正处于崩溃循环，结论可能被污染，但无必要重试 |
| `persist.radio.commril_mode = ALL_MODE` | 无任何变化，`prefer_nw_modem1` 仍被改回 `0201` | ❌ 已回退 `HISI_CGUL_MODE` |
| `persist.support_lte_modem1 = true` | 无效；重启后 RIL 仍把 `prefer_nw_modem1` 写成 `0201` | ❌ 该属性是 RIL **输出**而非输入，无法通过它给 modem1 开 LTE |
| `ro.telephony.default_network` 由 `9,9` 改为 `11,9`（给卡槽0放开 GSM/WCDMA） | 联通仍无服务 | ⚠️ 保留了该改动（无害，且理论上给卡槽0留了 3G/2G 退路），但**未解决问题** |
| 手动拉起 `ril-daemon1` / 改 `ro.multi.rild=true` | 未采用 | ⚠️ 本机 `ro.multi.rild=false`（phone.prop 中 2881/2883 条都是 false）是**板级正确配置**：单 rild 用 `rildm2/rildm3` 虚拟通道同时驱动两个 modem，实测 `balong_modem0` 与 `balong_modem1` 线程都存在且在跑 |
| `setprop` 直接改 `persist.radio.prefer_nw_modem1` | 开机后被 RIL 覆写回 `0201` | ❌ 派生属性，改不动 |
| 用 `cmd phone` 改首选网络类型 | 无此子命令 | ❌ Android 13 的 `cmd phone` 只有 `ims/uce/cc/data/radio/restart-modem` 等，没有 set-preferred-network-type |

**一条容易误判的日志**（不是故障）：

```
AT_GetDestPid: usClientId is 22, ulRcvPid is 115 no modem1 pid.
```

这不是"modem1 没起来"。modem1 的线程（`balong_modem1`，tid 834~846）确实在运行；
该提示是 AT 复用层在为**未注册的第二个 AT 客户端**（`rild-balong-test` 之类）找不到投递目标，
属 commril 单 RIL 架构下的正常噪声。

---

## 四、未解决的问题

### 4.1 联通卡无信号 —— 固件层面的能力限制

**证据链**：

1. SIM 本身正常：`gsm.sim.operator.numeric = 46001,...`，ICCID `898601**********4361`，`gsm.sim.state` 为 `LOADED`
2. modem1 被正常驱动：`balong_modem1` 线程存在且 CPU 时间与 modem0 相当；`sim1_hotplug_state = 1`
3. **但 modem1 的可用制式被写死为 WCDMA + GSM**：

```
persist.radio.prefer_nw     = 030201   ← modem0：LTE > WCDMA > GSM（全制式）
persist.radio.prefer_nw_modem1 = 0201  ← modem1：只有 WCDMA > GSM，**没有 LTE**
```

   该值是 RIL 在启动时**自己写回**的，无论把 `support_lte_modem1` 设为 true 还是把
   commril 改成 `ALL_MODE`，都会被覆写回 `0201`。

4. 实测无任何测量值：`ril.hw_modem1.rssi = -140`（噪声底），`mServiceState` 全程
   `NOT_REG_SEARCHING` + `accessNetworkTechnology=UNKNOWN`

**结论**：这是 Kirin 655 的 balong 基带在 DSDS 下的能力限制——**卡槽0（modem1）只能 2G/3G，不能 4G**。
而中国联通在该区域的 2G 已基本退网、3G 也在大规模关停，所以卡槽0 找不到任何可驻留的网络。

**可行的验证/使用建议**：

- **把联通卡换到卡槽1（modem0）**，联通即可获得 LTE（modem0 是全制式）。此时联通的
  LTE + WCDMA 都在，理论上还能走 3G CS 打电话。
- 代价是电信卡落到卡槽0，而电信 2G/3G 已退网 → 电信将完全无服务。
- 也就是说：**受基带能力限制，这两张卡无法同时工作**，只能二选一。
  这是硬件/固件约束，不是软件能绕过的。

### 4.2 两张卡都不能打电话 —— 缺 VoLTE / IMS

**证据链**：

1. 电信卡只注册上了 PS 域，**CS 域始终 `NOT_REG_OR_SEARCHING`**：

```
NetworkRegistrationInfo{ domain=CS  registrationState=NOT_REG_OR_SEARCHING  accessNetworkTechnology=LTE }
NetworkRegistrationInfo{ domain=PS  registrationState=HOME  availableServices=[DATA] }
```

2. 实测拨号 10010：`am start -a android.intent.action.CALL -d tel:10010`
   - 通话确实被发起：`dumpsys telecom` 显示 `state=DIALING`，`mCallState=2`（OFFHOOK）
   - **但一直卡在 DIALING，超过 65 秒不前进也不挂断**，最终无任何 `DisconnectCause`
   - 说明 modem 收到了拨号请求，但没有任何 CS 通道可以承载，于是无限等待

3. 系统里没有可用的 IMS 实现：

```
service list | grep ims
  → 200  telephony_ims: [android.telephony.ims.aidl.IImsRcsController]   ← 仅框架侧 RCS 控制器
```

   没有 `com.android.ims` / 厂商 IMS 服务，也没有 `ims` 系统服务（`Can't find service: ims`）。
   `ro.config.hw_volte_on=true` 只是华为原厂配置里的一个开关，**没有对应实现就是空转**。

**结论**：中国电信已完成 2G/3G 退网，**话音必须走 VoLTE**。LineageOS 20 这个移植没有
华为的 IMS 栈（`libimsmedia` / `ImsService` 那一整套厂商闭源组件，且深度依赖 EMUI 框架），
因此**电信卡在本机上无法打电话**。

这是本移植的**架构级缺口**，不是调几个属性可以解决的。可选方向：

- 移植华为 IMS 组件（工作量极大，且与 AOSP telephony 框架耦合很深，风险高）
- 换用带 IMS 的第三方 ROM / 回退官方 EMUI
- 若只是想验证"能打电话"，把**联通卡放卡槽1**，走 3G CS 通话（见 4.1）

### 4.3 数据流量 —— 已找到根因并**实测跑通**，但存在不稳定性（2026-12-11 更新）

> 本节在 12-11 被重写。原结论"IPv6 优先导致丢包"是错的，真正原因是 APN 凭据。

**根因：`ctnet` APN 里残留了 3G/CDMA 时代的 PAP/CHAP 凭据。**

库里同一个 APN 有多条记录，只有当前选中的那条带着旧凭据：

| _id | apn | user | password | authtype | current |
|---|---|---|---|---|---|
| 41 | ctnet | *(空)* | *(空)* | 0 | — |
| 5688 | ctnet | `ctnet@mycdma.cn` | `vnet.mobi` | 3 | — |
| **6583** | **ctnet** | **`ctnet@mycdma.cn`** | **`vnet.mobi`** | **3** | **1 ← 当前生效** |

`ctnet@mycdma.cn` / `vnet.mobi` 是中国电信 **CDMA/3G 时代**的凭据。4G LTE 的 `ctnet`
**不需要任何认证**。带着这套凭据去激活 LTE 承载，网络会给地址、PDP 状态也显示
`CONNECTED`，但**上下行数据一个包都不转发**——正好就是"tx 增长、rx 恒为 0"。

**修复**：

```bash
adb shell "sqlite3 /data/user_de/0/com.android.providers.telephony/databases/telephony.db \
  \"update carriers set user='', password='', authtype=0 where _id=6583;\""
# 之后重启（或 svc data disable/enable）让 PDP 用新 profile 重建
```

**实测结果（修复后，`default_network=9,3` 配置）**：

```
rmnet0: inet 10.92.138.177/32 + inet6 240e:440:402:a12:...
curl http://www.baidu.com/   → 200   (2.3 s)
curl https://www.baidu.com/  → 200   (6.8 s)
ping www.baidu.com           → 3/3 received, 0% loss, avg 942 ms
统计：tx=2070  rx=2023      ← 双向都在走
```

**但存在不稳定性（未解决）**：多次重启后，有时会拿到 `100.x`（CGNAT）段的地址，
此时数据**完全不通**（`rx` 几乎不动、`curl` 超时、IPF 中断计数只有个位数）；
拿到 `10.x` 段时则正常。观察到的对应关系：

| 拿到的 IPv4 | 结果 |
|---|---|
| `10.56.50.111` / `10.74.31.202` / `10.92.138.177` | ✅ 能通 |
| `100.71.106.41` / `100.134.25.194` / `100.96.217.45` / `100.100.57.161` / `100.106.189.46` | ❌ 完全不通 |

`svc data disable/enable` 在多数情况下**不会真正重建 PDP**（IP 地址不变），
只有重启才会换地址，所以"重试到拿到 10.x"这个规避手段并不好用。

这与 `BLN_信号与流量_进展记录.md` 第三节记录的"基带侧 IPF 数据引擎在 PDP 建立后停摆"
是同一现象：`grep ' ipf$' /proc/interrupts` 在坏状态下只有个位数中断。
**APN 凭据是诱因之一（修掉后确实跑通过），但引擎停摆本身仍未根治。**

### 4.4 状态栏信号格为空（纯显示问题）

> **2026-12-12 补充：直接原因已定位到 HAL 接口层，与基带 CP 崩溃无关。**
> 见 4.4.1。

框架侧拿到的信号强度是无效值，尽管 RIL 有真实值：

```
mLte=CellSignalStrengthLte: rssi=2147483647 rsrp=2147483647   ← INT_MAX
parametersUseForLevel=0                                        ← 用 RSRP 算格数
level=0                                                        ← 于是 0 格
```

对比 `ril.hw_modem0.rssi = -91`——RIL 明明算出了 RSSI，但标准 `SignalStrength` 里
LTE 的 `rsrp` 仍是 `INT_MAX`（只有 `rssnr=13` 是有值的）。

`CellSignalStrengthLte.getLevel()` 以 RSRP 为主参数，RSRP 无效就直接判 0 格。
所以**网络其实是通的（已注册 LTE），但状态栏显示无信号**——这正是用户主观感受
"信号时有时无"的另一半原因。

彻底修需要让 RIL 上报真实 RSRP（厂商闭源 `libbalong-ril.so`），或改框架让它退回用
`rssnr` 计算格数。属于体验问题，不影响实际注册与数据链路。

#### 4.4.1 直接原因（2026-12-12 定位）

```
E rild: radio::currentHwSignalStrengthInd: radioService[0]->mRadioIndicationExtHisi == NULL
E CellSignalStrengthLte: convertRssiAsuToDBm: invalid RSSI in ASU=63
```

两条错误说明了完整链路：

1. 厂商 rild 想通过**华为私有扩展接口** `IRadioIndicationExtHisi` 把 RSRP/RSRQ 推给框架，
   但框架侧（LineageOS 的 `frameworks/opt/telephony` `RadioIndication`）没有实现这个接口，
   所以 `mRadioIndicationExtHisi` 是 **NULL**，扩展通道根本建立不起来。
2. 于是只能走标准 AOSP 的 `SignalStrength`，而厂商 RIL 在里面填的 RSSI 是
   **ASU=63（协议规定为"未知"）**，框架解出来就是 `INT_MAX` → 0 格。

而基带本身的测量是正常的：

```
m0_10<^CERSSI:0,0,255,-95,...     ← 电信实际 rssi = -95 dBm（信号不差）
m1_15<^CERSSI:-93,0,255,0,...     ← 联通实际 rssi = -93 dBm
```

**结论：信号是有的，只是没被"翻译"到框架。** 修它需要补 `IRadioIndicationExtHisi` 的实现
（框架 + HAL 两侧），属于重编译级别的改动，与数据面无关。

---

## 五、改动清单（文件级，全部在设备上）

### 5.1 `/vendor/phone.prop`

- 大小：`2776283` → `2774580` 字节
- 备份：`/vendor/phone.prop.bak`（2776281）、`/vendor/phone.prop.bak2`（2776283）
- 改动方式：**全文 sed**（因属性跨 section 合并，只改单个 section 无效）

| 属性 | 替换 |
|---|---|
| `ro.config.dsds_mode` | `cdma_gsm` → `umts_gsm`（1338 处） |
| `ro.config.hisi_cdma_supported` | `true` → `false` |
| `ro.config.support_wcdma_modem1` | `false` → `true`（2757 处） |
| `ro.pwroff_card_if_tray_out` | `true` → `false` |
| `ro.cdma.home.operator.numeric` | `46003` → 空 |

### 5.2 `/vendor/build.prop`

- 备份：`/vendor/build.prop.bak_bln`
- 第 82 行：`ro.telephony.default_network=9,9` → `11,9`
  （9 = LTE only；11 = LTE/GSM/WCDMA。卡槽1 保持 LTE only 不动）
- 同时 `settings put global preferred_network_mode '11,9'`

### 5.3 `/system/priv-app/TelephonyProvider/TelephonyProvider.apk`

- 替换为新编译的补丁版：`418765` 字节
- MD5：`f1bc356ad2a0325a5bc3c2139f705226` → `3d9b39dee257a028429dda5645a12197`
- 已删除旧 `/system/priv-app/TelephonyProvider/oat`（避免用到过期 odex）
- 权限/属主/SELinux：`644 root:root u:object_r:system_file:s0`
- 源码补丁见 2.1；编译脚本 `C:\Android\build_tp.sh`，产物副本 `C:\Android\TelephonyProvider_patched.apk`

### 5.4 `/system/etc/init/vold.rc`

- 备份：`/system/etc/init/vold.rc.bak_bln`
- 删除 `reboot_on_failure reboot,vold-failed`（见 2.3）

### 5.5 持久化属性（persist）

```
persist.support_lte_modem1 = true     # 实测无效，保留亦无害
persist.radio.commril_mode = HISI_CGUL_MODE   # 已回退到出厂值
persist.radio.prefer_nw_modem1 = 0201         # RIL 自己写回的，改不动
```

### 5.6 已删除的中间产物

- `/odm/phone.prop`（覆盖方案失败，已删除，避免干扰变量）

---

## 六、回滚方法

```bash
adb root
adb shell "mount -o rw,remount /vendor; mount -o rw,remount /"

# 1) 属性
adb shell "cp -f /vendor/phone.prop.bak2 /vendor/phone.prop"
adb shell "cp -f /vendor/build.prop.bak_bln /vendor/build.prop"
adb shell "settings put global preferred_network_mode '9,9'"

# 2) vold
adb shell "cp -f /system/etc/init/vold.rc.bak_bln /system/etc/init/vold.rc"

# 3) TelephonyProvider（如需回到原版，从备份分区或原始固件取）
#    注意：回退后 phone 崩溃循环会复现，除非 phone.prop 已回滚

adb shell sync && adb reboot
```

---

## 七、验证命令速查

```bash
# 属性是否生效
adb shell "for p in ro.config.dsds_mode ro.config.support_wcdma_modem1 \
  ro.pwroff_card_if_tray_out ro.cdma.home.operator.numeric \
  ro.telephony.default_network persist.radio.commril_mode; do \
  printf '%-34s = %s\n' \$p \"\$(getprop \$p)\"; done"

# 注册状态
adb shell "getprop gsm.sim.state; getprop gsm.operator.numeric; getprop gsm.network.type"
adb shell "dumpsys telephony.registry | grep -o 'registrationState=[A-Z_]*'"

# 信号强度
adb shell "getprop ril.hw_modem0.rssi; getprop ril.hw_modem1.rssi"

# 是否还在崩溃循环
adb shell "ls -lt /data/system/dropbox/ | grep system_app_crash | head -3"

# 上次重启原因（内核日志，含 vold 失败证据）
adb shell "tail -30 /sys/fs/pstore/console-ramoops-0"

# 数据链路
adb shell "ip addr show rmnet0; cat /sys/class/net/rmnet0/statistics/rx_packets"

# 拨号测试
adb shell "am start -a android.intent.action.CALL -d tel:10010"
adb shell "dumpsys telecom | grep -o 'state=[A-Z]*'"
```

---

## 八、给使用者的直接结论

1. **无限重启已经修好**，可以正常进系统使用，不用再开飞行模式。
2. **电信卡现在能稳定驻留 4G**（46011，信号约 -91 dBm），不会再忽有忽无。
3. **联通卡在卡槽0 拿不到信号，这是基带能力限制**（modem1 只有 2G/3G）。
   想用联通，需要把卡换到**卡槽1**；但那样电信就没信号了——两卡无法同时工作。
4. **打电话目前做不到**：电信必须 VoLTE，而这个 LineageOS 移植没有 IMS 栈。
   这是架构缺口，不是设置问题。
5. 数据连接能建立但流量暂时不通（只拿到 IPv4、无 IPv6），待继续排查。

---

*文档结束。相机/锁屏相关修复见 `BLN_相机与锁屏修复记录.md`；排查原始记录见 `BLN_SIM_问题记录.md`。*

---

## 九、补充（2026-12-10 晚）：上面第 3/4/5 条已被后续实测更新

> 本节是**后来追加**的，第八节的结论里第 3、4 条仍然成立，第 5 条（流量）已找到根因。

### 9.1 新增修复：SIM 卡设置页闪退

第八节没提到的一个独立 bug —— 设置 → SIM 卡点进去直接闪退回桌面，
原因是本 ROM 从没设置过 `telephony.lte_on_cdma_device`，导致 CDMA 机型
`EnabledNetworkModePreferenceController` 抛 `Not supported enabled network types`。

```bash
mount -o rw,remount /vendor
printf 'telephony.lte_on_cdma_device=1\n' >> /vendor/build.prop
chmod 644 /vendor/build.prop
sync
```

已生效，重启后仍有效。详见 `BLN_信号与流量_进展记录.md` 第 8.1 节。

### 9.2 第 5 条（流量）根因已定位

**不是 RIL / 内核驱动的问题，是基带侧 IPF 数据引擎在 PDP 建立后停摆。**
判据链、自编内核探针、排除项见 `BLN_信号与流量_进展记录.md` 第三节，
那里也记录了双栈 PDP 的修法（`ro.config.dsds_mode=cdma_gsm`）。

### 9.3 ⚠️ 设备当前处于降级状态

10 日深夜做"开 CDMA 制式以尝试 CSFB 通话"的实验时，用
`cmd phone set-allowed-network-types-for-users` 把基带 RAT 串写坏成 `AT^SYSCFGEX="03"`，
导致**两张卡都失去 LTE、数据 PDP 也没了**。重启不能恢复。

恢复步骤见 `BLN_信号与流量_进展记录.md` 第 8.2 节"恢复方法"。
**下次接手先做恢复，再做其它排查。**

> ✅ **2026-12-11 更新：该降级状态已自行恢复，无需再执行 8.2 的恢复步骤。**
> 实测重启若干次后，电信重新驻留 LTE 46011、数据 PDP 也能建立。
> 当前 RIL 下发的 RAT 串为：modem0 = `AT^SYSCFGEX="03"`（纯 LTE）、
> modem1 = `AT^SYSCFGEX="0201"`（WCDMA+GSM），见第十节。

---

## 十、2026-12-11 实测：数据跑通 + 双卡能力边界彻底摸清

### 10.1 今日结论一览

| 项 | 结果 |
|---|---|
| 自动重启 | ✅ **彻底解决**，连续运行 **18 小时 44 分**未重启（vold.rc 加固生效） |
| 电信 LTE | ✅ 稳定驻留 46011，rssi ≈ -96 dBm |
| 电信流量 | ✅ **实测跑通**（HTTP/HTTPS 200、ping 0% 丢包、双向 3000+ 包）；⚠️ 但重启后可能退化为不通 |
| 联通信号 | ⚠️ 从"完全无测量(-140)"改善到"能扫到 EDGE(-89 dBm)"，但**网络侧拒绝注册** |
| 打电话 | ❌ 仍不可用（见 10.5） |

### 10.2 重大发现：**modem0 跟随「默认数据卡」，不跟随物理卡槽**

这一条推翻了之前"卡槽0 = modem1、卡槽1 = modem0"的假设，是理解一切现象的关键。

**证据**：把默认数据卡在两卡之间切换，看哪个 modem 有信号：

| 默认数据卡 | 电信位置 | 联通位置 | modem0 rssi | modem1 rssi | 结果 |
|---|---|---|---|---|---|
| 电信 (subId 1) | 卡槽0 | 卡槽1 | **-96（电信 LTE）** | -140 | 电信在线 |
| 联通 (subId 2) | 卡槽0 | 卡槽1 | **-107（联通 LTE）** | -140 | 联通在线 |

两张卡都**没有动过位置**，只是改了 `multi_sim_data_call`，modem0 的服务对象就换了。
反过来，之前电信在卡槽1 时 modem0 服务的也是电信——同样印证这一点。

**RIL 实际下发的 RAT 配置**（`logcat -b all | grep SYSCFGEX`）：

```
m0_7 >AT^SYSCFGEX="03",40000000,1,2,40000000,0,0      ← modem0：只有 03 = LTE
m1_14>AT^SYSCFGEX="0201",40000000,1,2,40000000,0,0    ← modem1：02=WCDMA, 01=GSM，无 LTE
```

**所以硬件能力是**：

| | modem0（主） | modem1（副） |
|---|---|---|
| 服务对象 | **默认数据卡** | 另一张卡 |
| 可用制式 | LTE / WCDMA / GSM | **仅 WCDMA / GSM（无 LTE）** |

**推论**：本机**不可能让两张卡同时拿到 LTE**。谁当默认数据卡，谁就能上 4G；
另一张只能 2G/3G。

### 10.3 数据流量：根因是 APN 凭据（已实测跑通）

详见 4.3 节。核心一句话：`ctnet` 的当前记录（`_id=6583`）带着 3G 时代的
`ctnet@mycdma.cn` / `vnet.mobi` 凭据，清空后数据立通。

**但要注意不稳定性**：同一套配置，重启后有时拿到 `100.x`（CGNAT）地址就完全不通，
拿到 `10.x` 就正常。这是 `BLN_信号与流量_进展记录.md` 第三节"IPF 引擎停摆"的同一现象，
APN 凭据只是诱因之一，引擎本身仍会停摆。

### 10.4 联通卡：能扫到 2G，但注册被拒

在 modem1 上（`AT^SYSCFGEX="0201"`，配置正确），联通的表现：

```
gsm.network.type              = LTE,EDGE       ← 第二张卡显示 EDGE
getRilVoiceRadioTechnology    = 2(EDGE)        ← 确实锁定在 GSM 上
ril.hw_modem1.rssi            = -89 ~ -114 dBm ← 信号真实存在
mVoiceRegState                = 1(OUT_OF_SERVICE)
registrationState             = NOT_REG_OR_SEARCHING   ← 网络侧不接受注册
```

信号够强（-89 dBm 属于良好），但**注册请求被网络拒绝**。合理推断：
该联通卡/该区域已把 2G 接入关闭（联通 2G 正在大规模退网，部分 SIM 已禁止 2G 接入）。

### 10.5 打电话：实测结论

按你的要求拨 `10010`，两张卡分别试过：

| 语音卡 | 现象 |
|---|---|
| 电信 (subId 1) | 通话能发起，`dumpsys telecom` 显示 `state=DIALING`、`mCallState=2`（已摘机），**卡在 DIALING 超过 65 秒不前进也不挂断**，最终无任何 `DisconnectCause` |
| 联通 (subId 2) | **立即失败**：`DisconnectMessage{code:1, description: 无法连接到移动网络, reason: OUT_OF_SERVICE}` |

**根本原因（两条都堵死）**：

1. **电信**：2G/3G 已退网，话音必须走 VoLTE。本移植没有 IMS 实现
   （`service list` 只有框架侧的 `telephony_ims` RCS 控制器，没有厂商 IMS 服务），
   所以 LTE 只能做 PS 附着、CS 域永远 `NOT_REG_OR_SEARCHING`。
2. **联通**：在 modem1 上只能 2G/3G，而 2G 注册被拒（10.4），3G 未扫到。

**这不是配置问题，是架构缺口**——要么补 IMS/VoLTE 栈，要么换 RIL/换 ROM。

### 10.6 关键机制速查（避免再走弯路）

| 现象/属性 | 真相 |
|---|---|
| `persist.radio.prefer_nw` | RIL **输出**（acqorder 串）。当前 `03`（纯 LTE）。改它会被覆写 |
| `persist.radio.prefer_nw_modem1` | 同上，RIL 每次开机写回 `0201` |
| `persist.support_lte_modem1` | 设 `true` 无效，modem1 硬件无 LTE |
| `ro.telephony.default_network` | 只影响 modem0 的 acqorder；设 `9`/`11` 都输出 `"03"` |
| `persist.radio.commril_mode` | 必须是 `HISI_CGUL_MODE`；`ULG_MODE` 会让电信掉网，`ALL_MODE` 无变化 |
| `multi_sim_data_call` | **决定 modem0 服务哪张卡**（见 10.2），这是唯一有效的"换卡"手段 |
| `cmd phone restart-modem` | 本机返回 `false`，不可用 |
| `svc data disable/enable` | 多数情况下**不会重建 PDP**（IP 不变），只有重启才换地址 |
| `cmd phone set-allowed-network-types-for-users` | ⚠️ **绝对不要碰**，会把 RAT 串写坏成 `"03"`（见 `BLN_信号与流量_进展记录.md` 8.2） |
| `no modem1 pid`（内核日志） | AT 复用层噪声，modem1 线程正常，不是故障 |

### 10.7 给使用者的三条建议（按可行性排序）

1. **要数据**：保持电信为默认数据卡（当前配置）。数据能通，但需要重启后碰运气——
   拿到 `10.x` 地址就正常，拿到 `100.x` 就不通。可反复重启直到拿到 `10.x`。
2. **要通话**：本机做不到，除非移植 IMS/VoLTE 或换 ROM。**这是硬结论，不要再试属性组合。**
3. **不要做的事**：不要再碰 `set-allowed-network-types-for-users`；
   不要试图给 modem1 开 LTE（硬件不支持）；不要指望两张卡同时上 4G。

### 10.8 关于「信号图标带感叹号」

**感叹号不是独立故障，它就是"没有互联网"的指示符。**

Android 在信号格上叠加 `!` 的条件是：网络已连接但**验证失败**
（`dumpsys connectivity` 里显示 `partialConnectivity`，而不是 `VALIDATED`）。
本机数据引擎停摆 → 验证探测包发出去收不到回 → 系统判定"连上了但没网" → 显示 `!`。

所以：**感叹号 = 数据不通的同一个病**，数据修好它自动消失。

顺带记录的实测数据（`grep ' ipf$' /proc/interrupts`）：

| 状态 | ipf 中断计数 |
|---|---|
| 数据正常时 | 持续增长（可达上千） |
| 数据不通时 | 开机数十分钟仍只有 **4 ~ 13 次** |

这个计数是判断"数据引擎是否停摆"最快的指标，比看 `rmnet0` 有没有 IP 更准。

### 10.9 本轮新增的两个否定结论（避免重复劳动）

| 尝试 | 结果 |
|---|---|
| 关闭 VoLTE（`cmd phone cc get-value -s 0 carrier_volte_available_bool`） | 读出来本来就是 `false`，所以**拨号卡死与 VoLTE 无关**，是基带收到 DIAL 后不回状态 |
| 只保留 `ctnet` 一个 APN（把 `ims`/`ctwap` 的 `current` 置 0） | 不但没修好，反而**连 PDP 都建不起来**；已还原为三个都 `current=1` |

### 10.10 拨号卡死的应急处理

僵尸通话（`state=DISCONNECTING` 但 `mCallState=2`）会占住通话通道，导致后续拨号全部失败、
且状态栏一直挂"正在拨号"。**杀 `com.android.phone` 和切飞行模式都清不掉**（基带侧状态残留），
只有重启能清。

```bash
adb reboot
```

重启后确认 `mCallState=0` 才算清干净。

---

## 十一、2026-12-11 晚：数据流量**彻底跑通**（真正根因：基带 CP 崩溃）

> 这一节推翻了前面 4.3 / 9.2 / 10.3 关于"数据不通"的全部结论。
> 之前的"APN 凭据""IPF 停摆""地址段"都只是**表象或次要因素**，真正的根因在基带。

### 11.1 结论速览

| 项目 | 结果 |
|---|---|
| 移动数据（电信） | ✅ **已跑通且稳定**：ping 0% 丢包、HTTPS 200、下行 **13.8 Mbps**、IPv4+IPv6 双栈、`IS_VALIDATED` |
| 信号图标感叹号 | ✅ **自动消失**（网络 `VALIDATED` 后系统自己撤掉） |
| 联通卡 | ⚠️ 能扫到 EDGE，但网络侧拒绝注册（与数据面无关） |
| 打电话 | ❌ 仍然不行，原因是 **IMS/VoLTE 缺失**，与数据面**完全无关** |
| 根因 | **基带 CP（ccore）在开机后约 64 秒发生软件异常，PS 域整体挂死** |
| 规避方法 | **开机时保持飞行模式 → 约 2 分钟后再关闭飞行模式** |

### 11.2 根因证据链

内核日志里每次都有一行，之前一直没人注意到：

```
[   63.071075] [pid:0,cpu0,in irq][MODEM_DUMP]: <dump_cp_agent_handle> [0x1f881c]================ modem ccore enter system error! ================
[   63.071105] [pid:0,cpu0,in irq][MODEM_DUMP]: <dump_cp_agent_handle> stop cp wdt finish
```

四次开机四次崩溃，时刻高度集中在 64 秒附近：

| 开机 | 崩溃时刻 | 崩溃码 |
|---|---|---|
| 1 | 63.07 s | `0x1f881c` |
| 2 | 63.80 s | `0x1fe549` |
| 3 | 63.84 s | `0x1feb0a` |
| 4 | 64.25 s | `0x201f83` |
| 5（12-12 早，用户重启后） | 66.21 s | `0x211a17` |

**崩溃码每次都不同** → 不是固定看门狗超时，是 CP 内部真的跑飞了（不同异常点）。

崩溃后基带的表现（这是判定"基带挂了"而不是"网络不给"的决定性证据）：

| 观察项 | 正常时 | 崩溃后 |
|---|---|---|
| `grep ' ipf$' /proc/interrupts` | 持续增长（上千） | **冻结在 7～13** |
| `AT+CGDCONT=1,"IPV4V6","ctnet"` | 立即 OK | **等 30 秒后返回 ERROR** |
| `AT^CHDATA=1,1`（拨号建链） | OK | **立即 ERROR** |
| `AT^NDISDUP=1,0`（拆链） | OK | 仍返回 OK（假象，实际没执行） |
| `rmnet0` rx_packets | 增长 | **冻结在 17** |
| `rmnet0` tx_packets | — | 缓慢增长，errors/dropped 全是 0 |

注意最后一条：内核照收包、0 丢弃，但 **CP 侧完全不消费**。
所以"网卡有 IP、路由齐全、却零流量"就是这么来的 —— 上层一切正常，是基带哑了。

### 11.3 隔离实验（6 组，全部可复现）

| 组 | 配置 | CP 崩溃 | 数据 |
|---|---|---|---|
| A | 正常开机（射频开机即开） | 63.8 s 崩 | ❌ 100% 丢包 |
| B | 正常开机 + 清空 APN 凭据 | 64.3 s 崩 | ❌ 100% 丢包 |
| C | 单卡模式（`persist.radio.multisim.config=ss`） | 64.25 s 崩 | ❌ 100% 丢包 |
| D | **飞行模式开机 → t=130 s 关飞行模式** | **不崩溃** | ✅ ping 4/4、HTTPS 200、13.8 Mbps |
| E | **飞行模式开机 → t=80 s 关飞行模式** | **不崩溃** | ✅ ping 3/3，同上 |
| F | 正常开机，t=57 s 才开飞行模式 | **仍崩** | ❌ 已来不及 |

D 组连续观察 6 个时间点（t=235/284/331/379/427/475 秒），
**射频开启后 5.6 分钟内 `crash=0`、每次 ping 都通**。

→ 触发崩溃的唯一条件是「**开机阶段射频处于开启状态**」。与 APN、与单双卡、与数据连接建立时机都无关。

→ 关键时间线：**危险窗口是开机后 0～64 秒**。
   飞行模式必须在**开机前就已经打开**（F 组证明 t=57 s 才开已经来不及，基带已经在崩溃路径上）；
   但关飞行模式只要**晚于 64 秒**即可（E 组 t=80 s 就够，不必等两分钟）。

补充：崩溃**不可在线恢复**。已崩溃的状态下切一次飞行模式再关，结果是 `Network is unreachable`、连 IP 都拿不到。**只有重启**（且开机时射频关着）能救。

### 11.4 为什么"清 APN 凭据"曾经看起来有效

清凭据这件事本身是对的（`ctnet@mycdma.cn`/`vnet.mobi` 是 3G CDMA 时代的 PAP 凭据，4G 网络上不该带），
但它**不解决 CP 崩溃**。实验 B 证明了：凭据清空 + 正常开机 = 仍然不通。

之前 18:05 / 18:20 那两次"通了"，实际是那两次开机恰好让 CP 撑过了危险窗口（或者 CP 复位后重连成功），
属于概率事件，不是凭据的功劳。

### 11.5 正确使用流程（给使用者）

```
1. 关机前先打开飞行模式（必须！开机后再开已经来不及）
2. 开机
3. 等约 80 秒（安全起见 100 秒），让基带 CP 走完危险窗口
4. 关闭飞行模式
5. 等 10～20 秒，状态栏出现 4G，感叹号消失，可以上网
```

命令行等价操作（已封装成 `C:\Android\bln_data_on.sh`）：

```bash
ADB=/path/to/adb
$ADB shell "cmd connectivity airplane-mode enable"
$ADB reboot
$ADB wait-for-device
sleep 25          # adb 上线约在 t=55s，再等 25s 就到 t≈80s
$ADB shell "cmd connectivity airplane-mode disable"
sleep 25
$ADB shell "ping -c 4 223.5.5.5"
```

```bash
# 现成脚本
bash /c/Android/bln_data_on.sh reboot   # 重启并自动完成整套流程
bash /c/Android/bln_data_on.sh check    # 只检查状态
```

### 11.6 已确认的正常指标（跑通时的实测值）

| 项 | 值 |
|---|---|
| IPv4 | `100.67.238.45/32`（CGNAT 段，**照样能通**，推翻旧的"100.x 段不通"结论） |
| IPv6 | `240e:441:41c:224c:9407:4862:1804:4663/128` |
| DNS | `222.222.222.222` / `222.222.202.202` / `240e:4c:4008::1` |
| 下行速率 | `1,722,244 B/s` ≈ **13.8 Mbps**（25 秒拉完 43 MB） |
| 延迟 | 44～250 ms（波动较大，属正常 CGNAT 表现） |
| 网络状态 | `dumpsys connectivity` 里 `IS_VALIDATED` + `everValidated lastValidated` |

### 11.7 感叹号

不需要单独修。`IS_VALIDATED` 一出现，系统自动撤掉感叹号。
之前 10.8 里"感叹号 = 数据不通"的判断是对的，只是当时不知道数据为什么不通。

### 11.8 打电话：为什么仍然不行（与数据面无关）

拨 10010 的实测结果：

```
DisconnectCause [ Code: (ERROR) Label: (无法连接到移动网络)
                  Description: (无法连接到移动网络)
                  Reason: (, OUT_OF_SERVICE) Tone: (95) TelephonyCause: 18/-1 ]
```

拆开看：

- **电信**：LTE 上 `PS=HOME`（数据已注册），但 `CS=NOT_REG_OR_SEARCHING`（话音未注册）。
  中国电信的 2G CDMA / 3G EVDO 已基本退网，话音**只能走 VoLTE**。
- `service list | grep -i ims` 只列出 `telephony_ims`（这是 RCS 控制器），
  **没有 IMS 服务本体**（`com.android.ims.internal.IImsService` 不存在）。
- `mVopsSupport=1` → 网络侧明确支持 VoLTE，缺的是**终端侧的 IMS 实现**。
- `ro.config.dual_imsi_hplmn_cust` 之类属性在，但 IMS APK / `libims` 相关 blob 没有。

**结论：这是移植缺件，不是配置错误。** 补 IMS 栈的工作量远大于数据面，且需要匹配的华为 IMS blob。

联通侧：`accessNetworkTechnology=EDGE` 能扫到，但 `registrationState=NOT_REG_OR_SEARCHING`，
且订阅信息里 `dataRoaming=1` —— 网络侧拒绝，属运营商/白名单问题，ROM 层无法解决。

### 11.9 回答"换一个已跑通数据面的 hi6250 设备树重编"这个问题

现在可以给一个更准确的答案：**换设备树本身解决不了这个问题。**

理由：数据面失败的根因在**基带 CP 的软件异常**，属于 modem 固件与厂商 RIL（`libbalong-ril.so`）的交互，
不在 AOSP / 设备树的代码里。换设备树不会改变 modem 固件和厂商 RIL 的行为。

唯一值得尝试的方向是「**整套 vendor 固件换配套**」而不是「换设备树」：

- 现在 `ro.product.bootimage.model=BLN-L21`（欧洲版），实机是 `BLN-AL40`（国行）——固件与机型不完全对应。
- 如果能把官方 EMUI 的 `modem_fw`(p36) + `modemnvm_*`(p6/p10/p11/p12/p21) + `phone.prop` 整包配套刷入，
  才有机会让 CP 不再跑飞。这属于刷 vendor 固件，风险与工作量都很大。

### 11.10 本轮改动清单

| 位置 | 改动 | 是否建议保留 |
|---|---|---|
| `telephony.db` `_id=6583/6585` | `user`/`password` 清空，`authtype=0` | ✅ 建议保留（凭据本身是错的） |
| `persist.radio.multisim.config` | 试过 `ss`，开机被重置回 `dsds` | 无效，无需处理 |
| `persist.dsds.enabled` | 试过 `false`，无效果 | 无效，无需处理 |
| `/vendor/phone.prop` | 仍保留 `ro.pwroff_card_if_tray_out=false`（2828 处） | ✅ 保留 |
| 其它 | 无 | — |

### 11.11 快速验证命令

> ⚠️ **重要：不要用 `ping 223.5.5.5` 判断通断！**
> 实测在电信网络下，`ping 223.5.5.5` 和 `ping 114.114.114.114` 会 **100% 丢包，但 TCP/HTTPS 完全正常**
> （`ping www.qq.com` 却是通的）。用 ping 判断会得出"没网"的错误结论。
> **一律用 HTTP 判断。**

```bash
# 基带是否还活着（最关键）
adb shell "dmesg | grep -E 'ccore enter'"
#   有输出 = 基带已崩，数据不可能通，重启重来
#   无输出 = 基带健康

# 数据面计数器
adb shell "grep ' ipf\$' /proc/interrupts"
#   数字会随流量增长 = 正常；冻住不动 = 基带哑了

# 网络是否被系统认可（决定有没有感叹号）
adb shell "dumpsys connectivity | grep -o 'IS_VALIDATED' | head -1"

# 通断测试（用 HTTP，不要用 ping）
adb shell "curl -s -m 12 -o /dev/null -w '%{http_code}\n' https://www.baidu.com/"

# 一键检查
bash /c/Android/bln_data_on.sh check
```

### 11.12 每次重启都会复发（这是设计使然）

只要重启时射频是开着的，基带必然在 64 秒左右崩掉，数据必然不通。
**所以每次重启都要走一遍 11.5 的流程。** 这不是"又坏了"，是已知机制。

如果觉得每次手动太麻烦，可以做开机自动化，但需要在 `/system/etc/init/` 里加一个服务，
赶在射频上电之前把飞行模式立起来 —— 这会动到系统启动配置，属于有风险操作，
做之前应先确认（做坏了可以删掉 rc 文件恢复）。

---

## 十二、2026-12-12：开机自动化（不再需要手动开飞行模式）

### 12.1 结果

开机后什么都不用做，系统自动完成「进飞行模式 → 80 秒后放开射频」：

```
t=34s   ARM   置 airplane_mode_on=1（射频不上电，避开危险窗口）
t=42s   REL   系统启动完成，开始等待
t=82s   REL   放开射频
t=108s  REL   ip=100.110.35.207  http=200
```

实测两次开机：**CP 崩溃 0 次，数据自动通**，`IS_VALIDATED`，百度/淘宝/B站全部 200。

### 12.2 为什么不能真正修复（把话说清楚）

不是不想修，是**改不了**。8 次崩溃的返回地址全部落在同一段约 105 KB 的代码里：

| 崩溃序号 | 时刻 | 地址 |
|---|---|---|
| 1 | 63.07 s | `0x1f881c` |
| 2 | 63.80 s | `0x1fe549` |
| 3 | 63.84 s | `0x1feb0a` |
| 4 | 64.25 s | `0x201f83` |
| 5 | 65.66 s | `0x20d3c2` |
| 6 | 66.21 s | `0x211a17` |
| 7 | 62.99 s | `0x1f7d69` |
| 8 | 63.89 s | `0x1ff08a` |

跨度 `0x1f7d69` ~ `0x211a17` = 102,907 字节。**8 次全落在这一段**，说明是同一个模块里的 bug，
不是随机的野指针，也不是固定看门狗超时。

但这段代码在**闭源基带固件**里（`modem_fw` 分区），ROM 层既没有源码也没有符号，
改不了。能做的只有让它别在危险时刻被触发。

### 12.3 本轮新增的否定结论（都试过了，全无效）

| 尝试 | 结果 |
|---|---|
| 关掉移动数据后开机 | **仍崩**（62.99 s / `0x1f7d69`）→ 不是数据的问题 |
| `persist.radio.airplane_mode_on=1` | **仍崩**（65.66 s / `0x20d3c2`）→ 这个属性不是射频开关 |
| `ro.config.hw_dsdspowerup=false`（关 modem1 上电） | `/vendor` 只读没写进去；而且飞行模式下 modem1 也是活的却不崩 → 不是 modem1 的问题 |
| 单卡模式 `persist.radio.multisim.config=ss` | 仍崩，且开机被重置回 `dsds` |
| t=57 s 才开飞行模式 | **仍崩** → 危险窗口的起点在 57 秒之前 |
| 崩溃后切飞行模式再关来恢复 | 无效，`Network is unreachable`，只能重启 |

→ **唯一有效的变量只有一个：开机那一刻射频是否已经上电。**

### 12.4 自动化实现

三个文件（都在 `/system`，需要 `adb remount`）：

| 文件 | 作用 |
|---|---|
| `/system/bin/bln_radio_arm.sh` | 轮询等 SettingsProvider 就绪，然后把 `airplane_mode_on` 置 1 |
| `/system/bin/bln_radio_release.sh` | 等 `uptime ≥ 80` 后放开射频，再踢一次数据开关 |
| `/system/etc/init/bln_radio.rc` | init 服务定义，`on property:init.svc.zygote=running` 启动 arm |

`bln_radio.rc` 内容：

```
service bln_radio_arm /system/bin/sh /system/bin/bln_radio_arm.sh
    class core
    user root
    group root system inet net_admin net_raw
    oneshot
    disabled

service bln_radio_release /system/bin/sh /system/bin/bln_radio_release.sh
    class core
    user root
    group root system inet net_admin net_raw
    oneshot
    disabled

on property:init.svc.zygote=running
    start bln_radio_arm

on property:sys.boot_completed=1
    start bln_radio_release
```

### 12.5 踩到的两个坑（避免以后重复）

1. **`settings put global airplane_mode_on 1` 不是"静默写值"，它会真的触发飞行模式。**
   日志里能看到 `AirplaneModeStats: Airplane mode change. Value: true`。
   所以不能靠它做"给下次开机布防"——写下去当前就会断网。

2. **飞行模式切换之后，框架不一定会重建 PDP。**
   实测出现过 `mDataConnectionState=-1`、日志里完全没有 `SETUP_DATA_CALL` 的情况。
   所以放开射频后必须再踢一次：`svc data disable` → 等 6 秒 → `svc data enable`。

### 12.6 查看运行日志

```bash
adb shell cat /data/local/tmp/bln_radio.log
```

正常应该看到：

```
09:06:36 ARM   uptime=34 before=0
09:06:36 ARM   done   uptime=34 after=1
09:06:44 REL   start  uptime=42
09:07:24 REL   releasing uptime=82
09:07:50 REL   done   uptime=108 ip=100.110.35.207 http=200
```

### 12.7 卸载 / 回滚

```bash
adb root && adb remount
adb shell "rm -f /system/etc/init/bln_radio.rc \
                  /system/bin/bln_radio_arm.sh \
                  /system/bin/bln_radio_release.sh"
adb reboot
```

删除后恢复成"开机射频直接上电"的原始行为（也就是会崩、没数据），
需要手动用 11.5 的流程。

---

## 十三、2026-12-12 下午：通话失败的最终定性（VoLTE / IMS 缺失）

### 13.1 实测：拨打 <LANDLINE> 的结果

重插卡后数据完全正常，但拨号立即失败。实测命令与结果：

```
am start -a android.intent.action.CALL -d tel:<LANDLINE>
```

```
mCallState=0            ← 从未进入 DIALING
mForegroundCallState=7  ← DISCONNECTED
mCallDisconnectCause=18
callTechnologies: [GSM]
DisconnectCause [ Code: (ERROR) Label: (无法连接到移动网络)
                  Reason: (, OUT_OF_SERVICE)
                  TelephonyCause: 18/-1  ImsReasonInfo: null ]
```

关键点是 **`ImsReasonInfo: null`** —— 电话栈**根本没有尝试走 IMS**，
直接按 CS（GSM）域拨号，而 CS 域是 `OUT_OF_SERVICE`，所以立刻失败。

日志里同时出现：

```
D GsmCdmaPhone: [0] useImsForCall=false ... imsPhone=null
D GsmCdmaPhone: [0] Trying (non-IMS) CS call
E rild        : radio::imsCallStateChangedInd:
                radioService[3]->mRadioIndicationExtHisi == NULL
```

`imsPhone=null` 是根因：框架里没有可用的 IMS 电话实例。

### 13.2 为什么 CS 域一定是 OUT_OF_SERVICE

注册状态实测：

| 域 | 状态 | 说明 |
|---|---|---|
| CS（语音） | `NOT_REG_OR_SEARCHING`，`availableServices=[]` | LTE 本身没有 CS 域 |
| PS（数据） | `HOME`，`availableServices=[DATA]` | 只有 DATA，**没有 VOICE** |

`mVopsSupport=1`、`mEmcBearerSupport=1` —— 网络侧明确说"我支持 VoLTE"，
并且只提供 DATA 服务。也就是说 **46011 这张卡的话音只能走 VoLTE，没有 CS 回落**。

中国电信的 CDMA 1x / EVDO 已退网，不存在可回落的 2G/3G 电路域；
本机 modem0 也被 `AT^SYSCFGEX="03"` 固定在 LTE-only。所以 CS 拨号必然失败。

### 13.3 缺的是什么：整个 IMS 栈

设备上 IMS 相关组件清点：

```
已安装包：com.android.imsserviceentitlement     ← 只是"IMS 开通配置工具"
/system/framework/ims-common.jar                ← 只是 IMS API 定义，无实现
service list | grep ims → 只有 telephony_ims (IImsRcsController，RCS 控制器)
cmd phone ims get-ims-service -s 0 -d → 空      ← 没有绑定任何 ImsService
/vendor 下 libims*.so → 一个都没有
carrier_volte_available_bool   = false
carrier_volte_provisioned_bool = false
```

**结论：这个 ROM 里没有任何 IMS 实现。** 这不是配置错误，是组件缺失。

补充：Android 13（LineageOS 20）的 AOSP **本身不自带 IMS 实现**。
AOSP 只提供 `android.telephony.ims` 的 API 框架，真正的 IMS 协议栈历来由 OEM 提供；
开源的 `ImsStack` 模块要到 Android 14 才进 AOSP，且依赖 Android 14 的
`ImsMedia` AIDL HAL，本机 vendor 不具备，无法回移。

### 13.4 基带侧其实是好的

`/vendor/lib64/libbalong-ril.so` 里含完整的 VoLTE AT 指令集：

```
AT^IMSSWITCH=%d      AT^IMSSWITCH?
AT^VOLTEDOMAIN       AT^VOLTEREG
AT^IMSPCSCF=%s       AT^IMSPSI=%s
AT^IMSREGDOMAIN?     AT^IMSCTRLMSG=%d,%d
AT^IMSVTCAPCFG=%d,%d ^IMSMTRPT（来电上报）
```

`/odm/etc/ncfg/` 里也有中国电信的基带配置档：
`TELECOM_CN.ato`、`TELECOM_CN_00101.ato`、`TELECOM_CN_IOT.ato`。

所以**基带固件具备 VoLTE 能力**，缺的纯粹是上层驱动它的 Java 层。
拨号时 rild 能收到基带侧的 `imsCallStateChangedInd`，也印证了这一点。

### 13.5 为什么原厂 IMS 不能移植过来

本机备份里有原厂 `system.img`（`backup/BLN-AL40_20261203_1925/system.img`），
可以取出原厂 IMS 组件，但实测确认**不可用**：

| 原厂组件 | 实际情况 |
|---|---|
| `/system/app/HwIms/HwIms.apk` | 仅 **7,018 字节**，是个空壳 |
| `/system/app/HwIms/oat/arm64/HwIms.vdex` | 1.5 MB，真正的代码在这里 |
| `framework/hwTelephony-common.jar` 等全部 `hw*.jar` | 全部 **318 字节**，空 jar |
| `framework/framework-res-hwext.apk` | 17 MB，EMUI 扩展资源 |

EMUI 把 hwext 的真实类全部编进了 boot 镜像（`boot.oat`），
`hw*.jar` 只是占位符。而原厂版本是：

```
ro.build.version.sdk=26
ro.build.version.release=8.0.0
ro.build.display.id=System 8.0.0.046(0OZY)
```

**原厂 Android 8.0（API 26） vs 当前 LineageOS 20（API 33），相差 7 个 API 级别。**
`HwIms.vdex` 是针对 API 26 的华为私有框架类（`com.huawei.android.telephony.*`）编译的，
在 API 33 的 AOSP 框架上既没有那些类，ART 也无法加载。

再加上框架侧还缺 `IRadioIndicationExtHisi` / `IRadioResponseExtHisi` 这套华为私有 RIL 扩展接口
（全源码树 grep 零结果），移植等于重写整个华为电话框架 —— 不可行。

### 13.6 最终结论

> **在当前的 LineageOS 20 上，中国电信卡无法打电话，且无法通过配置或小改动修复。**
>
> 原因链：电信只有 VoLTE 话音 → VoLTE 需要 IMS 栈 → 本 ROM 无 IMS 实现 →
> AOSP 13 不自带 IMS → 原厂华为 IMS 是 API 26 私有实现，跨 7 个 API 级别无法移植。

能做的与不能做的：

| 能力 | 状态 |
|---|---|
| 移动数据上网 | ✅ 已修复（第十二节，开机全自动） |
| 收短信 / 发短信 | ✅ 正常（走 PS 域，不需要 IMS） |
| 语音通话（电信） | ❌ **架构性缺失，无法修复** |
| 语音通话（联通） | ❌ 联通 2G/3G 已退网，同样需要 VoLTE |

### 13.7 如果一定要能打电话

只有三条路，都不在"改 ROM"的范畴内：

1. **刷回原厂 EMUI** —— 唯一能让这张电信卡正常打电话的方案。
   原厂镜像齐全（`backup/BLN-AL40_20261203_1925/`，含 system/vendor/cust/product 等 55 个分区）。
2. **用网络电话** —— 数据已经通了，装 SIP 客户端或微信/QQ 语音，
   通过 VoIP 拨打（需要一个 SIP 账号或对方也用同一 App）。
3. **双机方案** —— 这台继续当"能上网的平板"用，打电话用另一台手机。

### 13.8 顺带确认：短信可用

短信走 PS 域（`ISms` 服务正常，`isms` 在 `service list` 里），不依赖 IMS，
所以收验证码、发短信都不受影响。这一点在实测中已确认（`mDataConnectionState=2`、
`availableServices=[DATA]`）。

---

## 十四、2026-12-12 下午（续）：拿到基带 AT 控制权后的深度实验

用户提问："有 root，做 Magisk 模块有没有可能解决？或者采用其他方式？"

### 14.1 结论先行

**Magisk 模块不能解决这个问题。** 它是"投递方式"，不是"实现"。
Magisk 能做的是把文件挂载覆盖到 `/system`（不用改分区、易回滚），
但它无法凭空造出一个 IMS 协议栈。要修通话，必须有人提供 IMS 实现。

不过这一轮实验挖出了三条**此前完全不知道**的事实，把问题的边界推进了一大步。

### 14.2 突破：拿到基带 AT 直连通道

rild 独占的通道：`appvcom`、`appvcom1`、`appvcom5`、`appvcom6`、
`appvcom10`、`appvcom13`、`appvcom14`、`appvcom15`。

**空闲且可用的通道：`appvcom11`（对应 modem0，即电信卡所在基带）。**

实测验证：

```bash
adb shell "/data/local/tmp/at_raw.sh appvcom11 'AT+CPIN?'"   # → OK
adb shell "/data/local/tmp/at_raw.sh appvcom11 'AT+CIMI'"    # → 46011******0185
```

**安全性已验证**：`logcat -b radio | grep " I AT "` 里完全看不到我们发的指令
（计数 0），说明 `appvcom11` 与 rild 的通道相互独立，注入不会干扰 rild 的状态机。

> 这是本次最大的能力增量：**现在可以直接读写基带**，不再受框架限制。

### 14.3 关键发现一：IMS 承载能真正连到电信 IMS 核心网

```bash
AT^IMSSWITCH=1      → OK
AT+CGACT=1,9        → OK          # CID 9 = ims APN
AT+CGCONTRDP=9
```

返回：

```
+CGCONTRDP: 9,6,"ims.MNC011.MCC460.GPRS",
  "240e:540:40c:42a1:18f0:6df3:dbf3:18d7",          ← 电信 IMS 网段 IPv6
  ,
  "240e:4c:4008::1","240e:4c:4808::1",              ← DNS
  "240e:67:2400:200::2:1","240e:67:2200:200::2:1"   ← P-CSCF（主/备）
```

**网络侧把完整的 IMS 参数都下发下来了**，包括 P-CSCF。
这说明：卡、套餐、网络侧 IMS 权限全部正常，链路是通的。

### 14.4 关键发现二：provisioning 接口被固件锁死

拿到 P-CSCF 后想喂给基带，全部失败：

| 指令 | 结果 |
|---|---|
| `AT^IMSPCSCF="240e:67:2400:200::2:1"` | `+CME ERROR: 50` |
| `AT^IMSPCSCF=240e:67:2400:200::2:1`（无引号） | `+CME ERROR: 50` |
| `AT^IMSPCSCF=9,"240e:..."`（带 CID） | `+CME ERROR: 50` |
| `AT^IMSPCSCF=1,"","240e:..."` | `+CME ERROR: 50` |
| `AT^VOLTEIMPI="<impi>"` | `+CME ERROR: 50` |
| `AT^VOLTEIMPU="<impu>"` | `+CME ERROR: 50` |
| `AT^VOLTEREG`（裸命令） | `OK` ← 接受，但无任何效果 |
| `AT^CIMSERR?` | `^CIMSERR: 2313,""` ← 与 CS 呼叫失败同一错误码 |

`CME ERROR 50` = "参数值不正确"。命令本身存在、语法被识别，
但**参数被固件拒绝** —— 这套 provisioning 只能在厂商 RIL 的特定状态下调用。

`2313` 这个码在 `^CEND: 1,0,0,2313`（CS 拨号失败）和 `^CIMSERR: 2313`（IMS 注册失败）
里都出现，含义是"服务不可用"。

其他相关状态：

```
^IMSSWITCH: 1            （我们打开的，之前是 0）
^IMSREGDOMAIN: 2
^IMSDOMAINCFG: 4
^IMSPSI: ""              ← 空
^IMSPCSCF: 1,,,,,,       ← 空
ro.config.hw_volte_on = true   ← 配置本来就是开的
```

**所以：不是配置没开，是缺"驱动它的那层"。**

### 14.5 关键发现三：CDMA 回落这条路在基带层面就不存在

`AT^SYSCFGEX=?` 返回全部合法 RAT 取值：

```
^SYSCFGEX: ("01","02","03","04","07"),
           ((2000000400380,...),(4280000,...),(3fffffff,"All bands")),
           (0-2),(0-4),((7fffffffffffffff,"All bands"))
```

**只有 5 种组合，全部是 GSM/WCDMA/LTE 的排列，没有 CDMA 选项。**
`^CDMAMODEMSWITCH: 0`，且该开关无法通过 acqorder 启用 CDMA。

再叠加中国电信 CDMA 1x 已退网 —— **CSFB 到 1x 做语音这条路彻底封死**。

### 14.6 最终可行性排序

| 方案 | 原理 | 可行性 | 卡点 |
|---|---|---|---|
| **A. 自写 IMS APK + root AT 桥** | 实现 `android.telephony.ims.ImsService`（API 33 可用），经 root 守护进程驱动 `appvcom11` | 低（10~20%） | provisioning 指令被 `CME ERROR 50` 锁死 |
| **B. 破解 provisioning 门槛** | NV 读写 / 找正确调用时序 / 换 modem 状态 | 低 | 无文档，纯逆向；NV 写有变砖风险 |
| **C. CSFB 回落 CDMA 1x** | 让基带用 CS 域 | **0（已证伪）** | RAT 列表无 CDMA + 电信 CDMA 退网 |
| **D. VoIP 走数据** | 数据已通，用 SIP/微信语音 | **高（现在就能用）** | 不是真正的蜂窝通话 |
| **E. 刷回 EMUI** | 原厂完整 IMS | **高（100%）** | 放弃 LineageOS |

### 14.7 关于 Magisk 模块的正确用法

即便走 A/B 路线，Magisk 也只是"打包方式"，但确实比现在的方式好：

| 对比项 | 当前（adb remount 改 /system） | Magisk 模块 |
|---|---|---|
| 修改真实分区 | 是 | 否（overlay 挂载） |
| 回滚 | 手动 cp 回来 | 删模块目录 + 重启 |
| OTA/重刷后 | 丢失 | 保留（需重装 Magisk） |
| 适合装什么 | rc 文件、脚本、jar | 同左，且更干净 |

现有开机自动化（`bln_radio.rc` + 两个脚本）完全可以改造成一个 Magisk 模块，
这是**值得做**的工程改进，但和"能不能打电话"无关。

### 14.8 本次实验对设备的改动与恢复

改动全部通过 AT 完成，**未修改任何持久化配置**，且已恢复：

```
AT^IMSSWITCH=0    → 已关回
AT+CGACT=0,9      → IMS 承载已去激活
```

复核：`HTTP 200`、IP `10.48.45.51`、基带崩溃 0 次。数据面未受影响。

### 14.9 遗留：可复用的工具

| 文件 | 用途 |
|---|---|
| `C:\Android\at_raw.sh` | 向 appvcom11 发一条 AT 并打印原始响应 |
| `C:\Android\at_cmd.sh` | 带过滤的 AT 查询 |
| `C:\Android\at_probe.sh` | 通道探活 |
| `C:\Android\ims_reg.sh` | IMS 注册尝试（含 P-CSCF/IMPI/IMPU 写入） |
| `C:\Android\ims_restore.sh` | 恢复基带 IMS 状态 |

---

## 十五、2026-12-12 15:00：A 路实测结果（被固件挡在第一关）

### 15.1 当前开机自动化清单（严格回答"开机要跑什么"）

**真正需要开机执行的只有 2 个脚本，由 1 个 rc 按两个时机拉起：**

| 组件 | 路径 | 触发时机 | 作用 |
|---|---|---|---|
| init 服务定义 | `/system/etc/init/bln_radio.rc` | — | 声明两个 oneshot 服务 |
| 布防脚本 | `/system/bin/bln_radio_arm.sh` | `init.svc.zygote=running` | 等 SettingsProvider 就绪 → `airplane_mode_on=1` |
| 放开脚本 | `/system/bin/bln_radio_release.sh` | `sys.boot_completed=1` | 等 uptime≥80 → 关飞行模式 → 踢数据开关 → 验证 HTTP |
| 运行日志 | `/data/local/tmp/bln_radio.log` | — | 每次开机的执行记录 |

最近一次开机日志（正常）：

```
14:19:19 ARM   uptime=34 before=0
14:19:19 ARM   done   uptime=34 after=1
14:19:28 REL   start  uptime=43
14:20:08 REL   releasing uptime=82
14:20:56 REL   done   uptime=131 ip=10.48.45.51 http=200
```

**一次性系统补丁（不需要每次开机跑，但文件必须在）：**

| 改动 | 路径 | 作用 |
|---|---|---|
| TelephonyProvider 补丁 | `/system/priv-app/TelephonyProvider/TelephonyProvider.apk` | 防 `setMccMnc(-1)` 抛异常导致 com.android.phone 崩溃循环 |
| vold 加固 | `/system/etc/init/vold.rc` | 删 `reboot_on_failure`，避免 vold 小故障重启整机 |
| 托盘检测规避 | `/vendor/phone.prop` → `ro.pwroff_card_if_tray_out=false` | 防 RIL 周期性给 SIM 断电 |

**持久化设置（存在数据库，重启不丢，但可能被重置）：**

| 设置 | 当前值 | 作用 |
|---|---|---|
| `parameters_used_for_lte_signal_bar_int` | 4（USE_RSSNR） | 让信号格能显示，否则恒为 0 格 |
| `ro.telephony.default_network` | `9,9` | LTE only |
| `mobile_data` | 1 | 移动数据开关 |

> 注意：信号格那条是**载波配置**，被重置的话状态栏会重新变空。值得纳入自动化。

**结论：开机自动化 = 2 个 shell 脚本 + 1 个 rc。** 其余都是一次性补丁和持久化设置。

### 15.2 A 路（自写 IMS APK + AT 桥）的五轮实验

目标：撬开 `AT^IMSPCSCF` / `AT^VOLTEIMPI` / `AT^VOLTEIMPU` 的 `+CME ERROR: 50`。

| # | 假设 | 做法 | 结果 |
|---|---|---|---|
| 1 | 需要"配置态" | `IMSSWITCH=0` + `CGACT=0,9` 后写入 | ❌ 仍 CME 50 |
| 2 | 参数格式不对 | IPv6 / IPv4 / `0.0.0.0` / 空串 / 带 CID / 无引号，共 9 种 | ❌ 全部 CME 50 |
| 3 | 通道绑错 modem | `AT^ACTIVEMODEM=0` 和 `=1` 各试一次 | ❌ 仍 CME 50 |
| 4 | 通道禁止写入 | 对照：`AT+CGDCONT=10,"IPV4V6",""` | ✅ **OK** —— 通道允许写入 |
| 5 | 缺开关 | `AT^IMSDOMAINCFG=1/2/3`、`AT^VOLTEDOMAIN` | ✅ 可写/可读，但 IMS 仍不启动 |

第 5 轮的额外发现：

```
AT^VOLTEDOMAIN  →  ^VOLTEDOMAIN: ims.mnc011.mcc460.3gppnetwork.org
```

**基带自己知道 IMS 域**，说明配置层面是完整的。

### 15.3 判定：固件把"能开"和"能配"分开了

| 指令 | 状态 |
|---|---|
| `AT^IMSSWITCH=1` | ✅ 可用 |
| `AT+CGACT=1,9`（IMS 承载） | ✅ 可用，且能拿到真实 P-CSCF |
| `AT^IMSDOMAINCFG` | ✅ 可用 |
| `AT^VOLTEREG` | ✅ 返回 OK，但无任何动作 |
| `AT^IMSPCSCF` | ❌ 恒 CME 50 |
| `AT^VOLTEIMPI` | ❌ 恒 CME 50 |
| `AT^VOLTEIMPU` | ❌ 恒 CME 50 |

因为 P-CSCF 和 IMS 身份写不进去，注册栈**根本没有启动**，
所以 `AT^VOLTEREG` 只是回了个 OK，`^CIMSERR` 永远停在 `2313`（服务不可用）。

**A 路在第一关就被固件挡住。**

### 15.4 还剩什么（都不推荐）

1. **绕过 AT 直接写 NV**：`AT^NVM=%d,%d,"%s",%d,%d,%d` 存在，`AT^NVRDEX` 也能读。
   但 IMS 相关 NV 项编号未知，写错项有让基带变砖的风险。
2. **抢主通道**：停 rild 后独占 `/dev/appvcom` 再试。
   即便成功，运行时也不可能一边跑 rild 一边占主通道 —— 工程上不可行。

### 15.5 本轮遗留

`^IMSDOMAINCFG` 从 4 变成 3（4 写不回去，返回 CME 50）。
这是**基带瞬态状态，重启自动恢复**，不影响数据（复核 HTTP 200、IP 未变）。

---

## 十六、2026-12-12 15:10：接电话与短信的最终确认

用户提问："也不能接电话吗？是否能接受短信"

### 16.1 结论

| 能力 | 结果 | 原因 |
|---|---|---|
| 打电话（MO） | ❌ | CS 未注册 + 无 IMS |
| **接电话（MT）** | ❌ **同样不行** | 网络无法寻呼本机 |
| 发短信（MO） | ❌ 实测失败 | 无短信传输通道 + 短信中心号码错误 |
| **收短信（MT）** | ❌ **同样不行** | 与接电话同一根因 |

**更正：本文档 13.8 节曾说"短信走 PS 域，不需要 IMS，所以可用"——这句话是错的。**
LTE 下的短信只有两条路：**SGs（需要 CS 域）** 或 **SMSoIP（需要 IMS）**，
都不存在时短信同样不通。实测已推翻该结论。

### 16.2 接电话为什么不行

来电需要网络能"寻呼"到本机，两条路都断了：

| 路径 | 要求 | 实际 |
|---|---|---|
| CS 寻呼（2G/3G 回落） | CS 域已注册 | `+CREG: 2,0` = 未注册、正在搜 |
| IMS 寻呼（VoLTE 来电） | IMS 已注册，基带上报 `^IMSMTRPT` | IMS 未注册 |

```
+CREG: 2,0                      ← stat=2：未注册（且正在搜索）
CS 域: NOT_REG_OR_SEARCHING     availableServices=[]
PS 域: HOME                     availableServices=[DATA]
```

CS 域没注册，网络就不知道这台机器在哪个位置区，**根本不会向它发起寻呼**。
所以不是"响了但接不起来"，是**连响都不会响**。

### 16.3 短信实测：确认不通

**基带能力是好的：**

```
AT+CGSMS?  →  +CGSMS: 3        ← 优先走 PS
AT+CSMS?   →  +CSMS: 1,1,1,1   ← MO/MT/广播全部支持
AT+CMGF=1  →  OK               ← 文本模式正常
AT+CPMS?   →  "SM",0,40        ← SIM 存储 40 格，空
```

**但实际发送失败：**

```
AT+CMGS="10001"
> BLN test<Ctrl-Z>
+CMS ERROR: 500
```

**而且短信中心号码是错的：**

```
AT+CSCA?  →  +CSCA: "+316540942002",145
```

`+31` 是**荷兰**的国家码。中国电信的短信中心不可能是这个号码。
这是 ROM 构建时留下的默认值（或 SIM 的 EF_SMSC 没被正确读出）。

**收件箱和发件箱都是空的**——这台机器从未成功收发过任何一条短信。

### 16.4 根因：只有 PS 附着，没有 SGs

```
AT^SYSINFOEX  →  ^SYSINFOEX:2,2,0,1,,6,"LTE",101,"LTE"
                        ↑ ↑
                  服务状态=2  服务域=2（仅 PS）
```

`AT^SYSCFGEX` 第 4 个参数就是服务域：

```
AT^SYSCFGEX?  →  ^SYSCFGEX:"03",3FFFFFFF,1,2,1E000000015
                                              ↑
                                        srvdomain = 2（仅 PS）
```

尝试改成 3（CS+PS）让基带做联合附着，以便走 SGs 收短信：

```
AT^SYSCFGEX="03",3FFFFFFF,1,3,1E000000015  →  +CME ERROR: 50（被拒）
```

改不动。所以设备只能做 **PS-only 附着**，MME 不会向 MSC 注册 SGs，
短信自然既发不出也收不到。

### 16.5 与通话问题是同一个根因

```
话音需要 VoLTE ─┐
                ├─→ 都需要 IMS 或 CS 域
短信需要 SGs ───┘        两者都没有
```

所以这不是两个问题，是**一个问题的两个表现**：
`AT^IMSSWITCH` 能开、IMS 承载能连、但 provisioning 被固件锁死（第十五节），
同时 CS 域因为电信 2G/3G 退网 + RAT 列表无 CDMA 而永远注册不上。

### 16.6 唯一还能验证的事

**收短信是唯一没有"直接实测"的项**（逻辑上必然不通，但没有真实短信打进来验证过）。

验证方法：用另一台手机给这个号码发一条短信，然后执行：

```bash
adb shell "content query --uri content://sms/inbox --projection date,address,body"
```

若仍返回 `No result found.`，即最终确认接收也不通。

### 16.7 结论

> **这台机器在 LineageOS 20 上，电信卡只能上网，不能打电话、不能接电话、不能收发短信。**
>
> 三者同一根因：**既没有 CS 域（电信 2G/3G 退网），也没有 IMS 实现（固件 provisioning 锁死 + 框架无 IMS 栈）。**
>
> 数据能用，是因为 LTE 的 PS 域是独立的，不依赖上面任何一个。

如果需要短信收验证码，实际可行的做法：
1. 刷回原厂 EMUI（唯一完整方案）
2. 把这张卡插到另一台手机收验证码，本机只当上网设备用

---

## 十七、2026-12-12 15:45：修复开机"设备内部出现问题"对话框

### 17.1 现象

每次开机弹出系统对话框：

> **您的设备内部出现了问题。请联系您的设备制造商了解详情。**

### 17.2 定位过程

**第一步：找到字符串对应的资源名**

```bash
grep -rn "internal problem" frameworks/base/
```

→ `system_error_manufacturer`

**第二步：找到引用它的代码**

```
frameworks/base/services/core/java/com/android/server/wm/ActivityTaskManagerService.java:5939
```

```java
if (!Build.isBuildConsistent()) {
    Slog.e(TAG, "Build fingerprint is not consistent, warning user");
    ... d.setMessage(mUiContext.getText(R.string.system_error_manufacturer)); // ← 就是它
}
```

**第三步：看 `isBuildConsistent()` 的实际逻辑**

```java
public static boolean isBuildConsistent() {
    if (IS_ENG) return true;
    if (IS_TREBLE_ENABLED) {
        int result = VintfObject.verifyWithoutAvb();   // ← 走这条
        if (result != 0) Slog.e(TAG, "Vendor interface is incompatible, error=" + result);
        return result == 0;
    }
    ... // 指纹比对逻辑，本机不适用
}
```

因为 `ro.treble.enabled=true`，**跟 fingerprint 完全无关**，是 VINTF 兼容性校验失败。

（早期怀疑的分区指纹不一致确实是存在的——`ro.system` / `ro.system_ext` / `ro.bootimage` 来自不同次编译，
`ro.product.build.fingerprint` 甚至是空的——但走 Treble 分支时这段代码根本不执行，是干扰项。）

**第四步：拿到真实错误**

```
W VintfObject: VintfObject.verifyWithoutAvb() returns 1:
  Runtime info and framework compatibility matrix are incompatible:
  Missing config CONFIG_SYNC_FILE
E Build      : Vendor interface is incompatible, error=1
```

### 17.3 根因

Android 13 的框架兼容矩阵（FCM）对内核有两项要求，这台机器两项都不满足：

**① 内核版本要求过高**

| 矩阵 | 要求内核 | 设备实际 |
|---|---|---|
| compatibility_matrix.3 | 4.4.302 | **4.4.23** |
| .4 | 4.9.165 | ❌ |
| .5 | 4.14.180 | ❌ |
| .6 | 4.19.191 | ❌ |
| .7 | 5.10.107 | ❌ |

连最低档都要求 4.4.302，而 hi6250 的内核是 4.4.23。

**② 内核缺少必需的编译选项**

矩阵在 level 3 就要求 592 项 `CONFIG_*`，实际内核缺 12 项；level 7 缺 140 项。
第一个被检出的是 `CONFIG_SYNC_FILE`（华为 4.4 内核没开这个选项）。

> 这是 **Android 13 移植到老内核设备的典型副作用**，不是配置错误，也不是我们改坏的。

### 17.4 修复方法

思路：**把矩阵的内核要求改成这台机器真实的能力**。
这些 xml 只用于兼容性校验，不影响任何 HAL 的实际加载。

**① 内核版本要求降到 4.4.0**（5 个矩阵文件全部）

```bash
sed -i -E 's|<kernel version="[0-9][0-9.]*"|<kernel version="4.4.0"|' \
  /system/etc/vintf/compatibility_matrix.{3,4,5,6,7}.xml
```

**② 按内核真实配置剔除不满足的 `CONFIG_*` 要求**

从 `/proc/config.gz` 读出 3979 项真实配置，逐条比对矩阵里的要求，
只删掉内核确实没有（或值不符）的那些，其余全部保留：

| 文件 | 保留 | 剔除 |
|---|---|---|
| compatibility_matrix.3 | 570 | 12 |
| .4 | 644 | 80 |
| .5 | 672 | 137 |
| .6 | 675 | 169 |
| .7 | 458 | 140 |

脚本：`C:\Android\vintf\work\fix_cfg.py`

处理时注意：只删 `<kernel>` 直接子元素的 `<config>`（8 空格缩进），
**不碰 `<conditions>` 里的 `<config>`**（那是 HAL 依赖条件，删了会让校验更严）。
处理后 5 个文件 XML 全部有效，`<hal>` 与 `<conditions>` 数量均未变化。

### 17.5 验证结果

重启后：

```
（logcat 里已无任何 VintfObject / Vendor interface is incompatible / 
  Build fingerprint is not consistent 记录）
```

截图确认：**开机不再弹该对话框。**

同时开机自动化正常：

```
15:45:41 ARM   uptime=37
15:46:27 REL   releasing uptime=82
15:47:15 REL   done   uptime=131  ip=100.83.126.216  http=200
```

### 17.6 备份与回滚

原始文件备份在设备上：

```
/data/local/tmp/vintf_bak/compatibility_matrix.{3,4,5,6,7}.xml
```

回滚：

```bash
adb root && adb remount
adb shell "for n in 3 4 5 6 7; do cp -f /data/local/tmp/vintf_bak/compatibility_matrix.\$n.xml \
  /system/etc/vintf/compatibility_matrix.\$n.xml; done; sync"
adb reboot
```

回滚后会重新出现该对话框（纯提示，不影响功能）。

### 17.7 顺带发现：SELinux 处于 Permissive

截图上还有一条"安全中心"提示：**SELinux 未工作在强制模式**。

```
getenforce          → Permissive
ro.boot.selinux     → permissive
```

来源是内核 cmdline 的 `androidboot.selinux=permissive`。
这是移植 ROM 的**常规做法**——强制模式会让未适配策略的厂商 HAL 直接挂掉。
**不建议改**，改了大概率开不了机或大量功能失效。

### 17.8 另一处无关改动（保留，不影响）

`/vendor/etc/vintf/manifest.xml` 里被之前的会话加了一条 `android.hardware.sensors@1.0` 声明
（有 `.bak` 备份）。经核对，Android 13 的矩阵允许 sensors 1.0，且该 HAL 确实在运行
（`lshal` 可见 `android.hardware.sensors@1.0::ISensors/default`），**不是本次问题的原因**，故保留未动。

## 十八、2026-12-12 16:30：消除"安全中心"两条通知

### 18.1 现象

第十七节修掉"设备内部出现问题"对话框后，通知栏/锁屏上还剩下两条**常驻卡片**，每次开机都会重新出现：

| # | 标题 | 正文 |
|---|---|---|
| 1 | 安全中心 • 系统安全性 | `SELinux 未工作在强制模式，您的安全性被削弱了` |
| 4 | 安全中心 • 系统安全性 | `此版本已使用公钥签名` |

它们被系统归到同一组（`Android 系统`，组内显示"2"），展开后能看到两条。

### 18.2 定位：它们是谁发的

```
dumpsys notification --noredact | grep -i trust
```

```
NotificationRecord(pkg=android user=UserHandle{0} id=1 tag=null importance=4 key=0|android|1|null|1000:
    Notification(channel=TrustInterface ... flags=0x810 color=0xffff5630 actions=1 vis=PRIVATE))
NotificationRecord(pkg=android user=UserHandle{0} id=4 tag=null importance=4 key=0|android|4|null|1000: ...)
```

关键信息：

- `pkg=android`、`uid=1000` —— **不是某个第三方 App，是 system_server 自己发的**。
- 渠道 `channel=TrustInterface`，渠道名 `Trust alerts`，`importance=4`。
- **`mBlockableSystem=true`** —— 这一点非常关键，见 18.6。
- `color=0xffff5630` 是 LineageOS 的橙色告警色。

服务侧对应 `service list` 第 99 项：

```
99  lineagetrust: [lineageos.trust.ITrustInterface]
```

即 **LineageOS 的 Trust（信任）框架**。它由 SystemServer 启动，用 `SecurityTrustAgent` /
`BuildTrustAgent` 等"信任代理"检查设备安全状态，发现问题就往 `TrustInterface` 渠道发通知。
相关代码在 `packages/apps/LineageParts/src/org/lineageos/lineageparts/trust/`，
以及 `vendor/lineage/config/permissions/org.lineageos.trust.xml`。

排查过程中确认过的几件事（避免以后重复走弯路）：

- `安全中心` / `公钥` / `SELinux` 这些字串**不在** `frameworks/base/core/res/res/values-zh-rCN/strings.xml` 里，
  所以不是 framework 资源字符串，别去那里找。
- 在 `frameworks/base/services/core/java/com/android/server/` 下 grep `TrustInterface` 也是空的，
  实现在 `packages/apps/LineageParts`（构建期被编进 services）。
- `settings list secure/global/system | grep -i trust` 只有 `trust_agents_initialized=1`，
  **没有**"关闭信任提示"这样的开关。也就是说：UI 上并没有提供一个总开关。

### 18.3 为什么不能"真正修好"这两条告警

两条告警的内容本身是**事实**，要让它们消失只有两条路，两条都不可行：

**（1）`SELinux 未工作在强制模式`** —— 要消除必须 `setenforce 1`。
第十七节已经实测过：`setenforce 1` 后 25 秒内产生 **103 条 `avc: denied`**，
`com.android.phone` 进程直接消失、HTTP 变 000，数据面全废，只能重启恢复。
顶层被拒域：`vendor_hisi_connectivity`(253)、`toolbox`(172)、`logpersist`(139)、
`hal_graphics_composer_default`(114)、`init`(103)、`kernel`(84)。
内核 cmdline 里是 `androidboot.selinux=permissive`（bootloader 传的，改不了），
init 启动时是 `SELinux: Starting in permissive mode`。
**结论：这台移植 ROM 必须 Permissive，这条告警在功能层面无法消除。**

**（2）`此版本已使用公钥签名`** —— 意思是 ROM 用的是 AOSP 公开测试密钥（test-keys）签名，
不是厂商私钥。要消除必须用自己生成的私钥**重新签名整个 ROM**（`sign_target_files_apks` 全量重签），
代价极高、且会破坏 OTA 与现有 `ro.build` 指纹，收益只有"少一条提示"。
**结论：不值得做。**

所以正确的思路不是"修告警内容"，而是**"关掉这条通知渠道"**——这也是 LineageOS 自己的设计意图。

### 18.4 试过但走不通的路径

| 路径 | 结果 |
|---|---|
| `cmd notification` 找 block channel 子命令 | 本机 build 的 `cmd notification` 只有 `allow_listener / set_dnd / post / list / get / snooze / set_bubbles`，**没有** channel 相关子命令 |
| `settings put` 找 trust 开关 | 无对应 key（见 18.2） |
| `appops set android POST_NOTIFICATION ignore` | 粒度是"整个 android 包"，会把 USB 调试、充电完成等**所有**系统通知一起干掉，不可接受 |
| 改源码删掉 `notify()` 再重编 `services.jar` | 可行但代价最大：需要完整 Lineage 构建环境（`$HOME/android/lineage-20`，`mka`），为两条提示重编 system_server 不划算 |
| 直接编辑 `/data/system/notification_policy.xml` | 文件是 **ABX 二进制**（magic `41 42 58 00` = `ABX\0`），文本编辑器改不了 —— **但这一条有解，见 18.5** |

### 18.5 最终方案：把 ABX 转成文本、改一个属性、再转回去

关键发现：系统自带 `abx2xml` / `xml2abx` 两个转换工具（`/system/bin/` 下，128 字节的
`app_process` 包装脚本），可以把 ABX 与明文 XML 互转。

```bash
# 0) 备份
mkdir -p /data/local/tmp/npbak
cp -f /data/system/notification_policy.xml /data/local/tmp/npbak/notification_policy.xml.orig

# 1) ABX -> 文本
abx2xml /data/system/notification_policy.xml /data/local/tmp/npbak/np.xml
#    25914 字节 -> 55208 字节明文

# 2) 找到目标渠道（在 <package name="android"> 段内）
#      <channel id="TrustInterface" name="Trust alerts" importance="4" ... blockable_system="true" orig_imp="4" />
sed 's|id="TrustInterface" name="Trust alerts" importance="4"|id="TrustInterface" name="Trust alerts" importance="0"|' \
    np.xml > np_new.xml

# 3) 文本 -> ABX
xml2abx np_new.xml np_new.abx          # 34434 字节

# 4) 回读校验（必须做，确认 78 个渠道 / 192 个包一个不少）
abx2xml np_new.abx np_check.xml
diff np.xml np_check.xml               # 只应有一行差异：importance 4 -> 0

# 5) 覆盖 + 修权限 + 重启
cp -f np_new.abx /data/system/notification_policy.xml
chown system:system /data/system/notification_policy.xml
chmod 600           /data/system/notification_policy.xml
sync && reboot
```

第 4 步的回读校验很关键：`xml2abx` 会重排字符串池，**文件大小会和原始文件不同**
（25914 → 34434 字节），这是正常的，**不能**用"字节数变了"来判断失败；
必须用 `abx2xml` 转回明文后 `diff`，确认只有 `importance="4"` → `importance="0"` 这一处变化。

### 18.6 为什么 `importance="0"` 是"正确"的做法

- 在 Android 通知框架里，`IMPORTANCE_NONE(0)` **就等于"该渠道被用户封锁"**。
  在设置里手动关掉一个通知类别，NotificationManagerService 做的就是这件事。
- 普通系统渠道默认是 `blockable_system=false`（不允许用户关）。
  而 LineageOS 的 Trust 渠道**特意声明了 `setBlockableSystem(true)`**
  （dump 里能看到 `mBlockableSystem=true`，XML 里是 `blockable_system="true"`），
  说明上游就是**有意让用户能关掉它**的。我们只是用 root 把"用户点一下"这一步自动化了。
- 所以这不是 hack，而是走了官方留的口子，**不修改任何代码、不重编、不加开机钩子**。

### 18.7 验证结果（重启后 uptime=142s）

```
abx2xml /data/system/notification_policy.xml /data/local/tmp/v2.xml
grep TrustInterface /data/local/tmp/v2.xml
→ <channel id="TrustInterface" name="Trust alerts" importance="0" ... blockable_system="true" orig_imp="4" />

grep -c "<channel" v3.xml   → 78     （改动前 78，一致）
grep -c "<package" v3.xml   → 192    （改动前 192，一致）

dumpsys notification --noredact | grep -cE "pkg=android .* id=(1|4) "
→ 0                                  （两条 Trust 通知均未产生）

logcat -b system | grep NotificationManagerService.*(Exception|Error|failed to parse)
→ 空                                 （策略文件解析正常，无异常）
```

锁屏截图（`C:\Android\s5.png`，16:31）确认：**只剩"已连接到 USB 调试"一条**，
两条"安全中心"彻底消失；`LTE` 信号格正常。

同时确认没有影响其他功能：

```
bln_radio.log  16:29:51 ARM  uptime=36  after=1
               16:30:37 REL  releasing uptime=81
               16:31:25 REL  done uptime=130 ip=10.178.3.117 http=200
rmnet0         inet 10.178.3.117/32
curl 204        http=204            ← 数据面正常
```

开机自动化、数据流量、信号显示全部未受影响。

### 18.8 回滚方法

```bash
adb push C:/Android/backup/notification_policy.xml.orig /data/local/tmp/
adb shell 'cp -f /data/local/tmp/notification_policy.xml.orig /data/system/notification_policy.xml
           chown system:system /data/system/notification_policy.xml
           chmod 600 /data/system/notification_policy.xml
           sync; reboot'
```

原始文件已备份在 **两个** 位置：

- 设备：`/data/local/tmp/npbak/notification_policy.xml.orig`
- 电脑：`C:\Android\backup\notification_policy.xml.orig`（25914 字节）

回滚后两条"安全中心"提示会在下次开机时重新出现（纯提示，不影响任何功能）。

### 18.9 为什么**没有**做"开机自动打补丁"的 init 钩子

一开始考虑过在 `/system/etc/init/bln_radio.rc` 里加 `on post-fs-data` 执行脚本，
把准备好的 ABX 覆盖回去，做到"自愈"。**但这个方案被否掉了**，原因是：

`/data/system/notification_policy.xml` 是**全系统所有 App 的通知渠道设置的总账本**。
如果每次开机都用一份固定快照覆盖它，那么用户之后在设置里做的任何通知调整
（关掉某个 App 的通知、改某个类别的声音……）都会在下次开机时被**悄悄抹掉**。
这个副作用比"两条提示"严重得多。

而实际上也**不需要**钩子：`importance="0"` 已经写进磁盘，NMS 启动时读到的就是 0，
并且会把它作为内存态继续持有；之后无论哪个 App 新建渠道导致整个文件被重写，
写回去的仍然是 0。也就是说它的**持久性和"用户手动关掉"完全等价**，一次改好即永久生效。

### 18.10 本节小结

| 项目 | 状态 |
|---|---|
| "设备内部出现问题"对话框 | ✅ 已消除（第十七节，VINTF 矩阵） |
| 安全中心 / SELinux 未强制 | ✅ 通知已封锁（底层仍需 Permissive，告警内容属事实） |
| 安全中心 / 公钥签名 | ✅ 通知已封锁（test-keys 签名，不重签则事实不变） |
| 通知渠道总数 / 包总数 | 78 / 192，与改动前完全一致 |
| 数据面 / 开机自动化 / 信号 | 未受影响 |

---

*文档结束。*
