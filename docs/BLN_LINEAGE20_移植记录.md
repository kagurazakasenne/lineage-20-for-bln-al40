# 华为 BLN-AL40 (荣耀 6X) 移植 LineageOS 20 全记录

> 最后更新：2026-12-08
> 设备：HUAWEI BLN-AL40 / Kirin 655 (hi6250) / 4GB RAM
> 目标：LineageOS 20 (Android 13)

---

## 一、环境

| 项目 | 说明 |
|---|---|
| 编译机 | Kali 虚拟机 `192.168.81.128`，用户 `kali`，源码在 `~/android/lineage-20` |
| 宿主机 | Windows，adb 在 `C:\Android\platform-tools-latest-windows\platform-tools\` |
| 源码分支 | `lineage-20`，设备树 `device/huawei/bln` + `device/huawei/hi6250-8-common` |
| 产物 | `out/target/product/bln/lineage-20.0-YYYYMMDD-UNOFFICIAL-bln.zip` |

### 两套通道

- **adb（TWRP）**：日常主力。TWRP 里是 root shell，可读写分区、装 zip、dd 镜像。
- **fastboot**：Windows 上驱动无数字签名装不上，**必须把手机 USB 直通给 Kali 虚拟机**用。
  Kali 里用 `/tmp/pt/platform-tools/fastboot`（Linux 版 platform-tools）。
  `fastboot flash kernel/ramdisk/system` 全部可用，`getvar`/`oem` 被华为 bootloader 屏蔽。

### 调试脚本 `vm.py`

Windows 侧 `C:\Android\vm.py`，通过 paramiko 在 Kali 里执行命令：
```
python vm.py 'command'          # 单条命令
python vm.py -f script.sh       # 上传并执行本地脚本
```

---

## 二、分区布局（实机）

| 分区 | 块设备 | 用途 |
|---|---|---|
| kernel | mmcblk0p3x | **独立 bootimg**，含内核 |
| ramdisk | | **独立 bootimg**，含 Android ramdisk |
| recovery_ramdisk | | TWRP（**绝对不能动**） |
| recovery_vendor | | TWRP 依赖的 vendor（**绝对不能动**） |
| system | | ext4，Android system |
| vendor | | ext4，含 `etc/fstab.hi6250` |
| odm | | ext4 |
| userdata | mmcblk0p56 | 26 GB |
| reserved2 | | 60 MB，**改造成 /metadata** |
| cache | mmcblk0p42 | 122 MB，日志采样落点 |

**关键约束**：本机没有 `metadata` / `preas` 分区；`fastboot` 在 Windows 不可用；
`recovery_*` 分区一旦刷坏就只能靠物理按键救，所以整个过程中一律跳过这两个分区。

---

## 三、编译侧改动

### 1. `jsonlib` 模块补全（编译期）

`frameworks/base/tools/protologtool` 的 Kotlin 代码 `import com.android.json.stream.JsonReader`，
但整个源码树里没有这个模块的定义。

**解决**：把 `frameworks/base/core/java/android/util/` 下 5 个类
（`JsonReader` / `JsonWriter` / `JsonScope` / `JsonToken` / `MalformedJsonException`）
连同 `com/android/internal/util/StringPool.java` 复制到
`device/huawei/bln/cts_stub/json/`，包名改成 `com.android.json.stream`，
用 `java_library_host` 编出 `jsonlib`。
（这套类和 AOSP 的 `com.android.json.stream` 本就是同一份代码，只是改了包名。）

脚本：`C:\Android\make_jsonlib.sh`

### 2. ProtoLog 配置不一致

`frameworks/base/data/etc/services.core.protolog.json` 与生成结果不符。
**解决**：直接用 `out/soong/.intermediates/.../services.core.protolog.json` 覆盖。

### 3. 分区尺寸必须 4096 对齐

`lpmake` 要求设备尺寸是 4096 整数倍，否则报错。

### 4. 从动态分区改回静态分区（**重要**）

最初用动态分区（retrofit super），TWRP 3.2.1 **不支持** `/dev/block/mapper`，
OTA 的 `update_dynamic_partitions` 能写元数据但镜像写不进 dm 设备。

**解决**：`device/huawei/bln/BoardConfig.mk` 与 `hi6250-8-common/common.mk`
去掉 `PRODUCT_USE_DYNAMIC_PARTITIONS`，改回静态分区。
同时清掉 `BOARD_*IMAGE_PARTITION_RESERVED_SIZE`（不能与 `*_PARTITION_SIZE` 并存）。

静态分区后 OTA 直接写物理分区，不依赖 dm，刷写稳定。

### 5. 内核加载地址（**致命**）

原厂 `kernel` 分区的 bootimg 头：
```
kernel_addr  = 0x00480000
ramdisk_addr = 0x08000000
second_addr  = 0x01300000
tags_addr    = 0x07e00000     基址 = 0
```
设备树里 `BOARD_KERNEL_BASE := 0x00480000` 导致整体多偏移 0x480000，
bootloader 加载后无法引导（卡在 "your device is booting now"）。

**解决**（`device/huawei/bln/BoardConfig.mk` 末尾）：
```makefile
BOARD_KERNEL_BASE := 0x00000000
BOARD_MKBOOTIMG_ARGS += --kernel_offset 0x00480000
BOARD_MKBOOTIMG_ARGS += --ramdisk_offset 0x08000000
BOARD_MKBOOTIMG_ARGS += --second_offset 0x01300000
```
改完后 bootimg 头与原厂逐字段一致，内核能正常起来。

---

## 四、设备端改动（不重编译，直接改分区）

> 这些改动在 TWRP 里用 `mount -t ext4 -o rw /dev/block/platform/hi_mci.0/by-name/<分区> /mnt/xxx` 完成。
> **注意**：`system` 是 system-as-root 布局，真实路径是 `/mnt/s/system/etc/...`，
> 根下的 `/etc` 是指向 `/system/etc` 的绝对符号链接。

### 1. `/metadata` 分区（Android 13 强制要求）

Android 13 的 `init.rc` 在 `post-fs` 阶段要 `mkdir /metadata/vold`、`/metadata/watchdog`。
本机没有 metadata 分区，`/metadata` 只是只读目录 → `mkdir: Read-only file system`。

**解决**：
1. 用 60 MB 的 `reserved2` 分区当 metadata：
   `make_ext4fs -L metadata -b 4096 /dev/block/platform/hi_mci.0/by-name/reserved2`
2. 在 `/vendor/etc/fstab.hi6250` 的 `odm` 行后插入：
```
/dev/block/platform/hi_mci.0/by-name/reserved2    /metadata    ext4    noatime,nosuid,nodev,discard    wait,check,formattable
```
备份在 `fstab.hi6250.bak`。

### 2. `ro.zygote` 属性缺失（**致命**）

`init.rc:12` 是 `import /system/etc/init/hw/init.${ro.zygote}.rc`，
但 build.prop 里**没有 `ro.zygote`** → import 解析成空文件名 → **zygote 服务从未被定义**，
init 走完 boot 阶段后无事可做。

**解决**：`/system/build.prop` 追加
```
ro.zygote=zygote64_32
```

### 3. `/data` 挂载失败（**最终根因，已解决**）

**症状链**：
```
[libfs_mgr]__mount(source=.../userdata,target=/data,type=f2fs)=-1: No such file or directory
→ /data 从未挂载（一直是空目录，连 lost+found 都没有）
→ init 里 mkdir /data/dalvik-cache 全部失败
→ zygote: Abort message: 'Error creating cache dir /data/dalvik-cache/arm64'
→ zygote 是 critical 服务，连崩 4 次 → init 重启整机
```

**误判过程**（记录下来避免重犯）：
- `mount` 返回的是 ENOENT 而不是 "bad filesystem"，看着像"路径不存在"
- 先后怀疑过：fstab 挂载选项（`noauto_da_alloc` 是 ext4 专有）、
  `keydirectory=` 目录缺失、挂载点 `/data` 不存在、f2fs 未编进内核（实测 `CONFIG_F2FS_FS=y`）
- 真正定位方法：**在 TWRP 里用最小参数手工挂载 + 抓内核消息**，看到：
```
F2FS-fs (mmcblk0p56): Failed to read root inode
```
  这才是真错误——f2fs **根 inode 损坏**。

**f2fs 为什么坏**：`mkfs.f2fs` 格式化后 TWRP 下读写往返正常，
但**重启一次就被写坏**（Android 启动过程中被破坏）。
怀疑是华为魔改的 f2fs 驱动（`CONFIG_F2FS_OVP_RESERVED`）或 Android 侧的 `fsck.f2fs`。

**最终解决：改用 ext4**（本机 system/vendor/odm/cache 全是 ext4，原厂 userdata 也是 ext4）
```sh
# TWRP 里
make_ext4fs -L data -b 4096 /dev/block/mmcblk0p56
```
`/vendor/etc/fstab.hi6250` 的 `/data` 行改为：
```
/dev/block/platform/hi_mci.0/by-name/userdata         /data                ext4     noatime,nosuid,nodev wait,check,latemount
```

**结果**：`/data` 挂载成功，init 建出 67 个目录，
`/data/dalvik-cache/arm64` 正常，zygote 开始 preload 类，**system_server 成功启动**。

### 4. 调试用 rc（`/system/etc/init/zzdebug.rc`）

```rc
service dbglog /system/bin/logcat -b all -f /cache/live.txt -r 2048 -n 2
    user root
    group root log
    class core
    disabled

service dbgsample /system/bin/sh /cache/collect.sh
    user root
    group root
    class core
    disabled
    oneshot

on post-fs-data
    start dbglog
    start dbgsample
```

`/cache/collect.sh`（每 2 秒一次全量 logcat + dmesg 尾部，落 `/cache/z_N.txt`）：
```sh
#!/system/bin/sh
i=0
while [ $i -lt 45 ]; do
  i=$((i+1))
  logcat -d -b all -t 1500 > /cache/z_$i.txt 2>&1
  dmesg | tail -60 > /cache/zk_$i.txt 2>&1
  sync
  sleep 2
done
```

**这是本项目最有效的调试手段**——Android 启动时 adbd 起不来、USB 完全不枚举，
`pstore` 又被 bootloader 每次清零，只能靠这套把日志写进 `/cache`，事后进 TWRP 读。

> 注意：`/cache` 是 ext4，TWRP 和 Android 都能读写，重启不丢。

---

## 五、已解决的阻塞点总表

| # | 症状 | 根因 | 修复 | 位置 |
|---|---|---|---|---|
| 1 | 编译失败 protologtool | 缺 `jsonlib` / `com.android.json.stream` | 复制 android.util JSON 类改包名 | 设备树 `cts_stub/json` |
| 2 | 编译失败 | protolog.json 不一致 | 覆盖为生成结果 | `frameworks/base/data/etc` |
| 3 | `lpmake` 报错 | 尺寸非 4096 倍数 | 尺寸对齐 | BoardConfig |
| 4 | OTA 写不进 system | 动态分区，TWRP 3.2.1 无 dm 支持 | 改回静态分区 | BoardConfig / common.mk |
| 5 | 卡 "booting now" | 内核加载地址多偏移 0x480000 | 基址 0 + 显式 offset | BoardConfig |
| 6 | `mkdir /metadata/vold: Read-only` | 无 metadata 分区 | `reserved2` 格式化为 ext4 挂 `/metadata` | fstab |
| 7 | zygote 从不启动 | `ro.zygote` 属性缺失 | build.prop 补 `ro.zygote=zygote64_32` | build.prop |
| 8 | `/data` 挂不上、zygote abort | **f2fs 根 inode 损坏** | 改用 ext4 | fstab + 格式化 |
| 9 | 开机动画闪几下就重启 | 上面 #8 的连锁反应 | 同 #8 | — |

### 已排除 / 已回退的猜测

- `odsign.verification.done=1` 预置 —— 回退（`odsign.verification.done` 实际是正常置位的）
- `ro.hw_timeout_multiplier=10` —— 回退（当时误判为看门狗超时）
- fstab `/data` 的 `noauto_da_alloc` —— ext4 专有参数，f2fs 会 EINVAL，已去掉

---

## 六、当前状态（2026-12-08 21:50）

**已达成**：
- 编译完全成功，OTA 可正常刷入，分区写入校验一致
- `/data` 挂载正常，init 完整跑完 `post-fs-data`
- zygote 正常 preload 类
- **system_server 成功进入**：`SystemServer: Entered the Android system server!`

**当前卡点**：
system_server 进入后约 0.3 秒，**设备硬复位**（无任何 panic/oops 输出，日志瞬间中断）。

已排除：
- 电池（100%、4.29V、USB 供电中）、温度 37°C
- system_server 崩溃（无 tombstone，`/data/tombstones` 里全是 `CameraDaemon`）
- 内核 panic（`dmesg` 无 panic/oops 记录）
- 干净的 init reboot（无 "Critical process" 记录，内核无 shutdown 输出）

指向：**外部硬复位**（TEE/TrustZone 看门狗、GPU/mali 故障、或硬件看门狗）。

待验证的假设与下一步：
1. 关闭开机动画 `debug.sf.nobootanimation=1` —— 排除 GPU/mali 复位
   （日志最后一条恰好是 `bootanim` 对 `/dev/mali0` 的 ioctl）
2. 检查 `vendor.keymaster-3-0` 反复失败（`TC_NS_OpenSession Failed ret is 14`）
   是否触发 TEE 看门狗
3. 提高采样频率到 0.5~1 秒，抓复位前最后时刻

---

## 七、刷写与恢复备忘

### 只刷内核 + ramdisk（最快，1~2 秒）
```sh
# Kali 里
export PATH=/tmp/pt/platform-tools:$PATH
fastboot flash kernel  ~/android/lineage-20/out/target/product/bln/boot.img
fastboot flash ramdisk ~/android/lineage-20/out/target/product/bln/boot_ramdisk.img
fastboot reboot
```

### 刷 system（74 秒，1.7 GB）
```sh
fastboot flash system /tmp/system_new.img
```

### 进 TWRP
长按电源 10 秒关机 → **音量上 + 电源** → 等主界面出现

### 恢复原厂
备份在 `C:\Android\backup\BLN-AL40_20261203_1925\`
（含 kernel / ramdisk / recovery_ramdisk / recovery_vendor / system 等原始镜像）

---

## 八、经验教训

1. **`mount()` 的 errno 不可靠**。ENOENT 不一定是"路径不存在"，
   f2fs 读不出根 inode 也返回 ENOENT。必须抓内核侧消息（`F2FS-fs ...: Failed to read root inode`）。
2. **不要在没有日志的情况下改配置**。本项目前期多次靠猜测改 build.prop / fstab，
   反而引入新变量。正确做法：先把日志采集编进镜像，拿到真实错误再改。
3. **Android 启动时 USB 不枚举 ≠ 卡死**。这个移植里 Android 侧 adbd/USB gadget 没配起来，
   设备可能正常在跑但完全看不见。可靠判据只有 `/cache` 里的日志。
4. **TWRP 3.2.1 太老**，不支持动态分区、不支持 `/dev/block/mapper`，
   `mount` 命令也不认 f2fs 的部分参数。能用静态分区就别用动态。
5. **`/data` 换文件系统必须同步改 fstab**，且 fstab 里不能残留另一种文件系统的专有挂载参数。
