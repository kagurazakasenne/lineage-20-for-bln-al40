# LineageOS 20 (Android 13) for Huawei BLN-AL40 (Honor 6X)

🌐 [简体中文](README.md) | [English](README_EN.md) | [Русский](README_RU.md)

Unofficial LineageOS 20 (Android 13) port for the Huawei **BLN-AL40** (Kirin 655 / hi6250). Flash the ready-made package from Releases in TWRP, or use the open source code and build scripts.

> ⚠️ **TL;DR: This ROM has China Telecom 4G data, camera and fingerprint unlock, but it CANNOT make/receive phone calls, CANNOT send/receive SMS, and China Unicom SIMs have basically no signal.**
> Good as a backup phone for web, WeChat and photos — **not as your main calling phone**.

## 1. Risks & Supported Model (read before flashing)

- **ONLY for BLN-AL40.** BLN-AL10/TL00/TL10/AL20 and international BLN-L21/L22/L24 are untested — flashing them risks a brick. Tested unit: 4 GB + 32 GB, Kirin 655 (hi6250 / BERLIN), **China Telecom** SIM, **TWRP 3.2.1**.
- **Requirements: unlocked Bootloader (BL) + TWRP 3.2.1 already installed.** Huawei closed official unlocking long ago; if your BL is still locked and you cannot enter TWRP, this package cannot help you. Other TWRP versions are untested.
- **ALL personal data will be erased** (photos, chats, contacts, apps). Back up to a PC first. Keep battery **above 50%** and the USB cable plugged in — power loss or unplugging mid-flash can brick the device.
- **Never manually touch these partitions**: `recovery_ramdisk`, `recovery_vendor` (this is where TWRP lives — not a normal `recovery` partition), and `odm` (camera tuning depends on it). The installer **never writes them**, and never touches `oeminfo` / `modemnvm_*` (IMEI/calibration).
- **Security compromises**: SELinux Permissive, root `adb shell` from PC (do not connect USB debugging to untrusted PCs), **no Google GMS** (some banking/payment apps may fail), **no built-in Magisk / app-facing `su`** (installing Magisk is untested). No OTA updates.
- **Honest test status**: every included fix (camera, fingerprint/PIN lock, Telecom 4G data, boot automation, removing the "device internal problem" dialog) **was verified individually on a real BLN-AL40**. However, the phone was not at hand when combining everything into one clean zip, so **this exact final zip has not been flash-tested end-to-end yet**. Image contents and configs were checked item by item, and TWRP is untouched (see Section 6 for recovery).

## 2. What Works and What Does Not

| Works (tested) | Does NOT work |
|---|---|
| Boots into Android without reboot loops (via built-in script) | **Outgoing/incoming calls** (no VoLTE/IMS; calls fail immediately, phone never rings) |
| **China Telecom 4G mobile data** (needs ~3 minutes after boot) | **SMS** (cannot send or receive) |
| Rear camera full 3968×2976 + flash; front camera works | **China Unicom SIM** (almost no signal, 2G rejected — **do not test data with Unicom**) |
| **Fingerprint unlock**, lockscreen PIN/password (none set by default) | Dual-SIM 4G at once (second modem is 2G/3G only; only default data SIM gets 4G) |
| Touchscreen, display, sensors, USB ADB (root) | CS voice fallback (CDMA shut down / unsupported), Google services / OTA updates |

For calls, use internet calling apps (WeChat voice, QQ voice, etc.) once data is up. **Keep another phone for emergency calls (110/120 etc.).**

## 3. Known Bugs & Workarounds

| Symptom | Cause / note | What to do |
|---|---|---|
| **No mobile data for the first ~3 minutes after boot** | **Intentional protection**: if the modem connects within 0–64s of boot, it crashes around 63–66s. A script turns on airplane mode at boot and turns it off at ~80s | **Wait 3 minutes and do NOT turn off airplane mode manually** (doing so early can crash the modem and force a reboot) |
| Signal bars show 0 bars or LTE has an exclamation mark, but internet works | Huawei private RIL signal values aren't read by stock framework; exclamation mark comes from captive-portal checks | **Ignore the bars — open a webpage or app to test** |
| Occasionally gets a `100.x.x.x` IP and data stops completely | Modem data engine stalls (a `10.x.x.x` IP usually works) | **Reboot the phone** (may take 1–2 tries; not fully cured) |
| Camera black screen, won't open or errors | `CameraDaemon` crashed and isn't restarted automatically | **Reboot the phone**. Camera services start in the right order at boot — **don't force-kill camera services manually**. Some advanced modes (e.g. high frame rate) unsupported |
| Two "Security / Trust" notifications after a fresh flash (SELinux not enforcing, public key signed) | Both are true (Permissive + AOSP testkey) and **harmless** | **Long-press a notification → gear icon → turn off the `Trust alerts` channel** once — they won't come back |
| Hotspot, USB tethering, Bluetooth audio, NFC, deep-sleep battery life, third-party GApps | Not systematically tested | Not guaranteed. GApps (Android 13 ARM64) can be flashed at your own risk and may break boot |

## 4. What the Package Does & Privacy

- **Contents**: `kernel / ramdisk / system / vendor` images as `.img.gz` under `images/`, plus the TWRP installer `META-INF/com/google/android/update-binary` (plain shell script you can inspect).
- **Writes & formats**: writes those 4 partitions; formats `userdata` (`/data`) and `reserved2` (mounted as `/metadata`) as **ext4**, and formats `cache`.
  - *Why ext4?* Huawei's f2fs driver corrupts `/data` on reboot with this ROM and causes bootloops; ext4 is stable.
- **Privacy / desensitization**: `system`/`vendor` are built fresh from build staging trees (not phone data dumps) and contain no personal files. `kernel`/`ramdisk` are the working boot-verified partition images from the test phone (scanned clean of IMEI/serial). Nothing writes a fixed IMEI, MAC or serial number, and `oeminfo` is untouched, so **your phone keeps its own IMEI**. IMEIs/phone numbers/PINs in dev logs are redacted.
- **Network check**: when releasing the radio, the boot script runs `curl https://www.baidu.com/` once to test connectivity and logs the result locally to `/data/local/tmp/bln_radio.log`. It uploads nothing.

## 5. Flashing Guide (Step by Step)

**Prepare**: BLN-AL40 (battery ≥ 50%), good USB cable, unlocked BL + TWRP 3.2.1, a PC with `adb` (Google platform-tools). Allow 30–60 minutes total.

1. **Confirm model and know how to enter TWRP**
   With the phone booted normally and connected to PC, this **must print `BLN-AL40`**:
   ```bash
   adb shell getprop ro.product.model
   ```
   To enter TWRP: power off, then hold **Volume Up + Power** together until the TWRP screen appears. If you can't enter TWRP, stop and install it first.

2. **Back up**
   Copy photos and personal files to your PC. In TWRP tap `Backup`, select `System`, `Vendor`, `Data` (plus `kernel` / `ramdisk` if listed) and swipe to back up.

3. **Download and verify SHA256**
   Download the `.zip` and `.zip.sha256` from **Releases** into the same folder and verify:
   - Windows PowerShell: `Get-FileHash .\LineageOS-20.0-xxxx.zip -Algorithm SHA256` (must match the value inside `.zip.sha256`)
   - Linux / macOS: `sha256sum -c LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip.sha256`

4. **Push the zip to the phone**
   With the phone in TWRP and connected over USB:
   ```bash
   adb push LineageOS-20.0-20261225-UNOFFICIAL-bln-al40-flashable.zip /sdcard/
   ```

5. **Wipe and install**
   - In TWRP tap **`Wipe`**, select **only `Data`** (plus `Dalvik / ART Cache` and `Cache` if listed) and swipe. **Do NOT use Advanced Wipe on `System`/`Vendor`/`odm`/`recovery`** (the installer formats `/data` and `/metadata` itself).
   - Go back to `Install`, select the zip and swipe (signature verification prompt can be ignored). Takes **5–15 minutes**; the progress bar may sit still for minutes — **do not unplug or power off**.
   - Tap **`Reboot System`** when finished. If TWRP asks to install the TWRP App, choose **Do not install**.

6. **First boot (be patient)**
   - First boot can stay on the logo / animation for **10–20 minutes** (optimizing apps) — **do not force power off**.
   - At the home screen, **wait 3 full minutes** for the radio script to finish automatically. If asked for a SIM PIN (the SIM card's own PIN, not the lockscreen PIN), enter it normally — ask your carrier if unsure (3 wrong tries lock the SIM and require a PUK code).

<details>
<summary><b>Fallback: manual dd from a microSD card (only if the zip installer fails; experienced users)</b></summary>

Extract the 4 raw `.img` files from `images/*.img.gz` onto a FAT32/exFAT microSD card root. In TWRP Terminal (Advanced → Terminal) run (SD card is usually `/external_sd`):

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
(If `make_ext4fs` is missing, use `mke2fs -F -t ext4 -b 4096 <partition>`.)
</details>

## 6. Troubleshooting & Recovery

- **Stuck on logo > 25 min / bootlooping**: enter TWRP → `Wipe` → `Advanced Wipe` → select `Data` → `Repair or Change File System` and make sure it is **ext4**. Verify `odm` wasn't erased and `recovery_ramdisk`/`recovery_vendor` weren't overwritten.
- **Still no internet after 3 minutes**: check `adb shell cat /data/local/tmp/bln_radio.log`. A normal run has `ARM done` and ends with `REL done ... ip=10.x.x.x http=200` (`204` is fine too). If there's no IP or a `100.x` IP, reboot and retry.
- **Always "No SIM card"**: power off, reseat the SIM tray firmly, boot and wait 3 minutes.
- **Rolling back / restoring**: as long as TWRP is intact (very likely), use TWRP `Restore` to bring back your pre-flash backup. To return to stock Huawei EMUI 8, flash official firmware **specifically for BLN-AL40** — never mix model firmware.

## 7. Screenshots

| Normal boot, no error dialog | Lockscreen after hiding the Trust cards |
|---|---|
| ![Boot](screenshots/boot_no_error_dialog.png) | ![Lockscreen](screenshots/lockscreen_clean.png) |

*Left: taken before disabling the Trust cards (so the two cards are visible, matching Bug 5). Right: after long-press disabling them.*

## 8. Source, Building & Credits

- In this repo: `device/huawei/bln` (modified device tree), `patches/`, `local_manifests/bln.xml`, `tools/` (staging patcher, packager, TWRP installer, camera kernel module source), `docs/` (detailed Chinese development logs).
- **Want to build it yourself?** Full build steps, patch-to-repo mapping and camera module notes are in [BUILDING.md](BUILDING.md). Regular users don't need this — just flash the Release zip.
- **Credits**: LineageOS team, hisi-oss community (device trees, kernel and vendor sources), AOSP.
- **Licenses**: scripts and patches in this repo under [Apache-2.0](LICENSE); `tools/hwcam_patch/` kernel module under GPL-2.0; kernel built from unmodified [hisi-oss kernel](https://github.com/hisi-oss/android_kernel_huawei_hi6250-8) (commit `65e545c`). Proprietary vendor blobs are fetched from upstream and are not redistributed in this repo.
