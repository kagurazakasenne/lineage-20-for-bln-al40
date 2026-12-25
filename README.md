# 荣耀畅玩 6X（BLN-AL40）LineageOS 20（Android 13）移植 ROM

🌐 **语言切换**：[简体中文](README.md) | [English](README_EN.md) | [Русский](README_RU.md)

给华为 **BLN-AL40**（国内叫"荣耀畅玩 6X"，麒麟 655 / hi6250 芯片）做的**非官方 LineageOS 20（Android 13）**移植。
这个项目里既有**可以直接在 TWRP 里刷入的刷机包**（见 GitHub Releases），也有**全部修改代码、补丁、脚本和调试记录**。

> ⚠️ **一句话先说清：这个 ROM 能上网、能拍照、能指纹解锁，但不能打电话、不能收发短信、联通卡基本没信号。**
> 适合拿来当一台能刷网页、聊微信、拍照的备用小手机，**不适合当唯一的主力通话手机**。

---

## 目录

1. [先看风险（刷之前必须读）](#1-先看风险刷之前必须读)
2. [已测试机型](#2-已测试机型)
3. [哪些功能能用、哪些不能用](#3-哪些功能能用哪些不能用)
4. [已知 Bug 和小毛病（附解决办法）](#4-已知-bug-和小毛病附解决办法)
5. [刷机包内容和隐私脱敏说明](#5-刷机包内容和隐私脱敏说明)
6. [刷机教程（一步一步照做）](#6-刷机教程一步一步照做)
7. [刷完后的正常现象和常见问题](#7-刷完后的正常现象和常见问题)
8. [截图](#8-截图)
9. [源码与自行编译](#9-源码与自行编译)
10. [致谢与许可证](#10-致谢与许可证)

---

## 1. 先看风险（刷之前必须读）

> 以下每一条都是认真写的。看不懂的地方先停下来查清楚，不要硬着头皮刷。

1. **只给 BLN-AL40 用，别的型号千万别刷。**
   刷错型号轻则开不了机，重则直接变砖，只能靠电脑 9008 / 华为刷机工具救。
2. **刷机必须已经解锁 Bootloader（BL 锁）并装好 TWRP。**
   华为早就关闭了官方解锁通道。如果你的手机现在还是原厂锁着的 Bootloader、也进不了 TWRP，**请先停下**，本包帮不了你解锁。
   本机全程使用的是 **TWRP 3.2.1**，别的版本 TWRP 未测试。
3. **会清空手机里所有个人数据。** 照片、视频、微信聊天记录、联系人、短信、已装的 App 全都会没。
   刷之前把重要东西备份到电脑或云端。
4. **有可能变砖。** 刷机途中断电、数据线断开、文件下载不完整、手动输错分区命令，都可能让手机起不来。
   刷之前手机电量至少保持在 **50% 以上**，最好接着充电器。
5. **TWRP 所在的两个分区绝对不能动！**
   这台机器的 TWRP 不在普通 recovery 分区里，而是放在 **`recovery_ramdisk`** 和 **`recovery_vendor`** 里。
   本刷机包**不会**碰它们。但如果你在 TWRP 里自己乱点 Wipe 分区列表、或者手动 dd 写错名字，把这两个分区覆盖掉，**TWRP 就没了**，以后救砖会麻烦很多。
6. **`odm` 分区也不要擦除或格式化。**
   相机参数库依赖原厂 `odm` 分区里的内容。本刷机包**不写 `odm`**，只要你不手动去格式化它，相机才能正常。
7. **SELinux 是 Permissive（宽松模式），系统安全性比官方 EMUI 低。**
   这是华为闭源驱动能跑起来的必要妥协。并且系统对电脑 USB 调试（adb）默认给了 root 权限——**不要把手机随便连到不可信的电脑上开 USB 调试**。
8. **非官方系统，没有谷歌框架（GMS）。**
   微信、支付宝等国内 App 大多能装；依赖 Google Play 服务 / SafetyNet / Play Integrity 的 App（部分银行、支付、游戏）可能提示环境不安全或拒绝运行（这类表现未逐个测试）。
9. **没有普通 App 能用的 root 管理器。**
   电脑 `adb shell` 进去就是 root；但手机里的 App 调 `su` 会提示找不到（**未内置 Magisk / su 授权管理**）。给手机装 Magisk 在本机上**未测试**，乱刷 boot 镜像可能导致基带防护失效、变砖，请谨慎。
10. **本刷机包的测试状态（诚实说明）。**
    包里的每一项修改（相机、指纹/锁屏密码、电信 4G 流量、开机自动化、不弹"设备内部出现问题"）都是**在 BLN-AL40 真机上逐项测试通过的**。
    但把这些修改统一合成一个干净 zip 时，手机不在作者手边，**这个合成后的最终 zip 本身还没有再上机完整刷一遍验证**。我们已对镜像内的文件、fstab、权限和 SELinux 标签做了逐项核对，并在下面把每一步写清楚，方便你刷完核对。万一刷完有问题，进 TWRP 还能救（见 [7.3 救砖与回退](#73-救砖与回退)）。

---

## 2. 已测试机型

| 项目 | 参数 |
|---|---|
| **实测机型** | **HUAWEI BLN-AL40**（荣耀畅玩 6X） |
| 芯片平台 | 海思麒麟 655（内部代号 hi6250 / BERLIN） |
| 内存 / 存储 | 4 GB RAM / 32 GB 闪存（作者机器配置） |
| 系统版本 | LineageOS 20.0（Android 13，AOSP 构建号 TQ3A.230901.001） |
| 内核 | Linux 4.4.23+（基于 hisi-oss 的开源内核，未改内核源码） |
| 基带 | 华为巴龙（Balong）闭源固件，`android infineon balong-ril 1.0` |
| 测试所用 SIM 卡 | **中国电信卡**（插在卡槽 2 也能识别，但建议插卡槽 1） |
| 测试所用 Recovery | **TWRP 3.2.1**（在 `recovery_ramdisk` + `recovery_vendor` 分区） |

**未测试、不建议刷的型号**：BLN-AL10、BLN-TL00、BLN-TL10、BLN-AL20 以及国外版 Honor 6X（BLN-L21/L22/L24 等）。虽然名字相近，分区表或基带配置可能不同。

---

## 3. 哪些功能能用、哪些不能用

### ✅ 实测能用

| 功能 | 实测情况 |
|---|---|
| 开机进系统 | 能正常进桌面，不会自动重启（依靠内置开机脚本） |
| **电信 4G 流量上网** | 正常上网、HTTP 请求返回 200/204，有 IPv4/IPv6 地址（开机后需等约 3 分钟自动流程结束） |
| 后置摄像头 | 正常预览、拍照，输出 3968×2976（约 1300 万）全分辨率，带闪光灯 |
| 前置摄像头 | 正常预览、拍照，前后切换正常 |
| **指纹解锁** | 正常（使用真实 TEE 的 Keymaster 3.0） |
| **锁屏密码** | 正常（新刷机后默认无密码，可自行在设置里添加） |
| 触屏 / 显示 / 重力感应 | 正常使用 |
| USB 连接电脑 ADB 调试 | 可用，`adb shell` 默认就是 root |
| "设备内部出现问题"开机弹框 | **已修好，不再弹** |
| 安全中心两条提示 | 新刷机**还会出现**（无害小提示，关闭方法见 Bug 5） |

### ❌ 不能用 / 做不到

| 功能 | 结果 |
|---|---|
| **打电话（打出去）** | 打不出去，拨号立即失败（原因：缺 VoLTE/IMS 协议栈，2G/3G 电路域未注册） |
| **接电话（打进来）** | 别人打不进来（网络无法在电路域寻呼到本机） |
| **发短信 / 收短信** | 发送失败、收不到 |
| **联通 SIM 卡** | 基本无信号；只能扫到 2G 信号且被网络拒绝注册。**不要用联通卡测流量** |
| 双卡同时 4G | 不可能（副卡基带硬件只支持 3G/2G；谁设为默认数据卡谁才能上 4G） |
| 电信 2G/3G 通话回落（CSFB / CDMA） | 固件不支持 CDMA 回落，且电信 CDMA 已退网 |
| 运营商在线 OTA 升级 | 非官方包，没有在线更新 |

**替代方案**：不能打电话时，联网后可以用微信语音、QQ 语音、企业微信或网络电话类 App 通话（数据网络正常）。紧急情况下请用另一台电话拨打 110/120 等紧急号码——**本 ROM 不要用于紧急呼救唯一设备**。

---

## 4. 已知 Bug 和小毛病（附解决办法）

### Bug 1：刚开机 2.5～3 分钟不能上网（这是故意设计的，不是坏了）
- **现象**：开机后进系统头两分多钟显示 4G 没出来或没网，大概第 2 分半到第 3 分钟突然就能上网了。
- **原因**：这台手机的基带固件（CP）有个 bug：**开机后 0～64 秒窗口内如果已经连上网，约 63～66 秒时基带会崩一次**，之后数据通道彻底瘫痪（有 IP 地址但一个数据包都不通）。
- **我们怎么绕开的**：系统内置了一个开机脚本（`bln_radio.rc` + 两个 shell 脚本），**一开机就自动打开飞行模式让射频不上电，等到开机满 80 秒后再自动关掉飞行模式**，再自动踢一下数据开关。
- **你要做的**：开机后泡杯茶等 3 分钟。**不要**在这 3 分钟里手动去关飞行模式（手动提前关掉可能正好撞上基带崩溃窗口，那就只能重启再来一遍）。

### Bug 2：状态栏信号格有时显示 0 格、或 4G 图标旁边带感叹号，但流量其实能用
- **原因**：厂商 RIL 库通过华为私有接口上报信号参数，LineageOS 原生框架接不住，标准接口里的 RSRP 是无效值，系统算不出格数；感叹号则常和网络探测（captive portal 检测）有关。
- **怎么办**：**不要用信号格判断能不能上网，直接打开网页/App 试一下。** 看状态栏 LTE 字样 + 实测打开网页更准。

### Bug 3：少数情况下重启后拿到了 `100.x.x.x` 开头的 IP，数据完全不通
- **原因**：基带里的数据转发引擎偶发"停摆"。实测规律：拿到 `10.x.x.x` 地址时数据正常，少数拿到 `100.x.x.x` 地址时数据不通。
- **怎么办**：**重启手机**，让开机脚本再跑一遍流程（多试一两次）。这个问题没有完全根治，属于概率事件。

### Bug 4：相机守护进程崩了相机就用不了
- **现象**：相机 App 突然黑屏、打不开或提示相机故障。
- **原因**：`CameraDaemon` 崩掉后，相机 provider 不会自动跟着重启（做了联动重启怕陷入死循环）。
- **怎么办**：重启手机即可恢复（开机时脚本会自动按正确顺序先启 `CameraDaemon`、再启相机服务，顺序错了相机会认成 0 个，所以不要手动单独强杀相机服务）。
- 另外，华为这套相机底层是 EMUI 8 时代的实现，部分新相机特性（高帧率模式、部分 CameraX 扩展效果）可能不支持。

### Bug 5：新刷完会出现两条"安全中心"通知
- 内容分别是：
  - `SELinux 未工作在强制模式，您的安全性被削弱了`（**内容是真的**，原因见风险第 7 条）
  - `此版本已使用公钥签名`（**也是真的**，ROM 用的是 AOSP 公开测试签名密钥）
- **不影响任何功能**。想关掉：
  - 在通知上**长按** → 点齿轮/通知设置图标 → 把 `Trust alerts`（Trust 通知）这一类关掉；或
  - 电脑执行 `adb shell` 后按文档第十八节的方法把该通知渠道 `importance` 设为 0。
- （作者自用那台手机这两条已经关掉了，仓库截图 `lockscreen_clean.png` 就是关掉之后拍的。）

### Bug 6：未测试 / 不保证的功能
以下功能**没有做过系统测试**，不保证好用：
- 个人热点（Wi-Fi 热点共享流量）、USB 网络共享
- 蓝牙打电话（电话本身不通，蓝牙通话自然也不通；蓝牙耳机听歌未系统测试）
- NFC 支付/门禁卡
- 深度睡眠功耗和续航（长时间待机掉电情况未专门测过）
- 第三方 GApps 包（谷歌服务包）：可以按 Android 13 ARM64 规范自行刷入测试，但**未测试**，且可能影响开机

---

## 5. 刷机包内容和隐私脱敏说明

### 5.1 刷机包里有什么

文件名类似：`LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip`，Release 页面同时提供 `.zip.sha256` 校验文件。

zip 里面只有：

- `images/kernel.img.gz` → 写入 `kernel` 分区（手机内核 + 引导）
- `images/ramdisk.img.gz` → 写入 `ramdisk` 分区（Android 启动 ramdisk）
- `images/system.img.gz` → 写入 `system` 分区（系统本体，含全部系统层修复）
- `images/vendor.img.gz` → 写入 `vendor` 分区（驱动/相机/基带 HAL 配置，含 fstab、电话属性、keymaster 修复）
- `META-INF/com/google/android/update-binary` → TWRP 自动执行的安装脚本（纯文本 shell 脚本，你可以解压出来逐行看）

安装脚本除了写入上面 4 个分区，还会自动做两件"格式化"：

1. 把 **`reserved2`** 格式化为 ext4 并挂载为 `/metadata`（Android 13 强制要求这个挂载点，而这台机器没有原生 metadata 分区，借用了闲置的 60MB `reserved2`）；
2. 把 **`userdata`（用户数据分区）格式化为 ext4**（并格式化 `cache`）。

> ⚠️ **为什么必须用 ext4 而不是 f2fs？**
> 这台手机的华为魔改 f2fs 驱动会在重启后把 `/data` 的根目录 inode 写坏，导致 `zygote` 直接崩、手机无限重启。实测换用 ext4 后完全稳定。

### 5.2 绝对不碰的分区

- **`recovery_ramdisk` 和 `recovery_vendor`（TWRP）——不碰**
- **`odm`（相机参数依赖）——不碰**
- `oeminfo`、`nvme`、`modemnvm_*`（存 IMEI / 校准数据的硬件分区）——**不碰**
- `cust`、`secure_storage`、`splash2`、`dts`、`dto`、`misc` 等——**全部不碰**

### 5.3 隐私脱敏（IMEI / MAC / 序列号）

- 四个镜像由**源码编译产物的暂存目录 + 通用补丁脚本**生成，**不是**从作者手机整盘原样 dump 下来的，因此**不含任何 `/data` 个人数据**（没有作者的电话号码、聊天记录、Wi-Fi 密码）。
- 镜像内没有写入任何 IMEI、Wi-Fi MAC 地址或手机序列号；这些标识由你手机自己的硬件分区（`oeminfo`/`nvram`）在开机时提供，**刷完你手机的 IMEI 和序列号还是你自己的**（前提是这些分区没被你自己擦过）。
- 仓库里的所有 `.patch` 和设备树文件也检查过，不含个人凭据。
- **联网行为说明**：系统内置的开机脚本在开机后放开网络时，会用 `curl` 请求一次 `https://www.baidu.com/` 检查网络是否通，结果只写进手机本地日志 `/data/local/tmp/bln_radio.log`，**不会向任何地方上传你的任何数据**。

---

## 6. 刷机教程（一步一步照做）

> 适合第一次刷机的人。全程大约需要 30～60 分钟（主要是等文件传输和第一次开机）。

### 6.1 准备清单

- 一台 **HUAWEI BLN-AL40**（再确认一遍型号！）
- 电量 **≥ 50%**
- 一条质量正常的 **USB 数据线**（刷机中途断线最危险）
- 已解锁 Bootloader，且手机里已有 **TWRP 3.2.1**
- 一台电脑，装好 `adb`（Google 官方 platform-tools 里有）
  - Windows 下载地址：Google 官方 "SDK Platform-Tools for Windows"
  - 解压后在文件夹里右键"在终端打开"就能用 `adb` 命令

### 6.2 第一步：确认手机型号和 TWRP 能进

1. 手机正常开机时连电脑，电脑终端执行：
   ```bash
   adb shell getprop ro.product.model
   ```
   **必须显示 `BLN-AL40`**。显示别的型号请立即停止，不要继续。
2. 学会怎么进 TWRP：**长按电源键关机 → 同时按住「音量上键 + 电源键」→ 看到 TWRP 界面松开**。
   - 如果进不去 TWRP，请先停下来把 TWRP 装好再来，不要在没有 TWRP 的情况下刷这个包。

### 6.3 第二步：备份（很重要）

- 把照片、文件用 TWRP 拷到电脑，或用手机自带备份工具备份。
- **在 TWRP 里做一次完整备份**（TWRP 主界面 → `Backup` → 勾选 `System`、`Vendor`、`Data` 以及列表里能看到的 `kernel` / `ramdisk`（如果有）→ 滑动备份）。
  - 把这份 TWRP 备份通过 TWRP 文件管理器或开机后 `adb pull /sdcard/TWRP/BACKUPS/...` 拷到电脑上留底。

### 6.4 第三步：下载刷机包并核对 SHA256

1. 到本仓库 GitHub 页面顶部的 **Releases** 下载最新版的 `.zip` 和 `.zip.sha256`。
2. 核对文件有没有下坏（可选但强烈建议）：
   - Windows（PowerShell）：
     ```powershell
     Get-FileHash .\LineageOS-20.0-xxxx.zip -Algorithm SHA256
     ```
     把显示的 Hash 和 `.sha256` 文件里的值对比，**必须一模一样**。
   - Linux / macOS：
     ```bash
     sha256sum -c LineageOS-20.0-xxxx.zip.sha256
     ```

### 6.5 第四步：把刷机包拷进手机并刷入（TWRP 卡刷，推荐）

1. 手机进 TWRP，用数据线连电脑，在电脑上把 zip 拷进手机内置存储（或 SD 卡）：
   ```bash
   adb push LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip /sdcard/
   ```
2. **清一下旧数据**（防止旧系统残留导致冲突）：
   - 在 TWRP 主界面点 **`Wipe`（清除）**；
   - 只勾选 **`Data`**、`Dalvik / ART Cache`（如果有）、`Cache`（如果列表里有），**不要**手动去 Advanced Wipe 里勾选 `System`/`Vendor`/`odm`/`recovery` 等其它项；
   - 滑动底部滑块确认清除。
   > 这一步会删掉你手机里的全部个人数据！不过安装脚本后面也会自己格式化 `/data` 和 `/metadata`，这里只做清理旧文件用。**绝对不要点 "Format Data" 里把其它未列出分区一起格式化。**
3. 回到 TWRP 主界面，点 **`Install`（安装）**：
   - 找到刚才拷进去的 `.zip` 文件并点它；
   - **确认 "Zip signature verification"（签名校验）不用管/可关掉**（自编译包未做 TWRP 签名验证）；
   - **滑动底部的滑块开始刷机**。
4. 刷机过程大概 **5～15 分钟**。屏幕上可能好几分钟数字不变（正在写入 1.7GB 的系统数据），**只要没报错就不要断电、不要拔线、不要按电源键**。
5. 看到屏幕最下方显示安装完成（`Done` / `Flash finished` 之类）后，点右下角的 **`Reboot System`（重启进系统）**。
   - 如果 TWRP 弹出"是否安装 TWRP App"之类的提示，**选 Do not install（不安装）**。

### 6.6 第五步：第一次开机（耐心等！）

- **第一次开机会非常慢：可能 10～20 分钟**卡在 Logo 或开机动画，这是系统在首次优化应用，属正常现象。**千万不要强制关机**。
- 进入桌面后，如果一开始没网、信号图标奇怪，**先别动**，等开机满 **3 分钟**让基带防护脚本自动完成（它会自动开飞行模式→关掉→打开移动数据）。
- 如果手机插上 SIM 卡后需要确认 PIN（SIM 卡自己的 PIN 码，不是手机锁屏密码），正常输入 SIM 卡 PIN 即可（SIM 卡 PIN 一般在卡托大卡片上，默认常是 1234 或 8888，不懂问运营商；输错 3 次要 PUK 码，别乱试）。

### 6.7 第六步（可选）：进 TWRP 做一份"能用的系统"备份

进系统确认相机、上网、解锁都正常后，再进一次 TWRP 做一份 `system`/`vendor`/`kernel`/`ramdisk`/`data` 备份。以后万一刷别的东西弄坏了，在 TWRP 里 Restore 一下就回到现在好用的状态。

### 6.8 备选刷法：手动在 TWRP 里用 adb 写镜像（卡刷脚本失败时用）

适合能熟练使用命令行的用户。zip 里的镜像是 gzip 压缩过的 `.gz` 文件，在电脑上解压出 `kernel.img`、`ramdisk.img`、`system.img`、`vendor.img`（注意：**解压出来的是未稀疏化的原始 ext4 镜像**，直接 dd 就行），然后把四个 `.img` push 到 `/cache`（只有 122MB，放不下大镜像！）→ 所以**大镜像请放到电脑上用 Linux 直通或先放 SD 卡**。

**最简单可靠的手动方式是用一张 FAT32/exFAT 的 microSD 卡**：把解压出的 4 个 `.img` 放到 SD 卡根目录，插进手机进 TWRP：

```sh
# 在 TWRP 的 Terminal（高级 → 终端）里执行，SD 卡一般挂载在 /external_sd 或 /sdcard
BY=/dev/block/platform/hi_mci.0/by-name
dd if=/external_sd/kernel.img   of=$BY/kernel   bs=4M
dd if=/external_sd/ramdisk.img  of=$BY/ramdisk  bs=4M
dd if=/external_sd/system.img   of=$BY/system   bs=4M
dd if=/external_sd/vendor.img   of=$BY/vendor   bs=4M
sync
# 格式化 data 与 metadata
make_ext4fs -L data $BY/userdata
make_ext4fs -L metadata $BY/reserved2
```

（若 TWRP 里没有 `make_ext4fs` 命令，用 `mke2fs -F -t ext4 -b 4096 $BY/userdata` 代替。）

---

## 7. 刷完后的正常现象和常见问题

### 7.1 开机后数据上网的时间线（内置脚本自动做）

以开机 0 秒起算（实测日志大概时间）：

| 时间点 | 系统自己在做什么 | 你看到的 |
|---|---|---|
| ~35 秒 | 脚本检测到 zygote 启动，自动打开飞行模式 | 状态栏有飞机图标 |
| 开机完成后（~45 秒） | 第二段脚本启动，等满 80 秒安全线 | 还是飞行模式 |
| ~80 秒 | 自动关闭飞行模式，射频上电注册网络 | 4G 图标出现 |
| ~95 秒～130 秒 | 自动关一次移动数据再打开，强制重建数据连接，然后测试网络 | **这之后就能正常上网了** |

查看脚本有没有正常跑（连电脑执行）：
```bash
adb shell cat /data/local/tmp/bln_radio.log
```
正常的话能看到 `ARM done` 和最后一行 `REL done ... ip=10.x.x.x http=200`（http=200 或 204 都算网络通了）。

### 7.2 常见问题速查

- **刷完卡在开机 Logo 超过 25 分钟 / 一直重启？**
  进 TWRP，确认：① 没有动过 `recovery_ramdisk` / `recovery_vendor`；② `userdata` 已格式化为 ext4（在 TWRP Wipe → Advanced Wipe 里选中 Data → Repair or Change File System 看它是不是 ext4）；③ `odm` 分区还在（没被擦）。
  如果 f2fs 残留导致 `/data` 挂载失败，在 TWRP 里手动把 Data 格式化成 ext4 再开机。
- **电信卡能上 4G 但微信发不出图/网页打不开？**
  可能是 Bug 3（拿到 `100.x` IP）。开关一次飞行模式有时不够，**重启手机**最稳。
- **SIM 卡没反应、一直"无 SIM 卡"？**
  先关机重新插拔卡托确认插紧，重启后等满 3 分钟。千万不要用手去抠卡托检测排线。系统已经把托盘检测断电属性关掉（`ro.pwroff_card_if_tray_out=false`）。
- **想设置网络模式？**
  设置 → 网络和互联网 → SIM 卡 → 首选网络类型。卡槽 1 建议 LTE（电信卡）。

### 7.3 救砖与回退

- **还能进 TWRP**（大概率能，因为我们不动 TWRP 分区）：进 TWRP 把之前备份的 `kernel`/`ramdisk`/`system`/`vendor`/`data` Restore 回来，手机就回到刷机前。
- **回退到原厂华为 EMUI 8 系统**：需要原厂分区镜像或华为官方刷机包（卡刷/线刷），请自行从华为固件站点获取对应 **BLN-AL40** 的固件。**注意：不要把别型号的固件刷进来。**

---

## 8. 截图

| 正常进入系统、没有报错弹框 | 关闭安全中心提示后的锁屏界面 |
|---|---|
| ![正常开机](screenshots/boot_no_error_dialog.png) | ![锁屏](screenshots/lockscreen_clean.png) |

（第一张图里还能看到那两条"安全中心"提示，说明新刷完它们确实在；第二张图是作者在自用机里手动关闭它们之后的效果，对应 Bug 5。）

---

## 9. 源码与自行编译

> 下面这节是给想自己改代码、编 ROM 的人看的。**普通用户直接刷 Release 里的 zip 就行，不需要看这里。**

### 9.1 仓库里有什么

| 路径 | 内容 |
|---|---|
| `device/huawei/bln/` | 改好的设备树完整文件（含静态分区、内核加载地址、`cts_stub` 编译桩等改动） |
| `local_manifests/bln.xml` | 上游依赖仓库清单（hisi-oss 的设备树、公共设备树、内核、sepolicy、vendor blobs、hardware） |
| `patches/` | 对上游各仓库的补丁（见下表） |
| `tools/apply_staging_patches.py` | **在编译完成后、打包镜像前**，把真机上验证过的所有改动打进 `out/.../system` 和 `vendor` 暂存目录 |
| `tools/bln_files/` | 上面脚本用到的文件（开机脚本、VINTF 矩阵、vendor manifest、相机内核模块等） |
| `tools/hwcam_patch/` | 相机内核补丁模块的 **C 源码**（`hwcam_patch.c`）和编译脚本 |
| `tools/update-binary`、`tools/package_flash_zip.py` | 生成 TWRP 卡刷包 |
| `docs/` | 五篇超详细中文开发调试记录（移植全过程、相机与锁屏修复、SIM/信号/流量修复全过程），所有踩坑细节都在里面 |
| `tools/build_tp.sh`、`tools/make_jsonlib.sh`、`tools/build_camprov.sh`、`tools/build_bln.sh` | 编译辅助脚本 |

### 9.2 各补丁打在哪个上游仓库

所有上游项目都来自 GitHub 的 `hisi-oss` 组织（`lineage-20` 分支）和 LineageOS 官方组织，具体基线 commit 见 `docs/base_commits.txt`。

| 补丁文件 | 目标路径（repo 项目） | 作用 |
|---|---|---|
| `device/huawei/bln/`（完整目录，已改好 `BoardConfig.mk` 和 `device.mk`） | `device/huawei/bln` | 静态分区、去 dynamic super、内核加载基址 0 + offset、`jsonlib` 桩模块 |
| `patches/device_huawei_hi6250-8-common.patch` | `device/huawei/hi6250-8-common` | 静态 fstab（按物理分区名挂载）、去掉 super_partition 参数、关动态分区、CameraDaemon `BERLIN` 参数、加 64 位相机 provider |
| `patches/telephony_provider_siminfo.patch` | `packages/providers/TelephonyProvider` | **防电话进程无限崩溃重启**：开机时 `subId=-1` 的 siminfo 更新不再抛异常 |
| `patches/frameworks_base_protolog.patch` | `frameworks/base` | `services.core.protolog.json` 与实际生成结果对齐（修复编译期 protolog 不一致） |
| `patches/android_system_vold_rc.patch` | `system/vold` | `vold.rc` 去掉 `reboot_on_failure`，vold 小故障不再重启整机 |
| `patches/vendor_apn_cn_ctnet.patch` | `vendor/apn` | 默认电信 `ctnet` APN 去掉 3G 时代 PAP 账号密码（否则新刷机默认 APN 凭据导致 LTE 有 IP 没流量） |

### 9.3 从零编译的步骤（Linux 主机，16GB+ 内存，建议加 16GB swap）

**重要提醒**：`soong_build` 分析阶段要吃 **19GB 左右内存**，如果 swap 不够会被系统 OOM Kill 掉（表现为日志只有 `Killed`）。请先确保 swap ≥ 16GB（`swapon --show` 检查已挂载！）。

```bash
# 1) 初始化 LineageOS 20 源码（分支 lineage-20），同步 Android 13 源码
repo init -u https://github.com/LineageOS/android.git -b lineage-20
# 放入我们的本地清单，然后同步
mkdir -p .repo/local_manifests
cp local_manifests/bln.xml .repo/local_manifests/
repo sync -c -j8 --no-tags

# 2) 拷贝改好的设备树（覆盖上游 device/huawei/bln，或在其上应用补丁后拷入额外文件）
rm -rf device/huawei/bln
cp -r <本仓库>/device/huawei/bln device/huawei/bln

# 3) 打补丁（按下面顺序，用 patch -p1 或 git apply）
patch -p1 -d device/huawei/hi6250-8-common < <本仓库>/patches/device_huawei_hi6250-8-common.patch
patch -p1 -d packages/providers/TelephonyProvider < <本仓库>/patches/telephony_provider_siminfo.patch
patch -p1 -d frameworks/base < <本仓库>/patches/frameworks_base_protolog.patch
patch -p1 -d system/vold < <本仓库>/patches/android_system_vold_rc.patch
patch -p1 -d vendor/apn < <本仓库>/patches/vendor_apn_cn_ctnet.patch
```

> 关于 `vendor/lineage` 等环境：编译前请保证 `breakfast bln` / `lunch lineage_bln-userdebug` 能找到设备。
> 本机验证过的编译变体是 **`userdebug`**（`breakfast bln` 默认就是它）。
> 上面 `device/huawei/bln` 直接覆盖时，`BoardConfig.mk` 与 `device.mk` 已含 设备树 diff 的全部内容，所以**不用再单独打 `device_huawei_bln.patch`**（重复打会失败，内容已合并）。

然后编译、打 staging 补丁、生成镜像、做成卡刷 zip：

```bash
source build/envsetup.sh
lunch lineage_bln-userdebug   # 与真机验证版本一致；breakfast bln 默认也是 userdebug
mka bacon -j4            # 第一次全量编译时间较长（数小时，取决于机器）
# 若中途因 cts 模块缺失报错，设备树已加 BUILD_BROKEN_MISSING_REQUIRED_MODULES := true 与 cts_stub

# 提取相机所需的 perfgenius@1.0 共享库（从任意原厂 BLN-AL40 vendor.img 提取，公开 stock 固件即可）
python3 <本仓库>/tools/extract_perfgenius.py /path/to/stock_vendor.img /tmp/pf1

# 把真机验证的修改打进编译好的暂存目录
python3 <本仓库>/tools/apply_staging_patches.py \
    --product-out out/target/product/bln \
    --stock-libs-dir /tmp/pf1

# 只重新打包镜像（不重编模块，保留我们改过的 staging）
# 注意：打完补丁后不要改变 lunch 变体（如 userdebug 换成 eng），否则 make 会触发 installclean 清空 staging 补丁
make snod vnod -j4

# 做成 TWRP 卡刷 zip（默认用刚编译出的 boot.img/boot_ramdisk.img）
# 注：Release 官方 zip 的 kernel/ramdisk 分区用的是真机实测验证过的两个分区原始镜像，开发者全量自编译可直接用下面默认参数
python3 <本仓库>/tools/package_flash_zip.py \
    --product-out out/target/product/bln \
    --kernel-img out/target/product/bln/boot.img \
    --ramdisk-img out/target/product/bln/boot_ramdisk.img \
    --out LineageOS-20.0-bln-al40-flashable.zip
```

### 9.4 相机内核补丁模块（`hwcam_patch.ko`）

这个模块解决华为相机驱动的一个坑：bootloader 给设备树注入了 `huawei,binderized=1`，而本 ROM 用的是非 binderized 的 HAL，驱动因此跳过了 `vb2q.ops` 和 `ioctl_ops` 的赋值，导致所有相机 ioctl 报 `-ENOTTY`、打开失败。

模块做两件事（完整 C 代码在 `tools/hwcam_patch/hwcam_patch.c`，只有约 80 行，GPL-2.0）：
1. 通过 `kallsyms_lookup_name("is_binderized")` 把该变量改为 `0`；
2. 遍历 `video_class` 下所有 `hwcam-userdev` 设备，补上 `s_iops_hwcam_dev` 的 `ioctl_ops`。

模块在开机 `post-fs-data` 阶段由 `/vendor/etc/init/hwcam_patch.rc` 加载，并紧接着启动 `CameraDaemon`。

### 9.5 基带直连调试小工具

`docs/` 里的 SIM 修复记录还介绍了一个**不干扰系统 rild 的基带 AT 命令直连通道**：字符设备 `/dev/appvcom11`（对应基带 modem0）。用它可以发 `AT` 命令查询基带真实状态（比如 `AT^SYSCFGEX?`、`AT+CREG?`、`AT^SYSINFOEX`），对调试基带问题很有用。相关脚本见 `tools/at_raw.sh`，用法见开发记录第十四节。

---

## 10. 致谢与许可证

- **LineageOS** 团队（系统基础）
- **hisi-oss** 团队（华为海思麒麟开源社区，`android_device_huawei_bln`、`android_device_huawei_hi6250-8-common`、`android_kernel_huawei_hi6250-8`、`proprietary_vendor_huawei_bln`、`android_device_hisi_sepolicy`、`android_hardware_hisi`、`android_hardware_huawei` 均来自该组织）
- AOSP（Android 开源项目）

**许可证**：

- 本仓库原创脚本、设备树修改与补丁：**Apache License 2.0**（见 `LICENSE`）。
- `tools/hwcam_patch/` 内核模块源码：`GPL-2.0`（内核模块标准许可证，`MODULE_LICENSE("GPL")`）。
- 内核二进制对应源码：本 ROM 内核直接编译自 **未修改的** `https://github.com/hisi-oss/android_kernel_huawei_hi6250-8`，commit `65e545cbaa11d132e243287b150146bc2a51c45e`（满足 GPL-2.0 源码公开要求）。
- `docs/` 下的开发日志与华为闭源固件/vendor 相关说明仅作技术交流参考；华为原厂 blob 版权归华为所有，仓库本身不分发 vendor 闭源 blob 仓库（由 `local_manifests/bln.xml` 从上游拉取）。
