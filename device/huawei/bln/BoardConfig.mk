#
# Copyright (C) 2023 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

# Inherit from hi6250-8-common
include device/huawei/hi6250-8-common/BoardConfigCommon.mk

DEVICE_PATH := device/huawei/bln

# Display
TARGET_SCREEN_DENSITY := 460

# Partitions - 静态分区（TWRP 3.2.1 不支持动态分区，设备原生也是静态布局）
BOARD_SUPER_PARTITION_SIZE :=
BOARD_SUPER_PARTITION_BLOCK_DEVICES :=
BOARD_HUAWEI_DYNAMIC_PARTITIONS_SIZE :=
BOARD_HUAWEI_DYNAMIC_PARTITIONS_PARTITION_LIST :=

# 先清空 common 里的 reserved 定义，二者不能并存
BOARD_SYSTEMIMAGE_PARTITION_RESERVED_SIZE :=
BOARD_VENDORIMAGE_PARTITION_RESERVED_SIZE :=
BOARD_ODMIMAGE_PARTITION_RESERVED_SIZE :=

# 逻辑分区大小（都小于各自物理分区）
BOARD_SYSTEMIMAGE_PARTITION_SIZE := 2399993856
BOARD_VENDORIMAGE_PARTITION_SIZE := 524288000
BOARD_ODMIMAGE_PARTITION_SIZE := 83886080

# Properties
TARGET_VENDOR_PROP += $(DEVICE_PATH)/vendor.prop

# Inherit the proprietary files
include vendor/huawei/bln/BoardConfigVendor.mk

# 未同步 cts 仓库，若干 cts 测试模块的 required 依赖缺失（不影响产品本身）
BUILD_BROKEN_MISSING_REQUIRED_MODULES := true

# 内核/ramdisk 加载地址必须与原厂 kernel 分区镜像一致（原厂基址为 0）
BOARD_KERNEL_BASE := 0x00000000
BOARD_MKBOOTIMG_ARGS += --kernel_offset 0x00480000
BOARD_MKBOOTIMG_ARGS += --ramdisk_offset 0x08000000
BOARD_MKBOOTIMG_ARGS += --second_offset 0x01300000
