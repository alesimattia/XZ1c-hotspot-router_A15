#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Modifica system.img (LineageOS 22.2 lilac) per appliance-hotspot su macOS,
tramite debugfs di Homebrew (e2fsprogs 1.47.x — `write` crea correttamente il
dirent, nessun workaround write+link necessario).

Un'unica esecuzione:
  1) DEBLOAT PRUDENTE  - rimuove app/overlay/font/audio/bootanimation/orfani, MA
     mantiene i componenti la cui rimozione rompeva funzioni:
       - LineageSetupWizard (+overlay Yoshino +privapp whitelist +rro): il wizard
         imposta device_provisioned al primo boot -> senza di lui Settings esce
         ("Device is not provisioned").
       - CertInstaller, CompanionDeviceManager, DownloadProviderUi: margine di
         sicurezza per certificati/Bluetooth companion/Storage Access Framework.
       - DocumentsUI e LineageParts restano (mai stati in lista).
  2) FIX KSU  - installa il Manager KernelSU-Next come system app CON le librerie
     native estratte in lib/arm64/ (il crash era `libkernelsu.so not found`).
  3) AlphaInventor File Manager  - installato come system app.
  4) build.prop  - storage_manager=false, suoni di default, debug.sf.nobootanimation=1
     (spegne il fallback "android" di SurfaceFlinger). NIENTE setupwizard.mode=DISABLED
     (il wizard e' ripristinato).

Cancellazione/scrittura IN-PLACE: preserva permessi, uid/gid e label SELinux dei
file rimanenti; ai file aggiunti applica mode/uid/gid/label corretti.

@since 23/07/26 Mattia Alesi
"""
import subprocess, sys, os

DEBUGFS = "/opt/homebrew/opt/e2fsprogs/sbin/debugfs"
ROOT = "/Users/alesimattia/Documents/PROGETTi/XZ1c-hotspot-router_A15"
IMG = os.path.join(ROOT, "EXTRACTED", "system.img")
WORK = "/private/tmp/claude-501/-Users-alesimattia-Documents-PROGETTi-XZ1c-hotspot-router-A15/07dd1423-c717-4731-9174-8ce168a3593e/scratchpad"

KSU_APK = os.path.join(ROOT, "TOOLS", "KernelSU-Next-v3.3.0.apk")
KSU_LIBDIR = os.path.join(WORK, "ksu_lib")          # .so arm64 gia' estratte
ALPHA_APK = os.path.join(ROOT, "com.alphainventor.filemanager_3.8.2-2103082_minAPI21(nodpi)_apkmirror.com.apk")

MODE = "--apply" if "--apply" in sys.argv[1:] else "--dry-run"
CTX_SYS = b"u:object_r:system_file:s0\x00"

# ============================================================================
#  TARGET DI RIMOZIONE  (lista debloat.py MENO i ripristini prudenti)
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
#  HELPER debugfs
# ============================================================================
def dbg(cmd, write=False):
    args = [DEBUGFS] + (["-w"] if write else []) + ["-R", cmd, IMG]
    return subprocess.run(args, capture_output=True, text=True)


def dbg_batch(cmd_lines):
    cf = os.path.join(WORK, "dbg_cmds.txt")
    with open(cf, "w", newline="\n") as fh:
        fh.write("\n".join(cmd_lines) + "\n")
    return subprocess.run([DEBUGFS, "-w", "-f", cf, IMG], capture_output=True, text=True)


def exists(path):
    r = dbg(f"stat {path}")
    return "Inode:" in r.stdout and "File not found" not in (r.stdout + r.stderr)


def ls_entries(path):
    r = dbg(f"ls -l -p {path}")
    out = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if not line.startswith("/"):
            continue
        p = line.split("/")
        if len(p) < 7:
            continue
        mode, name = p[2], p[5]
        if name in (".", "..", ""):
            continue
        out.append((mode, name))
    return out


def walk(path):
    files, dirs = [], []
    for mode, name in ls_entries(path):
        full = f"{path}/{name}"
        if mode.startswith("04"):
            f, d = walk(full)
            files += f
            dirs += d
            dirs.append(full)
        else:
            files.append(full)
    return files, dirs


# ============================================================================
#  RIMOZIONI
# ============================================================================
def build_removals():
    rm_files, rmdir_dirs = [], []

    def schedule_dir(d):
        if not exists(d):
            print(f"  [skip] assente: {d}")
            return
        f, sub = walk(d)
        rm_files.extend(f)
        rmdir_dirs.extend(sub)
        rmdir_dirs.append(d)

    print("== App dirs ==")
    for d in APP_DIRS:
        schedule_dir(d)

    print("== Overlay ==")
    for name in OVERLAY_ENTRIES:
        full = f"{OVERLAY_BASE}/{name}"
        if name.endswith(".apk"):
            if exists(full):
                rm_files.append(full)
            else:
                print(f"  [skip] assente: {full}")
        else:
            schedule_dir(full)

    print("== Font (sans-only) ==")
    kept = 0
    for mode, name in ls_entries(FONTS_DIR):
        if name in FONTS_KEEP:
            kept += 1
            continue
        rm_files.append(f"{FONTS_DIR}/{name}")
    print(f"  font mantenuti: {kept} (attesi {len(FONTS_KEEP)})")

    print("== Audio (1 per tipo) ==")
    for sub, keep in AUDIO_KEEP.items():
        base = f"{AUDIO_BASE}/{sub}"
        if not exists(base):
            print(f"  [skip] assente: {base}")
            continue
        for mode, name in ls_entries(base):
            if name in keep:
                continue
            rm_files.append(f"{base}/{name}")

    print("== File singoli ==")
    for f in SINGLE_FILES:
        if exists(f):
            rm_files.append(f)
        else:
            print(f"  [skip] assente: {f}")

    return rm_files, rmdir_dirs


# ============================================================================
#  AGGIUNTE (system app con label SELinux)
# ============================================================================
def ctx_file():
    p = os.path.join(WORK, "ctx_sys.bin")
    with open(p, "wb") as fh:
        fh.write(CTX_SYS)
    return p


def cmds_install_app(appdir, files):
    """files: lista di (src_locale, dest_rel). Crea appdir e sotto-dir, scrive
    i file con mode 0644, uid/gid 0, label system_file. Ritorna righe debugfs."""
    ctx = ctx_file()
    lines = []
    # crea appdir + TUTTE le directory intermedie (debugfs mkdir non crea i genitori)
    subdirs = {appdir}
    for _, rel in files:
        d = os.path.dirname(f"{appdir}/{rel}")
        while d and d.startswith(appdir):
            subdirs.add(d)
            if d == appdir:
                break
            d = os.path.dirname(d)
    # ordina per profondita' (padri prima)
    for d in sorted(subdirs, key=lambda x: x.count("/")):
        lines += [f"mkdir {d}", f"sif {d} mode 040755",
                  f"sif {d} uid 0", f"sif {d} gid 0",
                  f"ea_set -f {ctx} {d} security.selinux"]
    for src, rel in files:
        dest = f"{appdir}/{rel}"
        lines += [f"write {src} {dest}", f"sif {dest} mode 0100644",
                  f"sif {dest} uid 0", f"sif {dest} gid 0",
                  f"ea_set -f {ctx} {dest} security.selinux"]
    return lines


def cmds_ksu():
    libs = ["libkernelsu.so", "libksud.so", "libadbroot.so", "libandroidx.graphics.path.so"]
    files = [(KSU_APK, "KernelSUNext.apk")]
    for so in libs:
        files.append((os.path.join(KSU_LIBDIR, so), f"lib/arm64/{so}"))
    return cmds_install_app("/system/app/KernelSUNext", files)


def cmds_alpha():
    return cmds_install_app("/system/app/AlphaFileManager",
                            [(ALPHA_APK, "AlphaFileManager.apk")])


# ============================================================================
#  build.prop
# ============================================================================
BP = "/system/build.prop"
APPEND = """\
####################################
# Appliance-hotspot (Mattia Alesi) - 23/07/26
####################################
# Suoni di default -> unico file mantenuto per tipo
ro.config.ringtone=Orion.ogg
ro.config.notification_sound=pixiedust.ogg
ro.config.alarm_alert=Alarm_Beep_01.ogg
# Nessuna bootanimation: spegne anche il fallback "android" di SurfaceFlinger
debug.sf.nobootanimation=1
"""


def cmds_buildprop():
    dump = os.path.join(WORK, "bp_orig.prop")
    dbg(f"dump {BP} {dump}")
    text = open(dump, "r", encoding="utf-8", newline="\n").read()
    if "ro.storage_manager.enabled=true" in text:
        text = text.replace("ro.storage_manager.enabled=true",
                            "ro.storage_manager.enabled=false")
    if "# end of file" in text:
        text = text.replace("# end of file", APPEND + "# end of file")
    else:
        text = text.rstrip("\n") + "\n" + APPEND
    newbp = os.path.join(WORK, "bp_new.prop")
    open(newbp, "w", encoding="utf-8", newline="\n").write(text)
    ctx = ctx_file()
    return [f"rm {BP}", f"write {newbp} {BP}", f"sif {BP} mode 0100600",
            f"sif {BP} uid 0", f"sif {BP} gid 0",
            f"ea_set -f {ctx} {BP} security.selinux"]


# ============================================================================
def main():
    print(f"IMG  = {IMG}\nMODE = {MODE}\n")
    rm_files, rmdir_dirs = build_removals()
    rm_cmds = [f"rm {p}" for p in rm_files] + [f"rmdir {p}" for p in rmdir_dirs]

    add_cmds = cmds_ksu() + cmds_alpha() + cmds_buildprop()

    print(f"\n=== TOTALI ===")
    print(f"file da rm   : {len(rm_files)}")
    print(f"dir da rmdir : {len(rmdir_dirs)}")
    print(f"comandi aggiunta (KSU+Alpha+build.prop): {len(add_cmds)}")

    listing = os.path.join(WORK, "removal_list.txt")
    with open(listing, "w", newline="\n", encoding="utf-8") as fh:
        fh.write("# FILE (rm)\n" + "\n".join(rm_files) +
                 "\n\n# DIR (rmdir)\n" + "\n".join(rmdir_dirs) + "\n")
    print(f"lista salvata: {listing}")

    if MODE == "--dry-run":
        print("\n[DRY-RUN] nessuna modifica.")
        return

    print("\n[APPLY] rimozioni...")
    r = dbg_batch(rm_cmds)
    errs = [l for l in r.stdout.splitlines()
            if ("not found" in l.lower() or "error" in l.lower())]
    print(f"  rimozioni: {'OK' if not errs else str(len(errs))+' messaggi'}")
    for e in errs[:20]:
        print("   " + e)

    print("[APPLY] aggiunte (KSU + AlphaInventor + build.prop)...")
    r = dbg_batch(add_cmds)
    errs = [l for l in r.stdout.splitlines()
            if ("not found" in l.lower() or "error" in l.lower())]
    for e in errs[:20]:
        print("   " + e)
    print("  aggiunte completate.")


if __name__ == "__main__":
    main()
