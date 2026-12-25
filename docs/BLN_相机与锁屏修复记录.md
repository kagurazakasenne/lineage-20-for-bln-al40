# BLN-AL40 (hi6250 / BERLIN) — 相机与锁屏修复记录

> 设备：华为 BLN-AL40，LineageOS 20 (Android 13)，内核 4.4.23
> 连接方式：root adb
> 记录时间：2026-12-10
> 状态：**相机、锁屏密码、指纹均已修复，且重启后依然生效**

---

## 0. 当前锁屏凭据

| 项 | 值 |
|---|---|
| 锁屏 PIN | `<已脱敏>` |

验证命令：

```bash
adb shell locksettings verify --old <PIN>
# → Lock credential verified successfully
```

> 该 PIN 是排查过程中用 `locksettings set-pin <PIN>` 写入的，可在「设置 → 安全 → 屏幕锁定」里自行修改。

---

## 1. 锁屏密码 / 指纹

### 1.1 根因

不是"设置功能坏了"，是**密钥层整体不可用**：

1. 早前把 keymaster 从 3.0 换成了 4.0 软实现（`android.hardware.keymaster@4.0-service` + `libpuresoftkeymasterdevice`），原 `@3.0-service.rc` 被改名成 `.bak`。
2. 该软实现存在 **CFI 违规**：tombstone 显示 `__cfi_slowpath` SEGV，栈顶为 `KeymasterEnforcement::AuthorizeBegin`（`libkeymaster_portable.so`）。进程直接 SIGSEGV → keystore2 收到 `DEAD_OBJECT` → `Failed to decrypt blob`。
3. 旧 SP blob 是 KM3 时代创建的，KM4 启动时要 upgrade 它，正好撞在崩溃点上。

### 1.2 修复动作

| # | 操作 | 目标路径 |
|---|---|---|
| 1 | 恢复真实 TEE 的 KM3 服务 | `/vendor/etc/init/android.hardware.keymaster@3.0-service.rc` |
| 2 | 停用 KM4 的 rc（移出 init 扫描目录） | `/vendor/etc/init-disabled/android.hardware.keymaster@4.0-service.rc.bak` |
| 3 | rc 里 `user nobody` → `user system`，`group system drmrpc log` | 同上 |
| 4 | vintf 声明 4.0 → 3.0 | `/vendor/etc/vintf/manifest.xml` 第 146~149 行 |
| 5 | 清除陈旧 SP blob 与锁屏数据库 | `/data/system_de/0/spblob`、`/data/system/locksettings.db`、`/data/system/gatekeeper/gatekeeper.password.key`、`gatekeeper.pattern.key` |

修复后 KM3 的 rc 实际内容：

```
service vendor.keymaster-3-0 /vendor/bin/hw/android.hardware.keymaster@3.0-service
    interface android.hardware.keymaster@3.0::IKeymasterDevice default
    class early_hal
    user system
    group system drmrpc log
```

### 1.3 顺带发现的隐藏坑（已回退，仅记录）

`kernel/huawei/hi6250-8/drivers/hisi/tzdriver/tc_client_driver.c` 的 `check_teecd_access()` 用
`SHA256(进程名 + 可执行文件路径 + uid)` 比对内核里**硬编码**的 `ca_hash` / `system_ca_hash`。

计算结果：`system_ca_hash` 对应的是 **`/system/bin/system_teecd`**，而设备树把它装到了 `/vendor/bin/system_teecd` —— 路径一变哈希就对不上，TEE 直接拒绝。

> 尝试过把 `system_teecd` 挪回 `/system/bin` 并改 `init.tee.rc`，**未解决问题且已完全回退**。
> `init.tee.rc` 现已恢复原始内容（`/vendor/bin/system_teecd`，无额外 seclabel），`/system/bin/system_teecd` 为残留副本，未被引用，可删。

### 1.4 验证结果

```
locksettings verify --old <PIN>   → Lock credential verified successfully
init.svc.vendor.keymaster-3-0    → running
dumpsys fingerprint              → Fingerprint21 正常，HAL deaths: 0
```

---

## 2. 相机

### 2.1 问题链条（四层，逐层解决）

**第 1 层：provider service 从来没被编译过**

设备树声明了 `ICameraProvider/legacy/0`，但 `PRODUCT_PACKAGES` 只加了 `@2.4-impl`（库），没加 service 本体。
`out/target/product/bln/vendor/bin/hw/` 里确实什么都没有。

→ 已编译并部署 `android.hardware.camera.provider@2.4-service_64`。
**必须是 `_64` 版本**，因为 `camera.hi6250.so` 是 AArch64，32 位进程加载不了它。

**第 2 层：`huawei,binderized=1` 是 bootloader 运行时注入的**

驱动里 `is_binderized` 由 `of_property_read_u32(np, "huawei,binderized", ...)` 在 cfgdev probe 时读入。

排查结论（重要，避免重复劳动）：

| 来源 | 是否含该属性 |
|---|---|
| `/dev/block/mmcblk0p34`（dts 分区，3 个 DTB） | ❌ 节点 `/huawei,camcfgdev` 只有 `compatible` + `status` |
| `/dev/block/mmcblk0p35`（dto 分区） | ❌ 全零，0 个 FDT |
| `kernel` 分区（解压后） | ❌ 0 个 FDT |
| `ramdisk` 分区 | ❌ 无 |

→ **改分区这条路无效**，属性由 bootloader 在启动时合成。

**第 3 层：`binderized=1` 时驱动跳过两处关键赋值**

`drivers/media/huawei/camera/hwcam_usrdev.c`：

```c
// ① hwcam_user_create_instance()  —— 约 107 行
if (!hw_is_binderized()) {
    user->vb2q.ops     = &s_qops_hwcam_vbuf;
    user->vb2q.mem_ops = &s_mops_hwcam_vbuf;
}
...
if (vb2_queue_init(&user->vb2q)) {   // ops 为空 → 返回 -EINVAL
```

```c
// ② hwcam_dev_create()  —— 约 1255 行
if (!hw_is_binderized()) {
    vdev->ioctl_ops = &s_iops_hwcam_dev;   // 不设 → 所有 ioctl 返回 -ENOTTY
}
```

表现：
- `failed to initialize v4l2 buffer queue` → open 直接失败
- `queryCapibility:ioctl VIDIOC_QUERYCAP failed` / `HWCAM_V4L2_IOCTL_MOUNT_BUF failed`
- `Camera3Module: getCameraCount: camera count:0`

**第 4 层：video 节点在启动时就建好了**

`hwsensor.c:404 → hwcam_dev_create()`，sensor 在启动阶段就 probe 完（`v4l-subdev2..7` 与 `video1..6` 开机即存在）。
所以 `ioctl_ops` 只能**事后补**，无法靠改 DT 让 probe 重跑。

### 2.2 修复方案：内核模块 `hwcam_patch.ko`

做两件事：

1. `kallsyms_lookup_name("is_binderized")` 写 `0`
2. `class_for_each_device(video_class, ...)` 遍历所有 video 设备，用 `to_video_device()` 取回 `struct video_device`，给名字为 `hwcam-userdev` 的节点补 `ioctl_ops = s_iops_hwcam_dev`

加载后的 dmesg：

```
hwcam_patch: is_binderized=1 -> 0
hwcam_patch: video1 name=hwcam-userdev ioctl_ops set
... (video2~video6 同)
hwcam_patch: patched 6 video devices
```

源码构建脚本：`C:\Android\build_hwcam_patch2.sh`
产物：`C:\Android\hwcam_patch2.ko`

### 2.3 另外补齐的缺失依赖

| 缺什么 | 处理 |
|---|---|
| CameraDaemon 只认 `/vendor/lib64/hwcam/`，但 ddt 库在 `/odm/lib64/hwcam/` | 全部 23 个 `.so` 复制到 `/vendor/lib64/hwcam/` |
| 设备上只有 `perfgenius@2.0`，而 `hwcam.hi6250.m.BERLIN.so` 要 `@1.0` | 补 `vendor.huawei.hardware.perfgenius@1.0.so`（64 位 + 32 位） |
| `CameraDaemon` 参数为空 | 服务定义里 `${ro.vendor.camera.platform_name}` 是空的，硬编码成 `BERLIN` |

### 2.4 开机自启

新增 `/vendor/etc/init/hwcam_patch.rc`：

```
# hwcam patch: force non-binderized hwcam + patch v4l2 ioctl_ops
on post-fs-data
    insmod /vendor/lib/modules/hwcam_patch.ko
    start CameraDaemon
```

`CameraDaemon` 的服务定义本来就存在于 `/vendor/etc/init/hw/init.hi6250.rc:816`，但是 `disabled` 且参数为空：

```diff
- service CameraDaemon /vendor/bin/CameraDaemon hi6250 ${ro.vendor.camera.platform_name}
+ service CameraDaemon /vendor/bin/CameraDaemon hi6250 BERLIN
      class main
      user media
      group audio camera inet net_bt net_bt_admin net_bw_acct drmrpc mediadrm system
      disabled
```

放在 `on post-fs-data` 启动，天然早于 `class hal`（provider 在 `on boot` 才启动），顺序正确。

### 2.5 关键坑（务必注意）

1. **CameraDaemon 必须先干净启动，provider 后启动。**
   顺序反了会报 `failed to install pipeline`，只有 video1/2 能挂上 pipeline，相机数变 0。
2. **中途不要单独 `setprop ctl.restart cameraserver`。**
   会把已枚举好的相机清成 0，而且之后只重启 provider 也救不回来 —— 要重启就 CameraDaemon + provider 一起重启。
3. `hwcam_dev_vo_open` 的 `%pK` 打印恒为 `0x0`（kptr_restrict），不能靠 instance 指针区分节点。
4. `imx386_config cfgtype(10/11) is error` 是**无害噪声**，修复前后都存在，不影响功能。

### 2.6 验证结果

```
dumpsys media.camera
  Number of camera devices: 2
  Device 0 → 后置，13MP（3968×2976），带闪光，Facing: Back，Orientation: 90
  Device 1 → 前置，无闪光，Facing: Front，Orientation: 270
```

实测：
- 前后摄像头预览均正常出图
- 拍照输出 2976×3968 全分辨率，对焦清晰、曝光正常
- 前后切换正常

---

## 3. 改动文件总清单

### 3.1 新增

| 路径 | 说明 | SELinux |
|---|---|---|
| `/vendor/lib/modules/hwcam_patch.ko` | 内核模块（227576 B） | `vendor_file` |
| `/vendor/etc/init/hwcam_patch.rc` | 开机自启脚本 | `vendor_configs_file` |
| `/vendor/bin/hw/android.hardware.camera.provider@2.4-service_64` | 相机 provider service | `hal_camera_default_exec` |
| `/vendor/etc/init/android.hardware.camera.provider@2.4-service_64.rc` | 对应 rc | `vendor_configs_file` |
| `/vendor/lib64/vendor.huawei.hardware.perfgenius@1.0.so` | 补缺失依赖 | — |
| `/vendor/lib/vendor.huawei.hardware.perfgenius@1.0.so` | 32 位同名 | — |
| `/vendor/lib64/hwcam/*.so`（23 个） | 从 `/odm/lib64/hwcam/` 复制 | — |
| `/vendor/etc/init-disabled/` | 存放停用的 rc | — |

### 3.2 修改

| 路径 | 改动 |
|---|---|
| `/vendor/etc/init/hw/init.hi6250.rc` | 第 816 行 CameraDaemon 参数硬编码 `BERLIN` |
| `/vendor/etc/init/android.hardware.keymaster@3.0-service.rc` | `user nobody` → `user system`，`group system drmrpc log` |
| `/vendor/etc/vintf/manifest.xml` | keymaster `4.0` → `3.0`（第 146~149 行） |

### 3.3 备份

| 备份文件 | 原始文件 |
|---|---|
| `/vendor/etc/init/hw/init.hi6250.rc.bak` | `init.hi6250.rc` |
| `/vendor/etc/init/hw/init.tee.rc.bak` | `init.tee.rc`（已回退，内容与现文件一致） |
| `/vendor/etc/vintf/manifest.xml.bak` | `manifest.xml` |
| `/vendor/etc/init-disabled/android.hardware.keymaster@4.0-service.rc.bak` | 原 KM4 的 rc |

### 3.4 已回退 / 可清理

- `/system/bin/system_teecd` —— 排查 TEE 哈希时拷过去的副本，未被任何 rc 引用，可删。
- `/data/local/tmp/hwcam_patch.ko`、`/data/local/tmp/hp2.ko`、`/data/local/tmp/camprov64` —— 临时文件，可删。
- `/system/bin/keystore_cli_v2`（若存在）—— 调试工具，可删。

---

## 4. 主机侧留存文件（C:\Android）

| 文件 | 用途 |
|---|---|
| `build_hwcam_patch2.sh` | 编译 `hwcam_patch.ko` 的脚本（在 Kali 虚拟机里跑） |
| `build_hwcam_patch.sh` | 旧版（只改 `is_binderized`，不补 `ioctl_ops`，已弃用） |
| `build_camprov.sh` | 编译相机 provider service |
| `hwcam_patch2.ko` | 已部署的模块产物 |
| `vm.py` | 在 Kali 虚拟机上执行命令 |
| `vmget_push.sh` | 从虚拟机取文件并推到设备 |
| `dtbscan.py` / `finddtb.py` | DTB 解析工具（用于确认 `binderized` 不在分区里） |
| `shrink.py` | 经虚拟机缩放图片（本机无 PIL/ImageMagick） |
| `backup/BLN-AL40_20261203_1925/` | 原厂分区备份（kernel / system / odm 等） |

---

## 5. 复现步骤

### 5.1 重编内核模块

```bash
# 在 Kali 虚拟机 ~/android/lineage-20 环境
cd C:/Android && python vm.py -f build_hwcam_patch2.sh
# 产物 /tmp/hp2/hwcam_patch.ko → base64 导出为 hwcam_patch2.ko
```

### 5.2 部署

```bash
adb root
adb shell "mount -o rw,remount /vendor"
adb push hwcam_patch2.ko /data/local/tmp/hp2.ko
adb shell "mkdir -p /vendor/lib/modules && cp /data/local/tmp/hp2.ko /vendor/lib/modules/hwcam_patch.ko"
adb shell "chmod 644 /vendor/lib/modules/hwcam_patch.ko; chown root:root /vendor/lib/modules/hwcam_patch.ko"
adb shell "chcon u:object_r:vendor_file:s0 /vendor/lib/modules/hwcam_patch.ko"
adb push hwcam_patch.rc /data/local/tmp/
adb shell "cp /data/local/tmp/hwcam_patch.rc /vendor/etc/init/hwcam_patch.rc"
adb shell "chmod 644 /vendor/etc/init/hwcam_patch.rc; chcon u:object_r:vendor_configs_file:s0 /vendor/etc/init/hwcam_patch.rc"
adb reboot
```

### 5.3 手动救急（不改配置，临时恢复相机）

```bash
adb root
adb shell "setprop ctl.stop vendor.camera-provider-2-4"
adb shell "killall CameraDaemon"
adb shell "setsid /vendor/bin/CameraDaemon hi6250 BERLIN >/data/local/tmp/cd.log 2>&1 </dev/null &"
sleep 6
adb shell "setprop ctl.start vendor.camera-provider-2-4"
sleep 10
adb shell "dumpsys media.camera | head -8"    # 应显示 2 devices
```

---

## 6. 验证清单

```bash
# 相机
adb shell "dumpsys media.camera | head -8"          # 2 devices
adb shell "getprop init.svc.vendor.camera-provider-2-4"   # running
adb shell "ps -A -o PID,NAME | grep CameraDaemon"         # 有进程
adb shell "lsmod | grep hwcam"                            # hwcam_patch 已加载

# 锁屏 / 指纹
adb shell "locksettings verify --old <PIN>"                # verified successfully
adb shell "getprop init.svc.vendor.keymaster-3-0"         # running
adb shell "dumpsys fingerprint | grep 'HAL deaths'"       # 0
```

---

## 7. 已知遗留问题

1. **CameraDaemon 崩溃后相机不可用，且 provider 不会自动跟着重启。**
   目前只能重启设备恢复。若要做联动，可加：
   ```
   on property:init.svc.CameraDaemon=restarting
       restart vendor.camera-provider-2-4
   ```
   但存在重启循环风险，需谨慎。
2. **SIM 卡 / 关飞行模式重启问题** —— 本次未处理，见 `BLN_SIM_问题记录.md`。
3. 相机 HAL 为 EMUI 8 时代的原厂实现，部分 Android 13 新特性（如更高帧率、部分 CameraX 扩展）可能不可用。

---

## 8. 回滚方法

```bash
adb root
adb shell "mount -o rw,remount /vendor"

# 相机回滚
adb shell "rm -f /vendor/etc/init/hwcam_patch.rc /vendor/lib/modules/hwcam_patch.ko"
adb shell "cp /vendor/etc/init/hw/init.hi6250.rc.bak /vendor/etc/init/hw/init.hi6250.rc"
# 如还要恢复"无相机"状态，再删 provider：
adb shell "rm -f /vendor/bin/hw/android.hardware.camera.provider@2.4-service_64"
adb shell "rm -f /vendor/etc/init/android.hardware.camera.provider@2.4-service_64.rc"

# keymaster 回滚（不建议，会导致锁屏失效）
adb shell "cp /vendor/etc/vintf/manifest.xml.bak /vendor/etc/vintf/manifest.xml"

adb reboot
```
