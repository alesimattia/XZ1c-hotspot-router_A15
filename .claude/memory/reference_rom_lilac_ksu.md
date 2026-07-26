---
name: reference-rom-lilac-ksu
description: Caratteristiche della ROM sorgente LineageOS 22.2 lilac (build justinlin099, variante KSU) usata per il debloat appliance
metadata:
  type: reference
---

Sorgente del debloat appliance. ROM = **LineageOS 22.2 UNOFFICIAL** per Sony XZ1 Compact `lilac`, build di **justinlin099** (`github.com/justinlin099/Justin-Android-Release`, tag `lineage-22.2-20260427-UNOFFICIAL-lilac`).

## Release: due varianti (firmate SignApk)
- `lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip` (1.043.052.896 B) — **KernelSU-Next integrato nel kernel**.
- `lineage-22.2-20260427-UNOFFICIAL-lilac.zip` (1.042.976.078 B) — variante liscia (differisce solo ~75 KB → il KSU e' una piccola aggiunta nel kernel).
- recovery separate: `recovery-...-KSU.img` (30.351.360) e `recovery-...img` (30.289.920). La release NON include il Manager KSU (va preso dalla repo KernelSU-Next).

## Kernel / root
- Kernel: **Linux 4.4.302-JustinLin099**, gzip, msm8998 (SD835), **non-GKI**, boot HEADER_VER 0, **2SI** (ramdisk con init 4MB + second_stage_resources; cmdline senza skip_initramfs → LEGACYSAR=false).
- **KernelSU-Next E' integrato nel kernel** della variante KSU (verificato con `grep -a` sul kernel decompresso: 294 match, `/data/adb/ksud`, `kernelsu/hook/setuid_hook.c`, `kernelsu/policy/allowlist.c`, `KERNEL_SU`). ⚠️ `strings|grep` dava FALSO NEGATIVO (0 match) — usare SEMPRE `grep -a`/`grep -ao` per marker binari.
- Conseguenza: su questa build il root e' GIA' presente (driver compilato nel kernel, non caricato a runtime) → `boot.img` da flashare **invariato**, niente da patchare. Manca solo il **Manager KernelSU-Next** (app) post-boot, che e' la UI di gestione dell'allowlist, non il root.
- Driver = KSU-Next branch `dev`, tag **v3.2.0-legacy**, versione **33132**, hook **Kprobes**, interfaccia ioctl/supercall. Firma manager = quella **ufficiale** KSU-Next (default upstream). Manager obbligatorio **v3.2.0 (33129)**, da installare come **app utente** (mai in /system/app). Dettagli e prove in [[project-root-ksu-lilac]].
- Nessun kernel piu' recente esiste per lilac: la build 20260510 ha kernel e driver identici (ed e' una variante DCM "nfc testing").

## Recovery (importante)
- `updater-script` della ROM flasha SOLO system+vendor+boot; **NON flasha recovery**. Il `recovery.img` nello zip NON e' usato dallo script.
- In `/system`: NIENTE `install-recovery.sh`, NIENTE `recovery-from-boot.p`. In `/vendor`: NIENTE meccanismo `flash_recovery` (`vendor_flash_recovery.rc`/`install-recovery.sh`/`recovery.img`). C'e' solo `recovery-persist.rc` (log, innocuo).
- => nessun reflash della recovery al boot: una **TWRP** flashata su **FOTAKernel** (`/dev/block/bootdevice/by-name/FOTAKernel`) **persiste**. Per integrarla: aggiungere all'updater-script `package_extract_file("twrp.img", ".../FOTAKernel")` ed escludere il recovery.img stock.

## Dimensioni (variante KSU, PRISTINA)
- `system.new.dat.br` 835,9 MB → `system.img` raw **5,24 GB** (ext4 con molta area libera; dati reali ~1,97 GB).
- `vendor.new.dat.br` 160,7 MB → `vendor.img` raw 1,6 GB. Vendor invariato nel debloat.
- `boot.img` 18.550.784 B.

## App set PRISTINO (base di partenza del debloat)
Contiene TUTTE le app del "debloat moderato" + le "estreme" (nessuna gia' rimossa). Conteggi: /system/app 19, /system/priv-app 41, /system/product/app 19, /system/product/priv-app 4, /system/system_ext/app 7, /system/system_ext/priv-app 21. Notabili presenti: Gallery2, DeskClock, Etar, ExactCalculator, Camelot, Recorder, Twelve, Backgrounds, Glimpse, AudioFX, ThemePicker, CustomizationSelector, Seedvault, FlipFlap, Updater, ManagedProvisioning, Stk, EasterEgg, Jelly, Contacts, LineageSetupWizard, EmergencyInfo, StorageManager, SettingsIntelligence, AccessibilityMenu, QuickAccessWallet. XperiaParts presente (device app da tenere).

## build.prop pristino (righe chiave gia' presenti)
`ro.product.locale=en-US` · `persist.sys.usb.config=mtp,adb` · `persist.service.adb.enable=1` · `ro.adb.secure=1` · `net.tethering.noprovisioning=true` · `ro.storage_manager.enabled=true` (→ da portare a false se si rimuove StorageManager).

## Limiti hardware/partizioni
- **Undervolt**: msm8998 usa **CPR** (voltaggio adattivo HW); il kernel non espone sysfs di voltaggio scrivibile → undervolt non applicabile senza ricompilare il kernel.
- **Ripartizionamento**: partizioni fisse nel **GPT** (non incluso nell'OTA). Non modificabile via zip; solo edit GPT on-device (rischioso, azzera /data, richiede adiacenza system↔userdata — di norma assente). `resize2fs -M` riduce solo il filesystem, non la partizione.

Collegamenti: toolchain e tecniche in [[reference-toolchain-debloat]].
