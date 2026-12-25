#
# Copyright (C) 2023 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

# Inherit from hi6250-8-common
$(call inherit-product, device/huawei/hi6250-8-common/common.mk)

# Boot animation
TARGET_SCREEN_HEIGHT := 1920
TARGET_SCREEN_WIDTH := 1080

# Shipping API level
PRODUCT_SHIPPING_API_LEVEL := 24

# Overlays
DEVICE_PACKAGE_OVERLAYS += \
    $(LOCAL_PATH)/overlay

# Soong namespaces
PRODUCT_SOONG_NAMESPACES += \
    $(LOCAL_PATH)

# Inherit the proprietary files
$(call inherit-product, vendor/huawei/bln/bln-vendor.mk)

# 测试辅助 APK（cts 仓库未同步，用桩保证 required 依赖可解析）
PRODUCT_PACKAGES += \
    com.android.cts.helpers.aosp \
    CtsAppThatRequestsLocationPermission29
