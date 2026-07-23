---
name: project-appliance-v2-findings
description: Cause radice dei crash della ROM appliance v1 e fix applicati nella v2 (rebuild macOS 23/07/26)
metadata:
  type: project
---

Rebuild v2 (23/07/26) della ROM appliance lilac. Diagnosi fatta sul **device reale** (adb+logcat), non da ispezione statica. Vedi [[reference-rom-lilac-ksu]] per la ROM sorgente, [[reference-toolchain-macos]] per la pipeline.

## Cause radice (la premessa "debloat ha rimosso troppo" era ERRATA)
- **Settings/Launcher/DocumentsUI NON erano rotti**: giravano (PID stabili, `am start -W` = Status ok, disegnano). Si chiudevano solo perche' `Settings.Global.device_provisioned=0` → log `SettingsHomepageActivity: "Device is not provisioned, exiting Settings"`. Catena: debloat rimosse **LineageSetupWizard** + `ro.setupwizard.mode=DISABLED` → nessuno imposta `device_provisioned`/`user_setup_complete` (settings runtime) → dovevano essere settati dal modulo `appliance_tweaks-ksu.zip`, MAI installato perche' KSU Manager crashava. Fix verificato dal vivo: `settings put global device_provisioned 1; settings put secure user_setup_complete 1` → Settings si apre.
- **KernelSU-Next crash**: `java.lang.UnsatisfiedLinkError: dlopen failed: library "libkernelsu.so" not found`. `install_sysapp.py` copiava solo l'APK in `/system/app/KernelSUNext/`, SENZA estrarre le native lib. L'APK contiene `lib/arm64-v8a/{libkernelsu,libksud,libadbroot,libandroidx.graphics.path}.so`. Fix: estrarle in `/system/app/KernelSUNext/lib/arm64/` (nome dir `arm64`, non `arm64-v8a`), label SELinux `u:object_r:system_file:s0`.
- **Camera `Available cameras: 0`**: HAL vendor `vendor.somc.hardware.camera.provider@1.0-service` (PID vivo) + `cameraserver` running, ma `dumpsys media.camera` = 0 device. Debloat NON tocca /system/lib|bin|etc/vintf|vendor → problema **kernel/vendor** (boot.img KSU justinlin099 o firmware), FUORI scope /system. Serve root per dmesg. Non risolvibile via system.img.
- **Bootanimation "android" lampeggiante**: fallback stock SurfaceFlinger quando manca `bootanimation.zip`. Fix: `debug.sf.nobootanimation=1` in build.prop (rimuovere lo zip non basta).

## Decisioni utente v2
- Debloat "piu' prudente": RIPRISTINATI (non rimossi) LineageSetupWizard(+YoshinoSetupWizardOverlay+privapp whitelist+RRO), CertInstaller, CompanionDeviceManager, DownloadProviderUi. TENUTI DocumentsUI (picker SAF, non e' un file manager qualunque) e LineageParts.
- **Trust NON e' un'app isolabile**: e' dentro `org.lineageos.lineageparts` (`.trust.TrustPreferences`, `.trust.TrustOnBoardingActivity`). Rimuoverlo = rimuovere tutta LineageParts. Utente ha scelto di LASCIARLO.
- **AlphaInventor File Manager** (`com.alphainventor.filemanager` 3.8.2, no native lib) aggiunto come system app in `/system/app/AlphaFileManager`.
- **Device encryption DISABILITATA**: rimosso `,fileencryption=ice` dalla riga /data di `/vendor/etc/fstab.lilac` (FBE Qualcomm ICE; nessuna metadata-encryption separata). Richiede **format /data**. Tocca vendor.img.
- Provisioning automatico via init NON fattibile in modo affidabile (SELinux **Enforcing** anche se build `userdebug`/`ro.debuggable=1`; no build RRO/sepolicy, no pretest) → scelto ripristino LineageSetupWizard (imposta lui `device_provisioned` al primo boot).

## Stato device durante diagnosi
- ADB: `adb root` bloccato ("enable in Developer options"). Shell = uid 2000 shell, SELinux blocca molte query (find hwservice, ecc.). `su` non funziona (KSU rotto).
- Fingerprint `Sony/G8441/G8441:9/...` (base vendor Android 9), LineageOS 22.2. `ro.crypto.state=encrypted` type=file. `verifiedbootstate=orange` (bootloader unlocked).

## Output v2
`lineage-22.2-20260427-lilac-appliance-KSU-debloat-v2.zip` (~844 MB, root progetto, non firmato, flash TWRP). Updater-script standard (system+vendor+boot). Flash: TWRP → Format Data → sideload → primo boot completa SetupWizard.
