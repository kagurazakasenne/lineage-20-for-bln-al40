#!/bin/bash
set -e
SRC=~/android/lineage-20/kernel/huawei/hi6250-8
OUT=~/android/lineage-20/out/target/product/bln/obj/KERNEL_OBJ
CLANG=~/android/lineage-20/prebuilts/clang/kernel/linux-x86/clang-r416183b/bin/clang
GCC=~/android/lineage-20/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/aarch64-linux-android-

rm -rf /tmp/hp2 && mkdir -p /tmp/hp2 && cd /tmp/hp2
cat > hwcam_patch.c <<'EOF'
#include <linux/module.h>
#include <linux/kallsyms.h>
#include <linux/kernel.h>
#include <linux/device.h>
#include <linux/string.h>
#include <media/v4l2-dev.h>
#include <media/v4l2-ioctl.h>

static const struct v4l2_ioctl_ops *g_iops;
static int g_patched;

static int hp_dev_cb(struct device *dev, void *data)
{
	struct video_device *vdev = to_video_device(dev);

	if (!vdev || !vdev->name)
		return 0;

	if (strcmp(vdev->name, "hwcam-userdev"))
		return 0;

	if (vdev->ioctl_ops != g_iops) {
		vdev->ioctl_ops = g_iops;
		pr_info("hwcam_patch: %s name=%s ioctl_ops set\n",
			dev_name(dev), vdev->name);
		g_patched++;
	}
	return 0;
}

static int __init hp_init(void)
{
	struct class *vcls;
	int *p;

	p = (int *)kallsyms_lookup_name("is_binderized");
	if (p) {
		pr_info("hwcam_patch: is_binderized=%d -> 0\n", *p);
		*p = 0;
	} else {
		pr_err("hwcam_patch: is_binderized not found\n");
	}

	g_iops = (const struct v4l2_ioctl_ops *)kallsyms_lookup_name("s_iops_hwcam_dev");
	if (!g_iops) {
		pr_err("hwcam_patch: s_iops_hwcam_dev not found\n");
		return 0;
	}

	vcls = (struct class *)kallsyms_lookup_name("video_class");
	if (!vcls) {
		pr_err("hwcam_patch: video_class not found\n");
		return 0;
	}

	class_for_each_device(vcls, NULL, NULL, hp_dev_cb);
	pr_info("hwcam_patch: patched %d video devices\n", g_patched);
	return 0;
}

static void __exit hp_exit(void)
{
	pr_info("hwcam_patch: unloaded\n");
}

module_init(hp_init);
module_exit(hp_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("force hwcam non-binderized + patch ioctl_ops");
EOF

cat > Makefile <<'EOF'
obj-m := hwcam_patch.o
EOF

make -C "$SRC" O="$OUT" M=/tmp/hp2 ARCH=arm64 \
     CC="$CLANG" CLANG_TRIPLE=aarch64-linux-gnu- CROSS_COMPILE="$GCC" \
     modules 2>&1 | grep -E 'error|Error|warning: implicit|LD \[M\]' | tail -10
ls -l /tmp/hp2/hwcam_patch.ko
