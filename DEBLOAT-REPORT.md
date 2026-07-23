# Report — LineageOS 22.2 (lilac) → appliance hotspot · root KernelSU

---
## ⭐ v2 — Ricostruzione su macOS (23/07/26) · correzione crash

Rebuild da ROM **pristina** (`~/Downloads/lineage-22`) su macOS con debugfs Homebrew (e2fsprogs 1.47.4). Diagnosi eseguita sul device reale via `adb` + `logcat`.

**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v2.zip` (root progetto) — **~844 MB** · non firmato · flash via **TWRP**.

### Cause radice individuate (non era "debloat eccessivo")
- **Settings/Launcher/DocumentsUI si chiudevano** → `SettingsHomepageActivity: "Device is not provisioned, exiting"`. Il debloat aveva rimosso **LineageSetupWizard** + `ro.setupwizard.mode=DISABLED`, ma `device_provisioned`/`user_setup_complete` (runtime) non venivano mai impostati: dovevano essere settati dal modulo KSU, **mai installato perché KSU crashava**. Verificato dal vivo: impostando i flag via `settings put`, Settings si apre.
- **KernelSU-Next crash** → `UnsatisfiedLinkError: libkernelsu.so not found`: `install_sysapp.py` copiava solo l'APK, senza estrarre le `.so` native in `lib/arm64/`.
- **Camera `Available cameras: 0`** → HAL vendor `vendor.somc.hardware.camera.provider@1.0-service` in esecuzione ma 0 sensori: livello **kernel/vendor**, fuori da `/system`. **Fuori scope** (serve root per diagnosi dmesg).
- **Bootanimation "android" lampeggiante** → fallback stock di SurfaceFlinger quando manca `bootanimation.zip`.

### Modifiche v2 rispetto alla v1
- **Debloat più prudente**: ripristinati **LineageSetupWizard** (+ overlay Yoshino + privapp whitelist + RRO), **CertInstaller**, **CompanionDeviceManager**, **DownloadProviderUi**. Tenuti **DocumentsUI** (picker SAF) e **LineageParts** (contiene Trust — non isolabile). 655 file + 207 dir rimossi.
- **Fix KSU**: Manager installato come system app **con `lib/arm64/{libkernelsu,libksud,libadbroot,libandroidx.graphics.path}.so`** (label `system_file`).
- **AlphaInventor File Manager** aggiunto come system app in `/system/app/AlphaFileManager`.
- **build.prop**: `ro.storage_manager.enabled=false`, suoni default, **`debug.sf.nobootanimation=1`** (spegne il fallback). **Nessun** `setupwizard.mode=DISABLED` (wizard ripristinato → provisioning automatico al primo boot).
- **vendor.img**: rimosso `fileencryption=ice` dal `/vendor/etc/fstab.lilac` → **device encryption disabilitata** (richiede **wipe/format di /data**).

### Flash v2
1. Recovery **TWRP** (zip non firmato).
2. **Wipe → Format Data** (obbligatorio: encryption disabilitata; azzera anche lo stato sporco del primo boot v1).
3. `adb sideload lineage-...-v2.zip` (flasha system+vendor+boot).
4. Primo boot: parte **LineageSetupWizard** → completa il setup (imposta `device_provisioned`) → Settings e le altre app si aprono. Nessuna bootanimation (schermo nero in boot = atteso).
5. Apri **KernelSU-Next**: ora si avvia. ⚠️ Se dà "manager non autorizzato" è il problema di firma del kernel (vedi §2), non il crash risolto qui.

### Toolchain v2 (macOS)
`TOOLS/appliance_system_macos.py` (debloat+KSU+AlphaInventor+build.prop via debugfs brew) · `sdat2img.py`/`img2simg.py`/`img2sdat.py` · `brotli`/`e2fsprogs` Homebrew. Immagini intermedie in `EXTRACTED/` (gitignored).

---


**Dispositivo:** Sony Xperia XZ1 Compact (`lilac`) · Android 15 / SDK 35 · kernel **4.4.302-JustinLin099** (msm8998, 2SI, non-GKI) con **KernelSU-Next integrato**
**Sorgente:** `lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip` (build justinlin099, variante KSU, firmata)
**Pacchetto prodotto:** `C:\xz\lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip` — **~906,6 MB** · non firmato · `adb sideload`
**Modulo:** `C:\xz\appliance_tweaks-ksu.zip` (+ copia in `A:\xz`) · **Script/tool:** `A:\xz\TOOLS\`
**Funzioni mantenute:** foto · SMS · chiamate · Bluetooth · NFC · diagnostica remota · hotspot · XperiaParts. Nessun GApps.

> Unita': **MB decimali** (byte ÷ 1.000.000).

---

## 1. Processo di build (unico)
Il pacchetto si produce con un solo processo: `bash A:\xz\TOOLS\BUILD_ROM.sh <zip-sorgente>`. In sequenza: estrazione OTA → `brotli -d` + `sdat2img` → **debloat completo** (`debloat.py`, unica passata) → `e2fsck -fyD` → `apply_buildprop.py` → pre-install Manager KSU (`install_sysapp.py`) → `resize2fs -M` → `img2simg`/`img2sdat`/`brotli` → assemblaggio zip (`assemble_zip.sh`). Boot e vendor non vengono modificati.

## 2. Root — KernelSU-Next
Root fornito da **KernelSU-Next integrato nel kernel** della sorgente. Il `boot.img` viene flashato invariato (nessun Magisk). Il **Manager KernelSU-Next v3.3.0** e' pre-installato come app di sistema in `/system/app/KernelSUNext/` (mode 0644, label `u:object_r:system_file:s0`) ed e' presente al primo avvio anche con `/data` azzerato; l'APK e' incluso anche nella root dello zip.
⚠️ Il Manager funziona se il kernel usa la firma manager ufficiale KernelSU-Next; in caso di "manager non autorizzato" serve la versione con cui e' stato compilato il kernel. Magisk non e' usato (root alternativo isolato in `TOOLS\MAGISK\`, solo per boot senza KSU).

## 3. Componenti del pacchetto
| File | Dimensione | Ruolo |
|---|--:|---|
| `system.new.dat.br` | ~686,6 MB | system debloatato (brotli) |
| `vendor.new.dat.br` | 160,7 MB | vendor invariato |
| `boot.img` | 18,6 MB | boot KernelSU invariato |
| `twrp.img` | 35,2 MB | TWRP 3.7.0 → FOTAKernel |
| `KernelSU-Next-v3.3.0.apk` | 10,2 MB | Manager root |
| `appliance_tweaks-ksu.zip` | <0,1 MB | modulo animazioni/provisioning |
| **`.zip` totale** | **~906,6 MB** | |

Non incluso: `recovery.img` stock (la ROM non lo re-flasha; l'updater-script scrive TWRP su FOTAKernel, che resta permanente).

## 4. Dimensioni e risparmio
| Elemento | Sorgente | Appliance | Δ |
|---|--:|--:|--:|
| `system.new.dat.br` | 835,9 MB | ~686,6 MB | ~−149 MB |
| `system.img` (raw ext4) | 5.242,9 MB | ~1.655 MB | ~−3.588 MB |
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
Modulo `appliance_tweaks-ksu.zip` (`service.sh`): a ogni boot imposta `window/transition/animator_animation_scale=0` e `device_provisioned=1`/`user_setup_complete=1`. Formato Magisk, compatibile KernelSU-Next; da installare una volta dal Manager KSU.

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
- Deliverable in `C:\xz` (area di lavoro cancellabile): spostarlo prima di eliminarla, oppure rigenerarlo con `BUILD_ROM.sh`.
- Rigenerabile in un unico processo: `bash A:\xz\TOOLS\BUILD_ROM.sh <zip-sorgente>` (sorgente online: release justinlin099). Dettagli e caveat in `A:\xz\.claude\memory\`.
- Recovery: TWRP 3.7.0_9-0 (ultima ufficiale per lilac). In `A:\xz` c'e' anche `twrp-3.6.2_12-0-20221002-lilac.img` (base Android 12, con decrypt FBE) come opzione da testare. Non esistono OrangeFox/PitchBlack per lilac.
