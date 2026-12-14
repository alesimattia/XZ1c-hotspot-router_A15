---
name: reference-rom-lilac-ksu
description: Sorgente della ROM appliance: LineageOS 23.2 (Android 16) lilac di Sunplex07, variante KSU; kernel, driver KernelSU, recovery, proprietà e layout di system e vendor
metadata:
  type: reference
---

Sorgente del debloat: LineageOS 23.2 UNOFFICIAL per Sony XZ1 Compact `lilac` (G8441 e SO-02K), build di Sunplex07 (`github.com/Sunplex07/lineageos-lilac-releases`, kernel `github.com/sunplex07/android_kernel_sony_msm8998`). Android 16, SDK 36.1, `ro.build.type=userdebug`. Ogni release esce in due varianti, standard e KSU, con `boot-ksu`/`boot` e `recovery` separati; per la ROM serve la KSU. La release contiene anche un Updater con OTA e un selettore di variante: va tolto, un OTA sovrascriverebbe la ROM. Toolchain in [[reference-toolchain-debloat]], root in [[project-root-ksu-lilac]].

## Kernel e boot
- `4.4.302-Sunplex07`, gzip, non-GKI, header boot v0, 2SI; il `boot.img` dentro l'OTA KSU coincide byte per byte con il `boot-ksu` della release.
- KernelSU-Next compilato nel kernel dal submodule `sunplex07/KernelSU-Next` (ramo `legacy-lilac-compat`); `git describe` del tag più vicino dà `v3.4.0-legacy`, ma il codice è del fork. Parametri del modulo `kernelsu`: `allow_shell`, `norc`, `force_feature`.
- IKCONFIG presente (marcatori `IKCFG_ST`/`IKCFG_ED`): TUN, policy routing, MARK, CONNMARK, conntrack, comment, MASQUERADE IPv4, wakelock da userspace e `PM_AUTOSLEEP` sì; nf_tables, `addrtype` e NAT IPv6 no; `ANDROID_PARANOID_NETWORK` sì (socket di rete solo a gruppo inet o root).
- Cmdline dell'header circa 390 B su 512: c'è spazio per parametri aggiunti.

## Recovery
- L'updater-script flasha solo system, vendor e boot; nessun `install-recovery` nè `flash_recovery`: una recovery su FOTAKernel persiste.
- TWRP ufficiale per lilac ferma alla 3.7.0_9 (base Android 9); la `twrp-3.7.1_12-0-20250728-lilac.img` del progetto (base Android 12, non ufficiale) è la più completa. Non decifra la FBE di Android 16, quindi la ROM spegne la FBE.
- `update-binary` della 23.2 statico ma con bionic di Android 16: sotto la TWRP (kernel `4.4.302-whatawurst+`, senza `MADV_WIPEONFORK`, Linux 4.14+) va in abort (`arc4random data MADV_WIPEONFORK failed`, `Updater process ended with signal: 6`, poi la GUI di TWRP riparte). Quello della 22.2 non ha il controllo e conosce tutti i comandi dell'updater-script: `rom_build.py` lo mette nello zip da `TOOLS/updater/update-binary` (sha256 `9e374186…5195`).

## Proprietà
- `/system/build.prop`: `ro.debuggable=0` (unica definizione), `ro.secure=1`, `persist.service.debuggable=1`.
- `/system/product/etc/build.prop`: `ro.config.ringtone/notification_sound/alarm_alert` (Orion, Argon, Hassium), `ro.storage_manager.enabled=true`, `net.tethering.noprovisioning=true`. Si carica dopo quello di system e lo sovrascrive: le modifiche a queste chiavi vanno fatte qui.
- `/system/system_ext/etc/build.prop`: `ro.adb.secure=1`.

## Layout
- system come root, `/etc` collegamento a `/system/etc`; app in `/system/{app,priv-app}`, `/system/product/{app,priv-app}`, `/system/system_ext/{app,priv-app}`; overlay in `/system/product/overlay` e `/system/system_ext/overlay`; moduli mainline compressi in `/system/apex/*.capex` (payload ext4 dentro `original_apex`).
- vendor.img ha la radice della partizione come `/`: `/etc/fstab.lilac` (label `vendor_configs_file`, riga /data con `fileencryption=ice`), `/bin/hw`, `/lib/modules`.
- Fotocamera Sony stock: `SemcCameraUI`, `CameraCommon`, add-on separati `ArtFilterCamera`, `CameraPanorama`, `SoundPhotoCamera` (cercati per nome dalla fotocamera), permessi `Camera*`.
- NFC: uno script di vendor (`init.lilac-nfc.sh`) sceglie fra NXP PN553 (G8441) e Sony CXD224x più FeliCa (SO-02K) sondando il bus I2C, con ripiego su NXP; i file CXD, l'HAL `.cxd` e `sony_carillon_nfc.ko` servono solo allo SO-02K. La suite FeliCa sta in `/system/product/app/MobileFeliCa*`.

## Limiti hardware
Undervolt non applicabile (CPR hardware, nessun nodo di voltaggio); partizioni fisse nel GPT, `resize2fs -M` riduce solo il filesystem.
