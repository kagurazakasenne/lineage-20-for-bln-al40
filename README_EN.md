# LineageOS 20 (Android 13) for Huawei BLN-AL40 (Honor 6X)

🌐 **Languages**：[简体中文](README.md) | [English](README_EN.md) | [Русский](README_RU.md)

Unofficial **LineageOS 20 (Android 13)** port for the **Huawei BLN-AL40** (Honor 6X / "Honor Play 6X" in China, Kirin 655 / hi6250 chipset).
This repository contains **a TWRP-flashable ROM zip** (on the GitHub **Releases** page), **all modified code and patches**, and **detailed development logs**.

> ⚠️ **The one-sentence summary: this ROM can get online (4G data), take photos and unlock with fingerprint/PIN, but it CANNOT make or receive phone calls, CANNOT send or receive SMS, and China Unicom SIMs basically have no signal.**
> Use it as a secondary "small internet phone". **Do NOT rely on it as your only phone for calls or emergencies.**

---

## Contents

1. [Read the Risks First](#1-read-the-risks-first)
2. [Tested Device Model](#2-tested-device-model)
3. [What Works and What Does Not](#3-what-works-and-what-does-not)
4. [Known Bugs (and Workarounds)](#4-known-bugs-and-workarounds)
5. [Package Contents and Privacy / De-identification](#5-package-contents-and-privacy--de-identification)
6. [Flashing Guide (Step by Step)](#6-flashing-guide-step-by-step)
7. [Normal Behaviour After First Boot and FAQ](#7-normal-behaviour-after-first-boot-and-faq)
8. [Screenshots](#8-screenshots)
9. [Source Code and Building from Source](#9-source-code-and-building-from-source)
10. [Credits and License](#10-credits-and-license)

---

## 1. Read the Risks First

1. **ONLY for Huawei BLN-AL40.** Flashing this onto any other model can brick it.
2. **Bootloader (BL) must already be unlocked, and TWRP must already be installed.**
   Huawei closed its official bootloader-unlock service long ago. If your phone is still bootloader-locked and cannot boot TWRP, **stop here** — this package cannot unlock it.
   The recovery used throughout development was **TWRP 3.2.1**. Other TWRP versions are untested.
3. **ALL personal data on the phone will be erased** (photos, WeChat chat history, contacts, SMS, apps). Back up to a computer or cloud first.
4. **Bricking is a real possibility** (losing power, unplugging the USB cable mid-flash, corrupted download, typing wrong manual `dd` commands).
   Keep the battery **above 50%** and ideally keep it plugged into USB power while flashing.
5. **Never touch or overwrite these two partitions: `recovery_ramdisk` and `recovery_vendor`.**
   TWRP on this device lives in them (not in a normal `recovery` partition). The installer **never** touches them, but manual wipes/`dd` mistakes can destroy your recovery — which is your safety net.
6. **Do NOT wipe or format the `odm` partition.**
   Camera tuning libraries depend on stock `/odm`. The zip **does not write `odm`**, so leave it alone.
7. **SELinux runs in Permissive mode**, so system security is weaker than stock EMUI. USB ADB shell has root by default — **do not connect USB debugging to untrusted computers**.
8. **No Google apps / GMS included.** Apps depending on Google Play Services or Play Integrity may complain (untested for each app).
9. **No root manager for Android apps.** `adb shell` from a PC gets root directly, but `su` for apps does **not** exist (Magisk/su is **not** preinstalled). Installing Magisk on this device is **untested** and can break boot/radio protections.
10. **Verification status of this exact zip (honest note).**
    Every fix included (camera, fingerprint/PIN lock, China Telecom 4G data, boot automation, no "device internal problem" dialog) was tested individually on a real BLN-AL40.
    However, when assembling all of them into one clean flashable zip, the phone was not physically available, so **this exact final zip has not yet been flash-tested on a device from start to finish**. Image contents, fstab, file permissions and SELinux labels were cross-checked. If something goes wrong, TWRP remains untouched and can recover the phone (see [7.3 Recovery](#73-recovery-and-rolling-back)).

---

## 2. Tested Device Model

| Item | Spec |
|---|---|
| **Tested model** | **HUAWEI BLN-AL40** (Honor 6X / Honor Play 6X) |
| SoC | HiSilicon Kirin 655 (codename hi6250 / BERLIN) |
| RAM / Storage | 4 GB RAM / 32 GB storage (the test unit) |
| Android version | LineageOS 20.0 (Android 13, build ID TQ3A.230901.001) |
| Kernel | Linux 4.4.23+ (built from unmodified hisi-oss source) |
| Baseband | Huawei Balong closed-source firmware, `android infineon balong-ril 1.0` |
| SIM card used in tests | **China Telecom (电信)** |
| Recovery used in tests | **TWRP 3.2.1** (`recovery_ramdisk` + `recovery_vendor` partitions) |

**Untested — do NOT flash**: BLN-AL10, BLN-TL00, BLN-TL10, BLN-AL20, or international Honor 6X variants (BLN-L21/L22/L24 etc.).

---

## 3. What Works and What Does Not

### ✅ Tested and working

| Feature | Status |
|---|---|
| Boots into Android UI | Yes, no endless reboot loop (thanks to built-in boot script) |
| **China Telecom 4G mobile data** | Works; HTTP checks return 200/204 (needs ~3 minutes after boot) |
| Rear camera | Preview & photos at full 3968×2976 resolution, flash works |
| Front camera | Preview & photos work, switching works |
| **Fingerprint unlock** | Works (real TEE Keymaster 3.0) |
| **Lock-screen PIN/password** | Works (after a clean flash there is no lockscreen password until you set one) |
| Touchscreen / display / sensors | Working |
| USB debugging (ADB) | Works; `adb shell` is root |
| "Your device has internal problems" boot dialog | **Fixed — no longer shown** |
| Two "Security / Trust (安全中心)" notifications | Still shown after a fresh flash (harmless; how to turn them off in Bug 5) |

### ❌ Not working / impossible

| Feature | Status |
|---|---|
| **Outgoing phone calls** | Fails immediately (no VoLTE/IMS stack; CS circuit-switched domain unregistered) |
| **Incoming phone calls** | Network cannot page the phone (device never rings) |
| **SMS send / receive** | Cannot send, cannot receive |
| **China Unicom SIM** | Basically no signal (only sees 2G and network rejects registration). Do NOT use for data |
| Two SIMs on 4G at once | Impossible (second modem is 3G/2G-only hardware; only the default-data SIM gets 4G) |
| Telecom CDMA / CS fallback | Unsupported by firmware and telecom CDMA network is shut down |
| Online OTA updates | Not available |

**Workaround for calls**: once mobile data is up, internet calling apps (WeChat voice, QQ voice, etc.) work. **Keep another phone for emergency calls.**

---

## 4. Known Bugs (and Workarounds)

### Bug 1: No internet for the first ~2.5–3 minutes after boot (intentional, not a fault)
- **What happens**: right after boot there is no mobile data (or airplane mode is on). Around 2.5–3 minutes in, 4G appears and data starts working.
- **Why**: the closed-source baseband (CP) crashes if it connects to the network within **63–66 seconds after power-on**, after which data is completely dead (IP assigned but zero traffic).
- **How it is handled**: a built-in boot script (`bln_radio.rc`) turns airplane mode ON as soon as zygote starts, waits until uptime is **80 seconds**, turns airplane mode OFF, and toggles mobile data.
- **What you should do**: **wait 3 minutes.** Do **not** manually turn off airplane mode early.

### Bug 2: Signal bars show 0 bars or an exclamation mark, while data actually works
- **Why**: the vendor RIL pushes signal info through a Huawei-proprietary HAL extension that AOSP/LineageOS does not implement; standard RSRP is invalid so the bar calculator outputs 0 bars. The exclamation mark also relates to network connectivity checks.
- **What to do**: **judge connectivity by opening a web page, not by signal bars.**

### Bug 3: Occasionally you get a `100.x.x.x` IP and data does not work at all
- **Why**: the baseband's internal data engine occasionally stalls. Getting a `10.x.x.x` IP usually works; some `100.x.x.x` assignments stall.
- **Workaround**: **reboot the phone** and let the script run its full cycle (may take 1–2 tries). Not fully cured.

### Bug 4: If CameraDaemon crashes, the camera stops working until reboot
- **Why**: when `CameraDaemon` dies, the camera provider does not restart with it (automatic chained restart was avoided to prevent crash loops).
- **Workaround**: **reboot the phone.** Do not manually kill/restart camera services separately — startup order (`CameraDaemon` first, provider second) matters or 0 cameras are detected.
- Also, this is EMUI 8-era camera HAL code: some modern camera features (high frame rates, some CameraX extensions) may be unavailable.

### Bug 5: Two "Security Center / Trust" notifications appear on fresh flashes
- `SELinux is not in enforcing mode...` (true — required for vendor drivers)
- `This build is signed with public keys` (true — built with AOSP test keys)
- **Harmless.** To hide them: **long-press** the notification → open its settings gear → turn off the **`Trust alerts`** notification category.

### Bug 6: Untested / not guaranteed features
Not systematically tested: Wi-Fi hotspot / USB tethering, Bluetooth audio (Bluetooth calls obviously unavailable since calls don't work), NFC payments/cards, deep-sleep battery drain, third-party Google Apps (GApps) packages. Test at your own risk.

---

## 5. Package Contents and Privacy / De-identification

### 5.1 What is inside the zip

`LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip` (+ `.zip.sha256` on the Releases page) contains:

- `images/kernel.img.gz` → written to partition **`kernel`**
- `images/ramdisk.img.gz` → written to partition **`ramdisk`**
- `images/system.img.gz` → written to partition **`system`** (ext4, contains the patched `TelephonyProvider.apk`, radio scripts, pruned VINTF matrices)
- `images/vendor.img.gz` → written to partition **`vendor`** (ext4, contains fixed `fstab.hi6250`, `phone.prop` settings, camera modules/libs and keymaster config)
- `META-INF/com/google/android/update-binary` → the TWRP shell installer (plain text, inspectable)

Besides writing those 4 partitions, the installer formats:
1. `reserved2` as ext4 (mounted as `/metadata`, required by Android 13 — this phone has no native metadata partition);
2. `userdata` as **ext4** (and `cache`).

> **Why ext4 instead of f2fs?** Huawei's modified f2fs driver corrupted the root inode of `/data` on reboot, causing endless boot loops. ext4 was verified stable.

### 5.2 Partitions never touched

- **`recovery_ramdisk` and `recovery_vendor` (TWRP)** — never touched
- **`odm`** — never touched
- `oeminfo`, `nvme`, `modemnvm_*` (IMEI & radio calibration partitions) — **never touched**
- `cust`, `secure_storage`, `splash2`, `dts`, `dto`, `misc` — **never touched**

### 5.3 Privacy / De-identification (IMEI, MAC, serial number)

- Images are built from the **compiled build staging directories plus generic patch scripts**, **not** dumped from a full block image of the author's phone, so they contain **no `/data` personal files** (no chat data, no Wi-Fi passwords).
- **No IMEI, Wi-Fi MAC address or serial number is embedded** in the images or the install script. Your phone reads its own IMEI/serial from its own hardware partitions at boot, so **after flashing your IMEI and serial remain your own**.
- **Network activity note**: the boot radio-release script runs one `curl` request to `https://www.baidu.com/` to test if mobile data is alive. It only writes the HTTP code to local `/data/local/tmp/bln_radio.log`; nothing is uploaded.

---

## 6. Flashing Guide (Step by Step)

### 6.1 Requirements

- **HUAWEI BLN-AL40** only
- Battery **≥ 50%**
- Good USB cable
- **Bootloader already unlocked** and **TWRP 3.2.1 already installed**
- PC with `adb` (from Google's official Android SDK Platform-Tools)

### 6.2 Step 1: Confirm model and that TWRP works

```bash
adb shell getprop ro.product.model
```
Must return **`BLN-AL40`**. If anything else appears, **stop**.

To enter TWRP: power off → hold **Volume Up + Power** → release when TWRP screen appears.

### 6.3 Step 2: Back up everything

- Copy photos/files off the phone.
- In TWRP go to **`Backup`**, select `System`, `Vendor`, `Data` (and `kernel`/`ramdisk` if listed) and swipe to back up. Keep a copy on your PC.

### 6.4 Step 3: Download and verify SHA256

Download the `.zip` and `.zip.sha256` from **Releases**, then verify:
- Windows PowerShell: `Get-FileHash .\LineageOS-20.0-xxxx.zip -Algorithm SHA256`
- Linux/macOS: `sha256sum -c LineageOS-20.0-xxxx.zip.sha256`

The hash must match.

### 6.5 Step 4: Flash in TWRP (recommended)

1. In TWRP, connect USB and copy the zip onto internal storage (or an SD card):
   ```bash
   adb push LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip /sdcard/
   ```
2. **Wipe old data**:
   - In TWRP tap **`Wipe`** → check **`Data`** (and Dalvik/Cache if shown in the simple wipe list). **Do NOT** go into Advanced Wipe and tick `odm` or recovery partitions.
   - Swipe to confirm. (This erases personal data; the installer will also format `/data` as ext4.)
3. Tap **`Install`**, choose the `.zip`, (you may turn off "Zip signature verification" since it is unsigned) and **swipe to flash**.
4. Wait **5–15 minutes**. The screen may show little movement while ~1.7 GB is written — **do not unplug or power off**.
5. When finished, tap **`Reboot System`**. If TWRP offers to install a TWRP app, tap **Do not install**.

### 6.6 Step 5: First boot

- **First boot can take 10–20 minutes** on logo/boot animation while Android optimizes apps. **Do not force power off.**
- After reaching the home screen, **wait ~3 more minutes** for the baseband protection script to bring mobile data up.

### 6.7 Fallback manual method (with a microSD card)

Extract the 4 raw `.img` files (`kernel.img`, `ramdisk.img`, `system.img`, `vendor.img` — decompress the `.gz` files) onto the root of a microSD card, then in TWRP open Terminal (or `adb shell` into TWRP) and run:

```sh
BY=/dev/block/platform/hi_mci.0/by-name
dd if=/external_sd/kernel.img   of=$BY/kernel   bs=4M
dd if=/external_sd/ramdisk.img  of=$BY/ramdisk  bs=4M
dd if=/external_sd/system.img   of=$BY/system   bs=4M
dd if=/external_sd/vendor.img   of=$BY/vendor   bs=4M
sync
make_ext4fs -L data $BY/userdata        # if make_ext4fs is missing use: mke2fs -F -t ext4 -b 4096
make_ext4fs -L metadata $BY/reserved2
```

---

## 7. Normal Behaviour After First Boot and FAQ

### 7.1 Automatic radio timeline

| Time after power-on | What the ROM script does | What you see |
|---|---|---|
| ~35 s | Turns airplane mode ON as soon as Android runtime starts | Airplane icon |
| ~80 s | Airplane mode OFF, radio powers on | 4G appears |
| ~95–130 s | Toggles mobile data off/on, then tests connectivity | **Internet starts working** |

Check script log from PC:
```bash
adb shell cat /data/local/tmp/bln_radio.log
```
Success looks like `REL done ... ip=10.x.x.x http=200` (or `http=204`).

### 7.2 FAQ

- **Stuck on logo >25 minutes / boot loop?**
  Enter TWRP and check: `userdata` is ext4 (Wipe → Advanced Wipe → Data → Repair or Change File System), `odm` was not erased, and TWRP itself was not touched. If `/data` was f2fs, format Data to ext4 and reboot.
- **Connected 4G but pages don't load?** Likely Bug 3 (`100.x` IP). Reboot once.
- **SIM not detected?** Power off, reseat the SIM tray, reboot and wait 3 minutes. The tray power-off bug is already disabled in `phone.prop`.

### 7.3 Recovery and rolling back

- **If TWRP still boots** (it should): in TWRP use **Restore** with your backup of `system`, `vendor`, `kernel`, `ramdisk`, `data`.
- **Back to stock Huawei EMUI**: use official BLN-AL40 stock firmware packages. Never mix firmware from other BLN variants.

---

## 8. Screenshots

| Clean boot, no "internal error" dialog | Lockscreen after hiding the Trust cards |
|---|---|
| ![boot](screenshots/boot_no_error_dialog.png) | ![lockscreen](screenshots/lockscreen_clean.png) |

Note: the first screenshot (taken when verifying the VINTF dialog fix) still shows the two Trust cards — this proves they do appear on a fresh install (see Bug 5). The second one is after disabling them once via long-press.

---

## 9. Source Code and Building from Source

> For regular users: just flash the Release zip. The rest of this section is for developers. (Detailed development logs in `docs/` are in Chinese.)

### 9.1 Repository layout

| Path | Content |
|---|---|
| `device/huawei/bln/` | Complete modified device tree (static partitions, kernel load offsets, `cts_stub` build helpers) |
| `local_manifests/bln.xml` | Upstream `repo` projects from `hisi-oss` |
| `patches/` | Patches for upstream repositories |
| `tools/apply_staging_patches.py` | Applies all on-device verified fixes to `out/.../system` and `vendor` staging after build |
| `tools/bln_files/` | Radio scripts, pruned FCM matrices, vendor VINTF manifest, `hwcam_patch.ko`, `hwcam_patch.rc` |
| `tools/hwcam_patch/` | **C source code** of the camera kernel module (`hwcam_patch.c`) and build script |
| `tools/update-binary`, `tools/package_flash_zip.py` | Packager that creates the TWRP flashable zip |
| `tools/extract_perfgenius.py` | Pulls `perfgenius@1.0.so` libs from your own stock `vendor.img` |
| `docs/` | Five detailed Chinese development logs (porting, camera & keyguard fix, SIM/data debugging) |

### 9.2 Upstream projects & patches

Base commits are listed in `docs/base_commits.txt`. Kernel is **unmodified** (`hisi-oss/android_kernel_huawei_hi6250-8` commit `65e545cbaa11d132e243287b150146bc2a51c45e`).

| Patch file | Target repo path | Purpose |
|---|---|---|
| `device/huawei/bln/` (copy directly) | `device/huawei/bln` | Static partitions, kernel load offsets (`0` base + offsets), `jsonlib` build stub, missing-module allowances |
| `patches/device_huawei_hi6250-8-common.patch` | `device/huawei/hi6250-8-common` | Physical-by-name static fstab (`ext4` data, `/metadata` on `reserved2`), static partitions, `CameraDaemon` `BERLIN` arg, camera provider service |
| `patches/telephony_provider_siminfo.patch` | `packages/providers/TelephonyProvider` | **Stops `com.android.phone` crash loop**: ignore `siminfo` updates with subId `-1` instead of throwing |
| `patches/frameworks_base_protolog.patch` | `frameworks/base` | Align `services.core.protolog.json` with generated output |
| `patches/android_system_vold_rc.patch` | `system/vold` | Remove `reboot_on_failure` from `vold.rc` so vold errors do not reboot the phone |
| `patches/vendor_apn_cn_ctnet.patch` | `vendor/apn` | Remove legacy 3G PAP credentials from `ctnet` APNs so fresh installs get working 4G data |

### 9.3 Build steps (Linux host, 16 GB+ RAM, >= 16 GB swap recommended)

**Important**: Soong's analysis phase (`soong_build`) needs roughly **19 GB RAM**. If swap is insufficient it gets OOM-killed (log shows just `Killed`). Verify with `swapon --show` that swap is actually enabled.

```bash
repo init -u https://github.com/LineageOS/android.git -b lineage-20
mkdir -p .repo/local_manifests
cp local_manifests/bln.xml .repo/local_manifests/
repo sync -c -j8 --no-tags

rm -rf device/huawei/bln
cp -r <repo>/device/huawei/bln device/huawei/bln

# Apply patches with patch -p1 -d (device tree is already patched, do not re-apply a device/bln patch)
patch -p1 -d device/huawei/hi6250-8-common < <repo>/patches/device_huawei_hi6250-8-common.patch
patch -p1 -d packages/providers/TelephonyProvider < <repo>/patches/telephony_provider_siminfo.patch
patch -p1 -d frameworks/base < <repo>/patches/frameworks_base_protolog.patch
patch -p1 -d system/vold < <repo>/patches/android_system_vold_rc.patch
patch -p1 -d vendor/apn < <repo>/patches/vendor_apn_cn_ctnet.patch

source build/envsetup.sh
lunch lineage_bln-userdebug   # matches the verified build; do not switch variants after staging patching
mka bacon -j4

python3 <repo>/tools/extract_perfgenius.py /path/to/stock_vendor.img /tmp/pf1
python3 <repo>/tools/apply_staging_patches.py \
    --product-out out/target/product/bln \
    --stock-libs-dir /tmp/pf1
# Warning: keep the same lunch variant here; switching userdebug <-> eng triggers installclean and wipes staging patches
make snod vnod -j4

# Release zip uses phone-verified kernel/ramdisk partition images; self-builders can use the defaults below
python3 <repo>/tools/package_flash_zip.py \
    --product-out out/target/product/bln \
    --kernel-img out/target/product/bln/boot.img \
    --ramdisk-img out/target/product/bln/boot_ramdisk.img \
    --out LineageOS-20.0-bln-al40-flashable.zip
```

### 9.4 Camera kernel patch module (`hwcam_patch.ko`)

Huawei's bootloader injects `huawei,binderized=1` into the device tree at runtime. The driver therefore skips initializing `vb2q` callbacks and `ioctl_ops`, breaking this non-binderized camera HAL.

`hwcam_patch.ko` (~80 lines of C, see `tools/hwcam_patch/hwcam_patch.c`):
1. sets the kernel variable `is_binderized` to `0`;
2. assigns `s_iops_hwcam_dev` to every `hwcam-userdev` video device.

It is loaded at `post-fs-data` by `/vendor/etc/init/hwcam_patch.rc`, which then starts `CameraDaemon` before the camera provider.

### 9.5 Raw baseband AT access

The character device `/dev/appvcom11` maps to baseband `modem0` and can be used for AT commands without disturbing Android's `rild`. See `tools/at_raw.sh` and section 十四 of the SIM fix log in `docs/`.

---

## 10. Credits and License

- **LineageOS** and **AOSP**
- **hisi-oss** (device trees, kernel, vendor blobs, sepolicy, `hardware/hisi`, `hardware/huawei`)

**Licensing**:
- Original scripts, device-tree changes and patches: **Apache-2.0** (see `LICENSE`).
- `tools/hwcam_patch/` kernel module: **GPL-2.0** (`MODULE_LICENSE("GPL")`).
- Kernel source: unmodified upstream `hisi-oss/android_kernel_huawei_hi6250-8` at commit `65e545cbaa11d132e243287b150146bc2a51c45e` (satisfies GPL source availability).
- Huawei proprietary vendor blobs are not redistributed in this git repository (pulled by `repo` from upstream `hisi-oss/proprietary_vendor_huawei_bln`).
