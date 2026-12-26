# 荣耀畅玩 6X（BLN-AL40）LineageOS 20（Android 13）

🌐 [简体中文](README.md) | [English](README_EN.md) | [Русский](README_RU.md)

给华为 **BLN-AL40**（麒麟 655 / hi6250）做的非官方 LineageOS 20（Android 13）移植。可直接在 TWRP 刷入 Release 里的卡刷包，代码和脚本全部公开。

> ⚠️ **一句话结论：这个 ROM 能上电信 4G 流量、能拍照、能指纹解锁，但不能打电话、不能收发短信，联通卡基本没信号。**
> 适合当刷网页、聊微信、拍照的备用机，**别当主力通话手机**。

## 1. 风险与适用机型（刷前必读）

- **只给 BLN-AL40 刷。** BLN-AL10/TL00/TL10/AL20 和海外版 BLN-L21/L22/L24 均未测试，刷错可能变砖。实测机为 4GB+32GB、麒麟 655（代号 hi6250 / BERLIN）、中国电信 SIM 卡、**TWRP 3.2.1**。
- **前提：Bootloader（BL 锁）已解锁，且已装好 TWRP 3.2.1。** 华为早已关闭官方解锁通道；如果还是原厂锁着的 BL、进不去 TWRP，这个包帮不了你。其他版本 TWRP 未测试。
- **会清空全部个人数据**（照片、聊天记录、联系人、App），刷前务必备份到电脑。手机电量保持 **50% 以上**并接好数据线，刷机中断电/断线有变砖风险。
- **千万别手动动这几个分区**：`recovery_ramdisk`、`recovery_vendor`（TWRP 装在这，不是普通 recovery 分区）、`odm`（相机参数库依赖它）。刷机脚本本身**不会碰**它们，也不会碰存 IMEI 的 `oeminfo`/`modemnvm_*`。
- **安全妥协**：SELinux 为宽松模式（Permissive），电脑 `adb shell` 默认 root（别连不可信电脑）；没有谷歌 GMS（部分银行/支付类 App 可能报错）；没有内置 Magisk/App 可用的 `su`（装 Magisk 未测试，谨慎）。非官方包，无在线升级。
- **诚实说明（测试状态）**：包内相机、指纹/密码锁屏、电信流量、开机自动化、去“设备内部出现问题”弹窗等**每一项修复都在真机上单独验证过**；但合成最终 zip 时手机不在作者手边，**最终合成包尚未整包实刷验证**。镜像内容和配置已逐项核对，TWRP 保持原样，出问题可按第 6 节恢复。

## 2. 能用与不能用

| 能用（已实测） | 不能用 |
|---|---|
| 正常进系统、不自动重启（靠内置开机脚本） | **打电话、接电话**（缺 VoLTE/IMS，拨号立即失败，别人也打不进来） |
| **电信 4G 流量上网**（开机后需等约 3 分钟） | **发短信、收短信** |
| 后摄全分辨率 3968×2976 拍照、闪光灯；前摄正常 | **联通 SIM 卡**（基本无信号，2G 也被拒绝注册，**不要用联通卡测流量**） |
| **指纹解锁**、锁屏密码（新刷默认无密码） | 双卡同时 4G（副卡硬件仅 2G/3G，只有默认上网卡能上 4G） |
| 触屏、显示、重力感应、USB ADB（root） | 双卡 4G 通话回落（CDMA 已退网/固件不支持）；谷歌服务/在线升级 |

不能打电话时，联网后可用微信语音、QQ 语音等网络通话替代。**紧急呼救请用别的电话，别指望这台机器。**

## 3. 已知 Bug 和解决办法

| 现象 | 原因 / 说明 | 怎么办 |
|---|---|---|
| **刚开机约 3 分钟没流量** | 这是**故意的保护**：基带在开机后 0～64 秒内连上网，约 63～66 秒会崩死。内置脚本自动开飞行模式，第 80 秒再关飞行并拉起数据 | **等满 3 分钟就好，期间别手动关飞行模式**（提前关可能正好撞崩基带，只能重启） |
| 信号格显示 0 格，或 LTE 图标带感叹号，但流量能用 | 华为私有 RIL 信号参数原生框架接不住；感叹号与网络探测有关 | **别看格数，直接开网页/App 试**，能打开就是正常的 |
| 偶尔拿到 `100.x.x.x` 开头的 IP，完全没网 | 基带数据转发偶发停摆（`10.x.x.x` 一般正常） | **重启手机**，多试一两次，未彻底根治 |
| 相机黑屏、打不开或提示相机故障 | 相机守护进程 `CameraDaemon` 崩了不会自动跟着重启 | **重启手机**恢复。开机时系统已按正确顺序启动相机服务，**不要手动强杀相机服务**，新相机特效（如高帧率）部分不支持 |
| 新刷完出现两条“安全中心”通知（SELinux 非强制、公钥签名） | 内容都是真的（Permissive + AOSP 测试密钥），**不影响使用** | **长按通知 → 齿轮图标 → 关掉 `Trust alerts` 通知渠道**，以后永久不显示 |
| 热点、USB 共享网络、蓝牙耳机听歌、NFC、深度睡眠续航、第三方 GApps | 没做系统测试 | 不保证好用；GApps（Android 13 ARM64）可自行刷入测试，可能影响开机 |

## 4. 刷机包做什么、隐私如何

- **包内内容**：`images/` 下的 `kernel / ramdisk / system / vendor` 四个 `.img.gz` 镜像，加 TWRP 安装脚本 `META-INF/com/google/android/update-binary`（纯文本 shell，可解压逐行查看）。
- **自动写入与格式化**：写入上述 4 个分区；把 `userdata`（`/data`）和 `reserved2`（挂为 `/metadata`）格式化为 **ext4**，并格式化 `cache`。
  - *为什么用 ext4？* 华为的 f2fs 驱动在本 ROM 上重启后会写坏 `/data` 根目录导致无限重启，ext4 实测稳定。
- **隐私与脱敏**：`system`/`vendor` 由编译暂存目录全新打包（不克隆手机数据分区），不含作者个人数据；`kernel`/`ramdisk` 用真机验证过的启动分区镜像（已扫描确认无 IMEI/序列号）。镜像不写死任何 IMEI、MAC 或序列号，`oeminfo` 等分区不被触碰，**你手机的 IMEI 还是自己的**。开发日志里的 IMEI/手机号/PIN 已打码。
- **联网说明**：开机脚本放开网络时会 `curl https://www.baidu.com/` 测一次通断，结果只写入本地日志 `/data/local/tmp/bln_radio.log`，不上传任何数据。

## 5. 刷机教程（照着一步步做）

**准备**：BLN-AL40 一台（电量 ≥ 50%）、正常 USB 数据线、已解锁 BL 且有 TWRP 3.2.1、电脑装好 `adb`（Google 官方 platform-tools）。全程约 30～60 分钟。

1. **确认型号、会进 TWRP**
   手机正常开机连电脑执行，**必须显示 `BLN-AL40`**：
   ```bash
   adb shell getprop ro.product.model
   ```
   进 TWRP 方法：关机后同时按住 **音量上键 + 电源键**，看到 TWRP 界面再松手。进不去就先停手装好 TWRP。

2. **备份**
   把照片等个人文件拷到电脑；再在 TWRP 里点 `Backup`，勾选 `System`、`Vendor`、`Data` 以及列表里有的 `kernel` / `ramdisk` 做一次备份。

3. **下载并核对 SHA256**
   在仓库顶部 **Releases** 下载 `.zip` 和 `.zip.sha256` 到同一文件夹，核对下载没坏：
   - Windows PowerShell：`Get-FileHash .\LineageOS-20.0-xxxx.zip -Algorithm SHA256`（结果与 `.zip.sha256` 里的值对比，必须一致）
   - Linux / macOS：`sha256sum -c LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip.sha256`

4. **把刷机包推进手机**
   手机进 TWRP 连电脑，在电脑上执行（或直接用读卡器/文件管理器拷进 SD 卡/内置存储）：
   ```bash
   adb push LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip /sdcard/
   ```

5. **清理并刷入**
   - 在 TWRP 主界面点 **`Wipe`**，只勾选 `Data`（以及有的 `Dalvik / ART Cache`、`Cache`），滑动确认。**不要去 Advanced Wipe 勾 `System`/`Vendor`/`odm`/`recovery`**（安装脚本自己会格式化 `/data` 和 `/metadata`）。
   - 回主界面点 **`Install`**，选中 zip 滑动刷入（签名校验提示不用管）。**约 5～15 分钟**，中途画面几分钟不动是正常的，**别断电、别拔线**。
   - 提示完成后点 **`Reboot System`**。若 TWRP 问是否安装 TWRP App，**选不安装**。

6. **第一次开机（耐心等）**
   - 首次开机在 Logo/开机动画卡 **10～20 分钟**属正常（在优化应用），**千万别强制关机**。
   - 进桌面后**先等满 3 分钟**让上网脚本自动跑完（它会自己开关飞行模式和移动数据）。若 SIM 卡要求输入 PIN 码（卡本身的密码，不是锁屏密码），正常输入即可，不知道问运营商（连续输错 3 次会锁卡要 PUK 码，别乱试）。

<details>
<summary><b>备选刷法：手动用 SD 卡 dd 写镜像（卡刷脚本失败时才用，熟悉命令行者）</b></summary>

解压 zip 里 `images/*.img.gz` 得到 4 个原始 `.img` 文件放到 FAT32/exFAT microSD 根目录，在 TWRP 终端（高级 → 终端）执行（SD 卡路径一般是 `/external_sd`）：

```sh
BY=/dev/block/platform/hi_mci.0/by-name
dd if=/external_sd/kernel.img  of=$BY/kernel  bs=4M
dd if=/external_sd/ramdisk.img of=$BY/ramdisk bs=4M
dd if=/external_sd/system.img  of=$BY/system  bs=4M
dd if=/external_sd/vendor.img  of=$BY/vendor  bs=4M
make_ext4fs -L data $BY/userdata
make_ext4fs -L metadata $BY/reserved2
sync
```
（没有 `make_ext4fs` 就改用 `mke2fs -F -t ext4 -b 4096 分区路径`。）
</details>

## 6. 出问题怎么办

- **卡 Logo 超 25 分钟 / 一直重启**：进 TWRP → `Wipe` → `Advanced Wipe` → 选 `Data` → `Repair or Change File System`，确认文件系统是 **ext4**（不是就改成 ext4）。确认 `odm` 没被擦、`recovery_ramdisk`/`recovery_vendor` 没被覆盖。
- **开机 3 分钟后还没网**：看自动化脚本日志 `adb shell cat /data/local/tmp/bln_radio.log`。正常应有 `ARM done` 和结尾的 `REL done ... ip=10.x.x.x http=200`（`204` 也算通）。没有 IP 或拿到 `100.x` 地址就重启再试。
- **一直“无 SIM 卡”**：关机重新插拔卡托插紧再开机，等满 3 分钟。
- **刷坏了回退**：只要 TWRP 还在（大概率在），进 TWRP `Restore` 恢复刷机前的备份即可。想回原厂 EMUI 8，需刷**对应 BLN-AL40** 的华为官方固件，千万别混刷别的型号。

## 7. 截图

| 正常进系统、无报错弹窗 | 长按关闭“安全中心”通知后的锁屏 |
|---|---|
| ![正常开机](screenshots/boot_no_error_dialog.png) | ![锁屏](screenshots/lockscreen_clean.png) |

*左图拍摄时还没关安全中心通知（所以能看到那两条提示）；右图是手动关闭后的效果。*

## 8. 源码、编译与致谢

- 仓库包含：`device/huawei/bln`（改好的设备树）、`patches/`（上游补丁）、`local_manifests/bln.xml`（依赖清单）、`tools/`（staging 补丁、打包、TWRP 安装和相机补丁源码）、`docs/`（详细中文调试记录）。
- **想自己编译 ROM？** 完整编译步骤、补丁对应表和相机内核模块说明都在 [BUILDING.md](BUILDING.md)（普通用户不用看，直接刷 Release 的 zip）。
- **致谢**：LineageOS 团队、hisi-oss 开源社区（设备树、内核与 vendor 来源）、AOSP。
- **许可证**：本仓库原创脚本/补丁为 [Apache-2.0](LICENSE)；`tools/hwcam_patch/` 内核模块为 GPL-2.0；内核源码来自未修改的 [hisi-oss 内核仓库](https://github.com/hisi-oss/android_kernel_huawei_hi6250-8)（commit `65e545c`）。闭源 vendor blob 由上游仓库拉取，本仓库不分发。
