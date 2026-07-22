#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Debloat di system.img (LineageOS 22.2 lilac) per appliance-hotspot, tramite
debugfs (Cygwin).

Un'unica esecuzione rimuove l'intero set non necessario: app, overlay
tema/icone/font, font non-sans, audio in eccesso, bootanimation, file orfani
(permissions/sysconfig). Le liste sotto sono l'insieme completo delle rimozioni.

Cancellazione IN-PLACE con debugfs: preserva permessi, uid/gid, capabilities e
label SELinux dei file rimanenti (nessun rebuild dell'ext4, nessun rischio di
bootloop da relabeling).

Uso:
    python debloat.py [IMG] [--dry-run|--apply]

@since 16/07/26 Mattia Alesi
"""
import subprocess, sys, os

# --- percorsi toolchain e2fsprogs (bundle self-contained: exe + DLL Cygwin) ---
CYG_BIN = r"C:\xz\e2fsprogs"
CYG_SBIN = r"C:\xz\e2fsprogs"
DEBUGFS = os.path.join(CYG_SBIN, "debugfs.exe")
WORKDIR = r"C:\xz\work"
os.makedirs(WORKDIR, exist_ok=True)

IMG = r"C:\xz\rom_extracted\system.img"
MODE = "--dry-run"
for a in sys.argv[1:]:
    if a in ("--dry-run", "--apply"):
        MODE = a
    else:
        IMG = a

ENV = dict(os.environ)
ENV["PATH"] = CYG_BIN + ";" + CYG_SBIN + ";" + ENV.get("PATH", "")

# ============================================================================
#  TARGET DI RIMOZIONE
# ============================================================================
# Directory-app da rimuovere per intero (APK + oat/vdex + lib).
# Lista UNICA e completa (da base pristina) per l'appliance-hotspot: applicata
# in un solo passaggio, senza distinzioni light/extreme.
APP_DIRS = [
    # --- /system/app ---
    "/system/app/BasicDreams", "/system/app/BluetoothMidiService",
    "/system/app/BookmarkProvider", "/system/app/EasterEgg",
    "/system/app/HTMLViewer", "/system/app/PrintRecommendationService",
    "/system/app/PrintSpooler", "/system/app/SimAppDialog",
    "/system/app/Stk", "/system/app/WallpaperBackup",
    "/system/app/CertInstaller", "/system/app/CompanionDeviceManager",
    # --- /system/priv-app ---
    "/system/priv-app/AvatarPicker", "/system/priv-app/BuiltInPrintService",
    "/system/priv-app/CalendarProvider", "/system/priv-app/CallLogBackup",
    "/system/priv-app/DeviceAsWebcam", "/system/priv-app/DynamicSystemInstallationService",
    "/system/priv-app/LiveWallpapersPicker", "/system/priv-app/LocalTransport",
    "/system/priv-app/ManagedProvisioning", "/system/priv-app/SharedStorageBackup",
    "/system/priv-app/CellBroadcastLegacyApp", "/system/priv-app/DownloadProviderUi",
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
    # --- /system/system_ext/priv-app ---
    "/system/system_ext/priv-app/AudioFX", "/system/system_ext/priv-app/CustomizationSelector",
    "/system/system_ext/priv-app/FlipFlap", "/system/system_ext/priv-app/QuickAccessWallet",
    "/system/system_ext/priv-app/Seedvault", "/system/system_ext/priv-app/ThemePicker",
    "/system/system_ext/priv-app/Updater", "/system/system_ext/priv-app/dpmserviceapp",
    "/system/system_ext/priv-app/EmergencyInfo", "/system/system_ext/priv-app/LineageSetupWizard",
    "/system/system_ext/priv-app/StorageManager",
]

# Overlay orfani in /system/product/overlay: mix di sottodirectory e file .apk.
OVERLAY_BASE = "/system/product/overlay"
_ICON_PACKS = [f"IconPack{fam}{tgt}"
               for fam in ("Circular", "Filled", "Kai", "Rounded", "Sam", "Victor")
               for tgt in ("Android", "Launcher", "Settings", "SystemUI")]
_ICON_SHAPES = [f"IconShape{s}" for s in
                ("Pebble", "RoundedRect", "Square", "Squircle", "TaperedRect", "Teardrop", "Vessel")]
_CUTOUTS = [f"DisplayCutoutEmulation{c}" for c in ("Corner", "Double", "Hole", "Tall", "Waterfall")]
OVERLAY_ENTRIES = _ICON_PACKS + _ICON_SHAPES + _CUTOUTS + [
    # temi / font / trasparenze (l'utente non li vuole)
    "FontLato", "FontNotoSerifSource", "FontRubik",
    "LineageBlackTheme", "TransparentNavigationBar", "NotesRoleEnabled",
    "YoshinoSetupWizardOverlay",
    # RRO auto-generati di app rimosse (orfani)
    "EmergencyInfo__lineage_lilac__auto_generated_rro_product.apk",
    "LineageSetupWizard__lineage_lilac__auto_generated_rro_product.apk",
    "StorageManager__lineage_lilac__auto_generated_rro_product.apk",
    "FlipFlap__lineage_lilac__auto_generated_rro_product.apk",
    "ManagedProvisioning__lineage_lilac__auto_generated_rro_product.apk",
    "Updater__lineage_lilac__auto_generated_rro_product.apk",
    "GlimpseFrameworksBaseOverlay.apk",
]

# Font: si TIENE solo questo set (sans standard + essenziali), il resto si rimuove.
FONTS_DIR = "/system/fonts"
FONTS_KEEP = {
    "Roboto-Regular.ttf", "RobotoFlex-Regular.ttf", "RobotoStatic-Regular.ttf",
    "DroidSans.ttf", "DroidSans-Bold.ttf", "DroidSansMono.ttf",
    "AndroidClock.ttf", "NotoColorEmoji.ttf",
    "NotoSansSymbols-Regular-Subsetted.ttf", "NotoSansSymbols-Regular-Subsetted2.ttf",
}

# Audio: tenere 1 file per tipo (ui/ intatto: sono effetti funzionali).
AUDIO_BASE = "/system/product/media/audio"
AUDIO_KEEP = {
    "ringtones": {"Orion.ogg"},
    "notifications": {"pixiedust.ogg"},
    "alarms": {"Alarm_Beep_01.ogg"},
}

# File singoli da rimuovere (bootanimation + orfani permissions/sysconfig).
SINGLE_FILES = [
    # bootanimation: eliminate del tutto (entrambe le varianti)
    "/system/product/media/bootanimation.zip",
    "/system/product/media/bootanimation-dark.zip",
    "/system/media/bootanimation.zip",
    "/system/media/bootanimation-dark.zip",
    # --- orfani permissions ---
    "/system/product/etc/permissions/com.android.contacts.xml",
    "/system/product/etc/permissions/org.lineageos.profiles.xml",
    "/system/system_ext/etc/permissions/com.android.emergency.xml",
    "/system/system_ext/etc/permissions/com.android.storagemanager.xml",
    "/system/system_ext/etc/permissions/embms.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.profiles.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.setupwizard.xml",
    "/system/system_ext/etc/permissions/android.software.theme_picker.xml",
    "/system/system_ext/etc/permissions/permissions_com.stevesoltys.seedvault.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.audiofx.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.flipflap.xml",
    "/system/system_ext/etc/permissions/privapp_whitelist_org.lineageos.updater.xml",
    # --- orfani sysconfig ---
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
    # NB: questo debugfs non gestisce i path tra virgolette -> path nudi (senza spazi).
    args = [DEBUGFS] + (["-w"] if write else []) + ["-R", cmd, IMG]
    return subprocess.run(args, capture_output=True, text=True, env=ENV)


def dbg_batch(cmd_lines):
    """Esegue una lista di comandi debugfs via file -f (una sola apertura FS)."""
    cf = os.path.join(WORKDIR, "dbg_cmds.txt")
    with open(cf, "w", newline="\n") as fh:
        fh.write("\n".join(cmd_lines) + "\n")
    cygcf = "/cygdrive/" + cf[0].lower() + cf[2:].replace("\\", "/")
    args = [DEBUGFS, "-w", "-f", cygcf, IMG]
    return subprocess.run(args, capture_output=True, text=True, env=ENV)


def exists(path):
    r = dbg(f'stat {path}')
    return "Inode:" in r.stdout and "File not found" not in r.stdout


def ls_entries(path):
    """Ritorna [(mode, name)] per una directory (esclusi . e ..)."""
    r = dbg(f'ls -l -p {path}')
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
    """Ritorna (files, dirs) sotto path; dirs in ordine figli-prima-dei-padri."""
    files, dirs = [], []
    for mode, name in ls_entries(path):
        full = f"{path}/{name}"
        if mode.startswith("04"):          # directory
            f, d = walk(full)
            files += f
            dirs += d
            dirs.append(full)
        else:                               # file o symlink
            files.append(full)
    return files, dirs


# ============================================================================
#  COSTRUZIONE LISTA COMANDI
# ============================================================================
def build_commands():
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


def main():
    print(f"IMG   = {IMG}")
    print(f"MODE  = {MODE}\n")
    rm_files, rmdir_dirs = build_commands()

    print(f"\n=== TOTALI ===")
    print(f"file da rm   : {len(rm_files)}")
    print(f"dir da rmdir : {len(rmdir_dirs)}")

    cmds = [f'rm {p}' for p in rm_files] + [f'rmdir {p}' for p in rmdir_dirs]

    listing = os.path.join(WORKDIR, "removal_list.txt")
    with open(listing, "w", newline="\n", encoding="utf-8") as fh:
        fh.write("# FILE (rm)\n" + "\n".join(rm_files) +
                 "\n\n# DIR (rmdir, bottom-up)\n" + "\n".join(rmdir_dirs) + "\n")
    print(f"lista completa salvata in: {listing}")

    if MODE == "--dry-run":
        print("\n[DRY-RUN] nessuna modifica applicata.")
        return

    print("\n[APPLY] esecuzione debugfs...")
    r = dbg_batch(cmds)
    errs = [l for l in r.stdout.splitlines()
            if ("not found" in l.lower() or "error" in l.lower()
                or "is a directory" in l.lower())]
    if errs:
        print("ATTENZIONE, messaggi:")
        for e in errs[:40]:
            print("  " + e)
    else:
        print("Cancellazioni completate senza errori segnalati.")


if __name__ == "__main__":
    main()
