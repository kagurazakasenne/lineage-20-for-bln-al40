# 自行编译说明 / Building from Source

[返回中文 README](README.md) | [Back to English README](README_EN.md) | [Вернуться к README на русском](README_RU.md)

> **English TL;DR**: Linux host, 16 GB+ RAM (**≥16 GB swap actually mounted** — `soong_build` peaks around 19 GB RAM and gets OOM-killed otherwise). Use **`lunch lineage_bln-userdebug`** (never switch lunch variants after patching staging — switching triggers `installclean` and wipes staging). Sync `lineage-20` with `local_manifests/bln.xml`, overwrite `device/huawei/bln` with this repo's copy, apply the patches listed below, build with `mka bacon`, extract `perfgenius@1.0` libs from stock `vendor.img`, run `apply_staging_patches.py`, then `make snod vnod` and `package_flash_zip.py`. Exact commands are in the code blocks below.

普通用户不需要看这份文档，直接下载 Release 里的 zip 即可。以下内容面向想自己改代码、编 ROM 的开发者。

## 1. 仓库目录说明

| 路径 | 内容 |
|---|---|
| `device/huawei/bln/` | 已改好的完整设备树（静态分区、`BoardConfig.mk`/`device.mk` 修改、`cts_stub` 等） |
| `local_manifests/bln.xml` | 上游依赖仓库清单（全部来自 `hisi-oss`，分支 `lineage-20`） |
| `patches/` | 各上游仓库补丁（对应关系见第 2 节） |
| `tools/apply_staging_patches.py` | 编译完成后、打包镜像前，把真机验证的改动打进 `system`/`vendor` staging 暂存目录 |
| `tools/bln_files/` | 上面脚本用到的文件（`bln_radio` 开机脚本、裁剪后的 VINTF 矩阵 3–7、vendor manifest、`hwcam_patch.ko` 等） |
| `tools/hwcam_patch/` | 相机内核补丁模块 **C 源码**（`hwcam_patch.c`，约 80 行）与编译脚本 |
| `tools/package_flash_zip.py`、`tools/update-binary` | 生成 TWRP 卡刷 zip 及其内部安装脚本 |
| `tools/extract_perfgenius.py` | 从原厂 `vendor.img` 用 `debugfs` 提取相机所需的 `perfgenius@1.0` 库 |
| `docs/` | 五篇详细中文开发调试记录（移植、相机/锁屏、SIM/信号/流量全过程） |
| `tools/at_raw.sh` | 通过 `/dev/appvcom11` 直接给基带发 AT 命令的调试小工具（用法见 `docs/BLN_SIM信号修复记录.md` 第十四节） |

## 2. 补丁对应的上游仓库

上游设备相关仓库均来自 GitHub `hisi-oss` 组织（`lineage-20` 分支）和 LineageOS 官方组织，基线 commit 见 `docs/base_commits.txt`。

| 补丁 / 目录 | 目标路径（repo 项目） | 作用 |
|---|---|---|
| `device/huawei/bln/`（直接覆盖） | `device/huawei/bln` | 静态分区、去 super、内核加载地址、`jsonlib` 桩模块（`BoardConfig.mk` 与 `device.mk` 已含全部改动，**不要再单独打 `device_huawei_bln.patch`**） |
| `patches/device_huawei_hi6250-8-common.patch` | `device/huawei/hi6250-8-common` | 静态 fstab（物理 by-name 挂载、`/data` ext4、`/metadata` 挂 `reserved2`）、去 `super_partition` 参数、关动态分区、`CameraDaemon BERLIN`、加 64 位相机 provider |
| `patches/telephony_provider_siminfo.patch` | `packages/providers/TelephonyProvider` | 防止开机 `subId=-1` 的 siminfo 更新抛异常导致电话进程无限崩溃 |
| `patches/frameworks_base_protolog.patch` | `frameworks/base` | `services.core.protolog.json` 与实际生成结果对齐 |
| `patches/android_system_vold_rc.patch` | `system/vold` | `vold.rc` 去掉 `reboot_on_failure`，vold 重启不再重启整机 |
| `patches/vendor_apn_cn_ctnet.patch` | `vendor/apn` | 默认电信 `ctnet` APN 去掉 3G PAP 账号密码（否则 LTE 有 IP 没流量） |

## 3. 从零编译步骤

**环境要求**：Linux 主机，建议内存 16 GB+，**并且必须实际挂载 ≥16 GB swap**（`swapon --show` 确认已挂载，不是只在磁盘上有个 swap 文件！`soong_build` 分析阶段峰值内存接近 19 GB，没有足够 swap 会被 OOM Kill，日志只显示 `Killed`）。

```bash
# 1) 初始化 LineageOS 20 源码并放入本地清单
repo init -u https://github.com/LineageOS/android.git -b lineage-20
mkdir -p .repo/local_manifests
cp <本仓库路径>/local_manifests/bln.xml .repo/local_manifests/
repo sync -c -j8 --no-tags

# 2) 用本仓库改好的设备树覆盖上游 device/huawei/bln
rm -rf device/huawei/bln
cp -r <本仓库路径>/device/huawei/bln device/huawei/bln

# 3) 打上游补丁（patch -p1 -d 指定目标目录）
R=<本仓库路径>
patch -p1 -d device/huawei/hi6250-8-common < $R/patches/device_huawei_hi6250-8-common.patch
patch -p1 -d packages/providers/TelephonyProvider < $R/patches/telephony_provider_siminfo.patch
patch -p1 -d frameworks/base < $R/patches/frameworks_base_protolog.patch
patch -p1 -d system/vold < $R/patches/android_system_vold_rc.patch
patch -p1 -d vendor/apn < $R/patches/vendor_apn_cn_ctnet.patch

# 4) 编译（真机验证变体为 userdebug）
source build/envsetup.sh
lunch lineage_bln-userdebug
mka bacon -j4

# 5) 从任意 BLN-AL40 原厂 stock vendor.img 提取 perfgenius@1.0 库
python3 $R/tools/extract_perfgenius.py /path/to/stock_vendor.img /tmp/pf1

# 6) 把真机验证的修改打进 staging 暂存目录
python3 $R/tools/apply_staging_patches.py \
    --product-out out/target/product/bln \
    --stock-libs-dir /tmp/pf1

# 7) 只重打包镜像（不重新安装模块，保留 staging 修改）
# 重要：打完补丁后千万不要改变 lunch 变体（如 userdebug 换成 eng），否则 make 会触发 installclean 清空 staging 补丁！
make snod vnod -j4

# 8) 打包 TWRP 卡刷 zip
python3 $R/tools/package_flash_zip.py \
    --product-out out/target/product/bln \
    --kernel-img out/target/product/bln/boot.img \
    --ramdisk-img out/target/product/bln/boot_ramdisk.img \
    --out LineageOS-20.0-bln-al40-flashable.zip
```

说明：
- `mka bacon` 若报缺失 cts 模块，设备树里已加 `BUILD_BROKEN_MISSING_REQUIRED_MODULES := true` 和 `cts_stub`。
- 上面 `package_flash_zip.py` 默认用刚编译出的 `boot.img` / `boot_ramdisk.img`；官方 Release 包则用真机实测通过的分区原始镜像，也可用 `--kernel-img` / `--ramdisk-img` 指定。

## 4. 相机内核补丁模块（`hwcam_patch.ko`）原理

bootloader 给设备树注入了 `huawei,binderized=1`，而本 ROM 用的是非 binderized 相机 HAL，驱动因此跳过 `vb2q.ops` 和 `ioctl_ops` 赋值，导致相机 ioctl 全部报 `-ENOTTY`。

`tools/hwcam_patch/hwcam_patch.c`（GPL-2.0）做两件事：
1. 通过 `kallsyms_lookup_name("is_binderized")` 把内核变量改为 `0`；
2. 遍历 `video_class` 下所有 `hwcam-userdev` 设备，补上 `s_iops_hwcam_dev` 的 `ioctl_ops`。

模块在开机 `post-fs-data` 阶段由 `/vendor/etc/init/hwcam_patch.rc` `insmod` 加载，并紧接着启动 `CameraDaemon`。
