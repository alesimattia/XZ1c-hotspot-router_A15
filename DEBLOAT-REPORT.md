# Report — LineageOS 22.2 (lilac) → appliance hotspot · root KernelSU

---
## ⭐ v2 — Ricostruzione su macOS (23/07/26) · correzione crash

Rebuild da ROM **pristina** (`~/Downloads/lineage-22`) su macOS con debugfs Homebrew (e2fsprogs 1.47.4). Diagnosi eseguita sul device reale via `adb` + `logcat`.

**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v3.zip` (root progetto) — **879.175.225 B (~838 MB)** · non firmato · flash via **TWRP**. La v2 e' stata rimossa: differiva solo per il manager KernelSU (vedi sotto).

### Cause radice individuate (non era "debloat eccessivo")
- **Settings/Launcher/DocumentsUI si chiudevano** → `SettingsHomepageActivity: "Device is not provisioned, exiting"`. Il debloat aveva rimosso **LineageSetupWizard** + `ro.setupwizard.mode=DISABLED`, ma `device_provisioned`/`user_setup_complete` (runtime) non venivano mai impostati: dovevano essere settati dal modulo KSU, **mai installato perché KSU crashava**. Verificato dal vivo: impostando i flag via `settings put`, Settings si apre.
- **KernelSU-Next crash** → `UnsatisfiedLinkError: libkernelsu.so not found`: `install_sysapp.py` copiava solo l'APK, senza estrarre le `.so` native in `lib/arm64/`.
- **Manager KSU mai riconosciuto** (v3) → `"i kernel non-GKI non sono supportati"`: il driver cerca il manager solo in `/data/app` (`search_manager("/data/app", 2)`), quindi un manager in `/system/app` non viene mai incoronato; inoltre l'APK di sistema (33214) faceva rollback al reboot dell'installazione utente. Fix: APK depositato in `/system/etc/ksu/` e installato a mano al primo boot, versione **v3.2.0 (33129)** perche' il driver e' `v3.2.0-legacy` (33132) e il v3.3.0 pretende >= 33188. Verificato sul device: manager "In esecuzione", hook Kprobes.
- **Camera `Available cameras: 0`** → HAL vendor `vendor.somc.hardware.camera.provider@1.0-service` in esecuzione ma 0 sensori: livello **kernel/vendor**, fuori da `/system`. **Fuori scope** (serve root per diagnosi dmesg).
- **Bootanimation "android" lampeggiante** → fallback stock di SurfaceFlinger quando manca `bootanimation.zip`.

### Modifiche v2 rispetto alla v1
- **Debloat più prudente**: ripristinati **LineageSetupWizard** (+ overlay Yoshino + privapp whitelist + RRO), **CertInstaller**, **CompanionDeviceManager**, **DownloadProviderUi**. Tenuti **DocumentsUI** (picker SAF) e **LineageParts** (contiene Trust — non isolabile). 655 file + 207 dir rimossi.
- **Fix KSU (v3)**: il Manager NON e' piu' un'app di sistema. L'APK **v3.2.0 (33129)** viene depositato in `/system/etc/ksu/` (0644, label `system_file`) e installato dall'utente al primo boot: il driver cerca il manager solo in `/data/app`.
- **AlphaInventor File Manager** aggiunto come system app in `/system/app/AlphaFileManager`.
- **build.prop**: `ro.storage_manager.enabled=false`, suoni default, **`debug.sf.nobootanimation=1`** (spegne il fallback). **Nessun** `setupwizard.mode=DISABLED` (wizard ripristinato → provisioning automatico al primo boot).
- **vendor.img**: rimosso `fileencryption=ice` dal `/vendor/etc/fstab.lilac` → **device encryption disabilitata** (richiede **wipe/format di /data**).

### Flash v2
1. Recovery **TWRP** (zip non firmato).
2. **Wipe → Format Data** (obbligatorio: encryption disabilitata; azzera anche lo stato sporco del primo boot v1).
3. `adb sideload lineage-...-v2.zip` (flasha system+vendor+boot).
4. Primo boot: parte **LineageSetupWizard** → completa il setup (imposta `device_provisioned`) → Settings e le altre app si aprono. Nessuna bootanimation (schermo nero in boot = atteso).
5. Installa l'APK del manager da `/system/etc/ksu/` col file manager, poi aprilo: deve mostrare **"In esecuzione — BUILT-IN (LEGACY)"**, hook **Kprobes**. Non aggiornarlo alla v3.3.0 (pretende driver >= 33188).

### Toolchain v2 (macOS)
`TOOLS/rom_build.py` (orchestratore) + `TOOLS/appliance_system.py` (debloat+KSU+AlphaInventor+build.prop) + `TOOLS/rom_toolchain.py` (binari e primitive debugfs per OS) · `sdat2img.py`/`img2simg.py`/`img2sdat.py` · `brotli`/`e2fsprogs`. Immagini intermedie in `EXTRACTED/` (gitignored).

---


**Dispositivo:** Sony Xperia XZ1 Compact (`lilac`) · Android 15 / SDK 35 · kernel **4.4.302-JustinLin099** (msm8998, 2SI, non-GKI) con **KernelSU-Next integrato**
**Sorgente:** `lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip` (build justinlin099, variante KSU, firmata)
**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v3.zip` — **879.175.225 B (~838 MB)** · non firmato · `adb sideload`
**Modulo:** `appliance_tweaks-ksu.zip` (root progetto, da `TOOLS/build_module.py`) · **Script/tool:** `TOOLS/`
**Funzioni mantenute:** foto · SMS · chiamate · Bluetooth · NFC · diagnostica remota · hotspot · XperiaParts. Nessun GApps.

> Unita': **MB decimali** (byte ÷ 1.000.000).

---

## 1. Processo di build (unico)
Il pacchetto si produce con un solo comando, uguale su entrambi gli OS: `bash TOOLS/build-rom.sh <zip-sorgente>` (macOS) oppure `TOOLS\build-rom.cmd <zip-sorgente>` (Windows). In sequenza: estrazione OTA → `brotli -d` + `sdat2img` → **debloat completo** (unica passata) → APK del manager KSU in `/system/etc/ksu/` + AlphaInventor + `build.prop` → FBE off in `fstab.lilac` → `e2fsck -fyD` → `resize2fs -M` → `img2simg`/`img2sdat`/`brotli` → staging + zip. Il boot non viene modificato.

## 2. Root — KernelSU-Next
**La ROM ha gia' il root perche' il driver KernelSU-Next e' compilato dentro il kernel della sorgente.** La variante `-KSU` di justinlin099 e' costruita integrando il driver nell'albero del kernel (`drivers/kernelsu/`), non caricandolo a runtime e non patchando il `boot.img`: verificato con `grep -a` sul kernel decompresso (simboli `drivers/kernelsu/{hook,infra,policy}/*.c`, `/data/adb/ksud`, tag `v3.2.0-legacy`, versione **33132**, hook via **Kprobes**). Il `boot.img` si flasha quindi **invariato**: non c'e' niente da patchare, e su un kernel non-GKI il driver non sarebbe comunque aggiungibile a un boot prebuilt — va integrato nei sorgenti e ricompilato.
Quello che manca al primo avvio non e' il root ma la **UI di gestione**: il Manager (app) che parla col driver e amministra l'allowlist per-app. La sua firma e' quella **ufficiale** KernelSU-Next (cert 998 B, sha256 `79e5901…` = default upstream), quindi nessun problema di autorizzazione.
Il Manager **non e' pre-installato**: l'APK sta in `/system/etc/ksu/` e va installato a mano al primo boot. Il driver cerca il manager solo in `/data/app` (`search_manager("/data/app", 2)`), quindi un manager in `/system/app` non viene mai riconosciuto — l'app segnala "i kernel non-GKI non sono supportati" — e con versionCode maggiore fa anche rollback dell'installazione utente al reboot. Versione **obbligatoria v3.2.0 (33129)**: la v3.3.0 pretende driver >= 33188.
⚠️ `ksud` non e' nel ramdisk del boot.img: il root per-app funziona, il **mount dei moduli KSU no**.

## 3. Componenti del pacchetto
| File | Dimensione | Ruolo |
|---|--:|---|
| `system.new.dat.br` | 698.598.190 B (~666 MB) | system debloatato (brotli), include `/system/etc/ksu/KernelSU_Next_v3.2.0_33129-release.apk` |
| `vendor.new.dat.br` | 160,7 MB | vendor invariato |
| `boot.img` | 18,6 MB | boot KernelSU invariato |
| **`.zip` totale** | **879.175.225 B (~838 MB)** | |

Non incluso: `recovery.img` stock (la ROM non lo re-flasha) e `twrp.img` (l'updater-script di questo pacchetto flasha solo system+vendor+boot; la TWRP va scritta a parte su FOTAKernel, dove resta permanente).

## 4. Dimensioni e risparmio
| Elemento | Sorgente | Appliance | Δ |
|---|--:|--:|--:|
| `system.new.dat.br` | 835,9 MB | 698,6 MB | −137,3 MB |
| `system.img` (raw ext4) | 5.242,9 MB | 1.686,3 MB | −3.556,6 MB |
| `vendor` | 160,7 MB | 160,7 MB | 0 |

Rimozione in-place (debugfs): **671 file + 220 directory** (~339 MB nel filesystem), poi `resize2fs -M` compatta l'immagine.

## 5. Cosa viene rimosso (insieme unico)
- **App (59)**: fotogallery/orologio/calendario/calcolatrice/registratore/lettore musicale (Gallery2, DeskClock, Etar, ExactCalculator, Camelot, Recorder, Twelve, Backgrounds, Glimpse, PhotoTable, LocalContactsBackup), stampa (PrintSpooler, PrintRecommendationService, BuiltInPrintService), backup/enterprise (Seedvault, LocalTransport, SharedStorageBackup, ManagedProvisioning, dpmserviceapp, BackupRestoreConfirmation), wallpaper/temi (LiveWallpapersPicker, WallpaperBackup, ThemePicker, ThemesStub, CustomizationSelector, Backgrounds), Jelly (browser), Contacts (UI), SetupWizard, EmergencyInfo/CellBroadcastLegacyApp, StorageManager, SettingsIntelligence, AccessibilityMenu, AudioFX, FlipFlap, QuickAccessWallet, AvatarPicker, DeviceAsWebcam, DynamicSystemInstallationService, CalendarProvider, CallLogBackup, Stk/SimAppDialog, BasicDreams, BluetoothMidiService, BookmarkProvider, EasterEgg, HTMLViewer, Updater, Profiles, embms, CertInstaller, CompanionDeviceManager, DownloadProviderUi, UserDictionaryProvider, VpnDialogs, E2eeContactKeysProvider, StatementService, ONS.
- **Overlay (temi/icone/font/trasparenze/cutout + RRO orfani)**: 24× IconPack, 7× IconShape, 5× DisplayCutoutEmulation, Font Lato/Rubik/NotoSerifSource, LineageBlackTheme, TransparentNavigationBar, NotesRoleEnabled, YoshinoSetupWizardOverlay, RRO delle app rimosse.
- **Font**: si mantengono 10 sans standard (Roboto-Regular, RobotoFlex-Regular, RobotoStatic-Regular, DroidSans, DroidSans-Bold, DroidSansMono, AndroidClock, NotoColorEmoji, NotoSansSymbols-Regular-Subsetted + Subsetted2); rimossi CJK/serif/script non-latini.
- **Audio**: un file per tipo (ringtone `Orion.ogg`, notifica `pixiedust.ogg`, sveglia `Alarm_Beep_01.ogg`); mantenuti gli effetti UI. **Nessuna bootanimation** (rimosse `bootanimation.zip` e `bootanimation-dark.zip`).
- **Orfani** permissions/sysconfig delle app rimosse.

## 6. Componenti mantenuti
Aperture + ApertureLensLauncher (foto) · messaging + MmsService + WAPPushManager (SMS/MMS) · Dialer + Telecom + TeleService + ims + ImsServiceEntitlement + CarrierConfig + imssettings + QtiTelephonyService + qcrilmsgtunnel (chiamate/VoLTE) · Bluetooth · NFC (Tag + SecureElement) · webview · LatinIME · TrebuchetQuickStep · DeviceDiagnostics + Shell/ADB · NetworkStack + CaptivePortalLogin (hotspot) · SystemUI · Settings · LineageParts · **XperiaParts** · provider essenziali (Contacts/Telephony/Download/ExternalStorage/MediaProviderLegacy) · PackageInstaller · SoundPicker · DocumentsUI · MtpService · **KernelSU-Next Manager**.

## 7. build.prop
```
ro.product.locale=en-US
persist.sys.usb.config=mtp,adb            # MTP default + ADB (diagnostica)
net.tethering.noprovisioning=true         # hotspot senza check operatore
ro.storage_manager.enabled=false          # StorageManager assente
ro.setupwizard.mode=DISABLED              # device provisioned, nessun wizard
ro.config.ringtone=Orion.ogg
ro.config.notification_sound=pixiedust.ogg
ro.config.alarm_alert=Alarm_Beep_01.ogg
```
Riscritto in-place preservando label SELinux (26 byte), mode 0600, uid/gid 0.

## 8. Animazioni disattivate
Modulo `appliance_tweaks-ksu.zip` (`service.sh`): a ogni boot imposta `window/transition/animator_animation_scale=0` e `device_provisioned=1`/`user_setup_complete=1`. Da installare una volta dal Manager KSU.

## 9. Non fattibili (limiti hardware/OTA)
- **Undervolt −5%**: msm8998 usa CPR (voltaggio adattivo in hardware); il kernel non espone sysfs di voltaggio → richiederebbe ricompilare il kernel.
- **Ripartizionamento system→userdata**: le partizioni sono fisse nel GPT (non incluso nell'OTA); `block_image_update` scrive dentro la partizione esistente. Richiede editare il GPT sul device (rischioso, azzera /data, richiede adiacenza system/userdata). `resize2fs -M` riduce solo il filesystem.

## 10. Flash
```
adb reboot recovery                 # verifica firma disattivata
adb sideload lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip
# flasha: system(debloat) + vendor + boot(KSU) + TWRP su FOTAKernel ; /data azzerabile
# primo boot: lingua EN, nessun wizard. Root: apri "KernelSU Next" (pre-installata);
# installa appliance_tweaks-ksu.zip come modulo per disattivare le animazioni.
```
Verifica: `adb shell su -c id` (uid=0, via KSU) · `pm list packages | grep -iE "jelly|gallery|deskclock|setupwizard"` (vuoto).

## 11. Note operative
- Rigenerabile in un unico comando: `bash TOOLS/build-rom.sh <zip-sorgente>` / `TOOLS\build-rom.cmd <zip-sorgente>` (sorgente online: release justinlin099). Dettagli e caveat in `.claude/memory/`.
- Recovery: nella root del progetto c'e' `twrp-3.7.1_12-0-20250728-lilac.img` (base Android 12), verificata avviabile da FOTAKernel (`product:twrp_lilac`, shell root). Si integra nello zip con `--twrp <img>`. Non esistono OrangeFox/PitchBlack per lilac.
