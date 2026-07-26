#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
COSA modificare nelle immagini per la ROM appliance-hotspot lilac. Unica fonte
di verita' delle liste di debloat: usata dalla build su macOS e su Windows
(il COME sta in rom_toolchain.py, l'ORCHESTRAZIONE in rom_build.py).

system.img:
  1) DEBLOAT PRUDENTE - rimuove app/overlay/font/audio/bootanimation/orfani, MA
     mantiene i componenti la cui rimozione rompeva funzioni:
       - LineageSetupWizard (+overlay Yoshino +privapp whitelist +rro): il wizard
         imposta device_provisioned al primo boot -> senza di lui Settings esce
         ("Device is not provisioned").
       - CertInstaller, CompanionDeviceManager, DownloadProviderUi: margine di
         sicurezza per certificati/Bluetooth companion/Storage Access Framework.
       - DocumentsUI e LineageParts restano (mai stati in lista).
  2) MANAGER KSU - l'APK viene depositato in /system/etc/ksu/ e va installato
     manualmente al primo boot (dal file manager). NON va messo in /system/app:
     il driver cerca il manager solo in /data/app (throne_tracker:
     search_manager("/data/app", 2)), quindi un manager system-app non viene mai
     riconosciuto e l'app segnala "kernel non-GKI non supportato". Inoltre un
     APK di sistema con versionCode piu' alto fa rollback dell'installazione
     utente al reboot. Versione OBBLIGATORIA v3.2.0 (33129): il driver nel
     kernel e' v3.2.0-legacy (33132) e il manager v3.3.0 pretende >= 33188.
  3) AlphaInventor File Manager - installato come system app.
  4) build.prop - storage_manager=false, suoni di default, debug.sf.nobootanimation=1
     (spegne il fallback "android" di SurfaceFlinger). NIENTE setupwizard.mode=DISABLED
     (il wizard e' ripristinato).

vendor.img:
  5) fstab.lilac - rimuove `,fileencryption=ice` dalla riga /data (FBE Qualcomm
     ICE). Richiede **format /data** al flash.

Cancellazione/scrittura IN-PLACE: preserva permessi, uid/gid e label SELinux dei
file rimanenti; ai file aggiunti applica mode/uid/gid/label corretti.

@since 23/07/26 Mattia Alesi (riscritto cross-platform il 26/07/26)
"""
import os
import re

from rom_toolchain import CTX_SYSTEM, CTX_VENDOR_CONFIG, ToolchainError

# ============================================================================
#  TARGET DI RIMOZIONE
# ============================================================================
APP_DIRS = [
    # --- /system/app ---  (CertInstaller e CompanionDeviceManager RIPRISTINATI)
    "/system/app/BasicDreams", "/system/app/BluetoothMidiService",
    "/system/app/BookmarkProvider", "/system/app/EasterEgg",
    "/system/app/HTMLViewer", "/system/app/PrintRecommendationService",
    "/system/app/PrintSpooler", "/system/app/SimAppDialog",
    "/system/app/Stk", "/system/app/WallpaperBackup",
    # --- /system/priv-app ---  (DownloadProviderUi RIPRISTINATO)
    "/system/priv-app/AvatarPicker", "/system/priv-app/BuiltInPrintService",
    "/system/priv-app/CalendarProvider", "/system/priv-app/CallLogBackup",
    "/system/priv-app/DeviceAsWebcam", "/system/priv-app/DynamicSystemInstallationService",
    "/system/priv-app/LiveWallpapersPicker", "/system/priv-app/LocalTransport",
    "/system/priv-app/ManagedProvisioning", "/system/priv-app/SharedStorageBackup",
    "/system/priv-app/CellBroadcastLegacyApp",
    "/system/priv-app/UserDictionaryProvider", "/system/priv-app/VpnDialogs",
    "/system/priv-app/BackupRestoreConfirmation", "/system/priv-app/E2eeContactKeysProvider",
    "/system/priv-app/StatementService", "/system/priv-app/ONS",
    # --- /system/product/app ---
    "/system/product/app/Backgrounds", "/system/product/app/Camelot",
    "/system/product/app/DeskClock", "/system/product/app/Etar",
    "/system/product/app/ExactCalculator", "/system/product/app/Gallery2",
    "/system/product/app/Glimpse", "/system/product/app/LocalContactsBackup",
    "/system/product/app/PhotoTable", "/system/product/app/Recorder",
    "/system/product/app/ThemesStub", "/system/product/app/Twelve",
    "/system/product/app/Jelly",
    # --- /system/product/priv-app ---
    "/system/product/priv-app/SettingsIntelligence", "/system/product/priv-app/Contacts",
    # --- /system/system_ext/app ---
    "/system/system_ext/app/AccessibilityMenu", "/system/system_ext/app/Profiles",
    "/system/system_ext/app/embms",
    # --- /system/system_ext/priv-app ---  (LineageSetupWizard RIPRISTINATO)
    "/system/system_ext/priv-app/AudioFX", "/system/system_ext/priv-app/CustomizationSelector",
    "/system/system_ext/priv-app/FlipFlap", "/system/system_ext/priv-app/QuickAccessWallet",
    "/system/system_ext/priv-app/Seedvault", "/system/system_ext/priv-app/ThemePicker",
    "/system/system_ext/priv-app/Updater", "/system/system_ext/priv-app/dpmserviceapp",
    "/system/system_ext/priv-app/EmergencyInfo",
    "/system/system_ext/priv-app/StorageManager",
]

OVERLAY_BASE = "/system/product/overlay"
_ICON_PACKS = [f"IconPack{fam}{tgt}"
               for fam in ("Circular", "Filled", "Kai", "Rounded", "Sam", "Victor")
               for tgt in ("Android", "Launcher", "Settings", "SystemUI")]
_ICON_SHAPES = [f"IconShape{s}" for s in
                ("Pebble", "RoundedRect", "Square", "Squircle", "TaperedRect", "Teardrop", "Vessel")]
_CUTOUTS = [f"DisplayCutoutEmulation{c}" for c in ("Corner", "Double", "Hole", "Tall", "Waterfall")]
# NB: YoshinoSetupWizardOverlay e il RRO di LineageSetupWizard NON sono rimossi.
OVERLAY_ENTRIES = _ICON_PACKS + _ICON_SHAPES + _CUTOUTS + [
    "FontLato", "FontNotoSerifSource", "FontRubik",
    "LineageBlackTheme", "TransparentNavigationBar", "NotesRoleEnabled",
    "EmergencyInfo__lineage_lilac__auto_generated_rro_product.apk",
    "StorageManager__lineage_lilac__auto_generated_rro_product.apk",
    "FlipFlap__lineage_lilac__auto_generated_rro_product.apk",
    "ManagedProvisioning__lineage_lilac__auto_generated_rro_product.apk",
    "Updater__lineage_lilac__auto_generated_rro_product.apk",
    "GlimpseFrameworksBaseOverlay.apk",
]

FONTS_DIR = "/system/fonts"
FONTS_KEEP = {
    "Roboto-Regular.ttf", "RobotoFlex-Regular.ttf", "RobotoStatic-Regular.ttf",
    "DroidSans.ttf", "DroidSans-Bold.ttf", "DroidSansMono.ttf",
    "AndroidClock.ttf", "NotoColorEmoji.ttf",
    "NotoSansSymbols-Regular-Subsetted.ttf", "NotoSansSymbols-Regular-Subsetted2.ttf",
}

AUDIO_BASE = "/system/product/media/audio"
AUDIO_KEEP = {
    "ringtones": {"Orion.ogg"},
    "notifications": {"pixiedust.ogg"},
    "alarms": {"Alarm_Beep_01.ogg"},
}

# File singoli da rimuovere (bootanimation + orfani). NB: privapp_whitelist del
# setupwizard NON e' rimosso (wizard ripristinato).
SINGLE_FILES = [
    "/system/product/media/bootanimation.zip",
    "/system/product/media/bootanimation-dark.zip",
    "/system/media/bootanimation.zip",
    "/system/media/bootanimation-dark.zip",
    "/system/product/etc/permissions/com.android.contacts.xml",
    "/system/product/etc/permissions/org.lineageos.profiles.xml",
    "/system/system_ext/etc/permissions/com.android.emergency.xml",
    "/system/system_ext/etc/permissions/com.android.storagemanager.xml",
    "/system/system_ext/etc/permissions/embms.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.profiles.xml",
    "/system/system_ext/etc/permissions/android.software.theme_picker.xml",
    "/system/system_ext/etc/permissions/permissions_com.stevesoltys.seedvault.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.audiofx.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.flipflop.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.updater.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.jelly.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.jelly.xml",
    "/system/product/etc/sysconfig/com.android.deskclock_allowlist.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.etar.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.glimpse.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.twelve.xml",
    "/system/product/etc/sysconfig/org.lineageos.etar.allowlist.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.etar.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.glimpse.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.twelve.xml",
    "/system/system_ext/etc/sysconfig/allowlist_com.stevesoltys.seedvault.xml",
]

# ============================================================================
#  AGGIUNTE
# ============================================================================
KSU_DIR = "/system/etc/ksu"
ALPHA_DIR = "/system/app/AlphaFileManager"
BUILD_PROP = "/system/build.prop"
VENDOR_FSTAB = "/vendor/etc/fstab.lilac"

BUILDPROP_APPEND = """\
####################################
# Appliance-hotspot (Mattia Alesi)
####################################
# Suoni di default -> unico file mantenuto per tipo
ro.config.ringtone=Orion.ogg
ro.config.notification_sound=pixiedust.ogg
ro.config.alarm_alert=Alarm_Beep_01.ogg
# Nessuna bootanimation: spegne anche il fallback "android" di SurfaceFlinger
debug.sf.nobootanimation=1
"""


def assert_pristine(tc, img):
    """L'editing NON e' idempotente (mkdir/write incondizionati, build.prop
    appesa): rifiuta un'immagine gia' processata."""
    for marker in (KSU_DIR, ALPHA_DIR):
        if tc.exists(img, marker):
            raise ToolchainError(
                f"{marker} esiste gia': immagine gia' processata. "
                "Riparti dallo zip OTA pristino.")


def build_removals(tc, img, log=print):
    """(rm_files, rmdir_dirs) da rimuovere, in ordine sicuro."""
    rm_files, rmdir_dirs = [], []

    def schedule_dir(d):
        if not tc.exists(img, d):
            log(f"  [skip] assente: {d}")
            return
        f, sub = tc.walk(img, d)
        rm_files.extend(f)
        rmdir_dirs.extend(sub)
        rmdir_dirs.append(d)

    log("== App dirs ==")
    for d in APP_DIRS:
        schedule_dir(d)

    log("== Overlay ==")
    for name in OVERLAY_ENTRIES:
        full = f"{OVERLAY_BASE}/{name}"
        if name.endswith(".apk"):
            if tc.exists(img, full):
                rm_files.append(full)
            else:
                log(f"  [skip] assente: {full}")
        else:
            schedule_dir(full)

    log("== Font (sans-only) ==")
    kept = 0
    for _mode, name in tc.ls_entries(img, FONTS_DIR):
        if name in FONTS_KEEP:
            kept += 1
            continue
        rm_files.append(f"{FONTS_DIR}/{name}")
    log(f"  font mantenuti: {kept} (attesi {len(FONTS_KEEP)})")

    log("== Audio (1 per tipo) ==")
    for sub, keep in AUDIO_KEEP.items():
        base = f"{AUDIO_BASE}/{sub}"
        if not tc.exists(img, base):
            log(f"  [skip] assente: {base}")
            continue
        for _mode, name in tc.ls_entries(img, base):
            if name not in keep:
                rm_files.append(f"{base}/{name}")

    log("== File singoli ==")
    for f in SINGLE_FILES:
        if tc.exists(img, f):
            rm_files.append(f)
        else:
            log(f"  [skip] assente: {f}")

    return rm_files, rmdir_dirs


def _rewrite_buildprop(tc, img, log=print):
    orig = os.path.join(tc.work, "build.prop.orig")
    if os.path.exists(orig):
        os.remove(orig)
    tc.read_file(img, BUILD_PROP, orig)
    text = open(orig, "r", encoding="utf-8", newline="\n").read()
    if "ro.storage_manager.enabled=true" in text:
        text = text.replace("ro.storage_manager.enabled=true",
                            "ro.storage_manager.enabled=false")
    if "debug.sf.nobootanimation" in text:
        log("  [skip] build.prop gia' modificata")
        return
    if "# end of file" in text:
        text = text.replace("# end of file", BUILDPROP_APPEND + "# end of file")
    else:
        text = text.rstrip("\n") + "\n" + BUILDPROP_APPEND
    new = os.path.join(tc.work, "build.prop.new")
    open(new, "w", encoding="utf-8", newline="\n").write(text)
    tc.dbg(img, f"rm {BUILD_PROP}", write=True)
    tc.write_file(img, new, BUILD_PROP, mode="0100600", ctx=CTX_SYSTEM)
    log("  build.prop riscritta (mode 0600)")


def apply_system(tc, img, ksu_apk, alpha_apk, dry_run=False, log=print):
    """Debloat + aggiunte su system.img. Ritorna il numero di file rimossi."""
    for p, what in ((ksu_apk, "APK manager KernelSU"), (alpha_apk, "APK file manager")):
        if not os.path.isfile(p):
            raise ToolchainError(f"{what} non trovato: {p}")
    assert_pristine(tc, img)

    rm_files, rmdir_dirs = build_removals(tc, img, log)
    log(f"\n  file da rm: {len(rm_files)} | dir da rmdir: {len(rmdir_dirs)}")
    if dry_run:
        log("  [DRY-RUN] nessuna modifica a system.img")
        return len(rm_files)

    r = tc.dbg_batch(img, [f"rm {p}" for p in rm_files] +
                          [f"rmdir {p}" for p in rmdir_dirs], tag="removals")
    for line in r.stdout.splitlines():
        if "error" in line.lower():
            log("   " + line)

    log(f"  APK manager -> {KSU_DIR}/{os.path.basename(ksu_apk)}")
    tc.write_file(img, ksu_apk, f"{KSU_DIR}/{os.path.basename(ksu_apk)}")
    log(f"  file manager -> {ALPHA_DIR}/AlphaFileManager.apk")
    tc.write_file(img, alpha_apk, f"{ALPHA_DIR}/AlphaFileManager.apk")
    _rewrite_buildprop(tc, img, log)
    return len(rm_files)


def apply_vendor(tc, img, dry_run=False, log=print):
    """Disattiva la File Based Encryption nella riga /data di fstab.lilac."""
    if not tc.exists(img, VENDOR_FSTAB):
        log(f"  [skip] {VENDOR_FSTAB} assente")
        return False
    local = os.path.join(tc.work, "fstab.lilac")
    if os.path.exists(local):
        os.remove(local)
    tc.read_file(img, VENDOR_FSTAB, local)
    text = open(local, "r", encoding="utf-8", newline="\n").read()
    if ",fileencryption=ice" not in text:
        log("  [skip] fileencryption gia' rimossa")
        return False
    mode = re.search(r"Mode:\s+0?(\d{3,4})", tc.dbg(img, f"stat {VENDOR_FSTAB}").stdout)
    mode = f"0100{mode.group(1)[-3:]}" if mode else "0100644"
    if dry_run:
        log("  [DRY-RUN] rimuoverei ',fileencryption=ice' da fstab.lilac")
        return True
    new = os.path.join(tc.work, "fstab.lilac.new")
    open(new, "w", encoding="utf-8", newline="\n").write(
        text.replace(",fileencryption=ice", ""))
    tc.dbg(img, f"rm {VENDOR_FSTAB}", write=True)
    tc.write_file(img, new, VENDOR_FSTAB, mode=mode, ctx=CTX_VENDOR_CONFIG)
    log(f"  fstab.lilac riscritta senza FBE (mode {mode})")
    return True
