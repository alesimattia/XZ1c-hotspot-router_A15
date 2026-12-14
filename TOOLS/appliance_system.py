#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
COSA modificare nelle immagini per la ROM appliance-hotspot lilac (LineageOS 23.2, Android 16).
Unica fonte di verità delle liste di debloat e delle aggiunte di base: il COME sta in
rom_toolchain.py, l'ORCHESTRAZIONE in rom_build.py, Tailscale in tailscale_system.py, il gateway
delle telecamere in imou_gateway.py.

system.img:
  1) DEBLOAT: app, overlay, font, suoni, bootanimation, componenti dello SO-02K (FeliCa) e file
     orfani. Restano fotocamera Sony con i suoi add-on, Jelly (login di Tailscale), XperiaParts,
     DocumentsUI, LineageParts. La procedura guidata è tolta: il provisioning lo fa il servizio
     appliance al primo avvio.
  2) MANAGER KSU in /system/etc/ksu/: il driver del kernel riconosce il manager solo in /data/app,
     quindi il servizio appliance lo installa da qui a ogni avvio se manca.
  3) SERVIZIO appliance (/system/etc/init/appliance.rc, /system/etc/appliance/): provisioning,
     impostazioni senza Google, adb root anche via TCP, hotspot e dati mobili sempre accesi.
  4) build.prop: ro.debuggable=1 (adb root), nessuna bootanimation nè procedura guidata, porta adb
     TCP; nel build.prop di product, che vince su quello di system, storage manager spento.

vendor.img (radice = partizione):
  5) componenti NFC dello SO-02K (CXD224x): sul G8441 il rilevamento ripiega sempre su NXP.
  6) /etc/fstab.lilac senza `fileencryption=ice` (salvo variante -fbe): richiede Format Data.

Cancellazione e scrittura IN-PLACE: preservano permessi, uid/gid e label SELinux dei file
rimanenti; i file aggiunti prendono la label della cartella che li ospita.
"""
import os

from rom_assets import Asset
from rom_toolchain import CTX_VENDOR_CONFIG, ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
APPLIANCE_SOURCE_DIR = os.path.join(TOOLS, "appliance")
TETHERCTL_DEX = os.path.join(TOOLS, "tetherctl", "tetherctl.dex")
LICENSES_DIR = os.path.join(TOOLS, "licenses")

# ============================================================================
#  ASSET
# ============================================================================
# Manager KernelSU-Next: il driver del kernel della 23.2 (fork sunplex07) riporta a ogni manager
# la sua versionCode, quindi va bene qualunque versione; la firma è quella ufficiale (0x3e6).
# L'APK è committato in TOOLS; l'URL resta come fonte e come ripiego se il file manca.
KSU_MANAGER = Asset(
    "ksu-manager",
    "https://github.com/KernelSU-Next/KernelSU-Next/releases/download/v3.4.2/"
    "KernelSU_Next_v3.4.2_33355-release.apk",
    "774a5511f7034a4930e881114e202319cbdc34c5aaaa5c7c6b6d2902364e4c58",
    "KernelSU_Next_v3.4.2_33355-release.apk",
    bundled_dir=TOOLS)
ASSETS = [KSU_MANAGER]

# ============================================================================
#  TARGET DI RIMOZIONE (system.img)
# ============================================================================
APP_DIRS = [
    # --- /system/app ---
    "/system/app/BasicDreams", "/system/app/BluetoothMidiService",
    "/system/app/BookmarkProvider", "/system/app/EasterEgg",
    "/system/app/HTMLViewer", "/system/app/PrintRecommendationService",
    "/system/app/PrintSpooler", "/system/app/SimAppDialog",
    "/system/app/Stk", "/system/app/WallpaperBackup",
    # --- /system/priv-app --- (VpnDialogs serviva solo all'app Tailscale, ora sostituita dal demone)
    "/system/priv-app/BuiltInPrintService", "/system/priv-app/CalendarProvider",
    "/system/priv-app/CallLogBackup", "/system/priv-app/DeviceAsWebcam",
    "/system/priv-app/DynamicSystemInstallationService", "/system/priv-app/LiveWallpapersPicker",
    "/system/priv-app/LocalTransport", "/system/priv-app/ManagedProvisioning",
    "/system/priv-app/SharedStorageBackup", "/system/priv-app/CellBroadcastLegacyApp",
    "/system/priv-app/UserDictionaryProvider", "/system/priv-app/BackupRestoreConfirmation",
    "/system/priv-app/E2eeContactKeysProvider", "/system/priv-app/ONS",
    "/system/priv-app/VpnDialogs",
    # --- /system/product/app --- (Jelly resta: browser per il login di Tailscale)
    "/system/product/app/Backgrounds", "/system/product/app/Camelot",
    "/system/product/app/DeskClock", "/system/product/app/Etar",
    "/system/product/app/ExactCalculator", "/system/product/app/Gallery2",
    "/system/product/app/Glimpse", "/system/product/app/PhotoTable",
    "/system/product/app/Recorder", "/system/product/app/ThemesStub",
    "/system/product/app/Twelve",
    # SO-02K: suite FeliCa / Osaifu-Keitai
    "/system/product/app/MobileFeliCaClient", "/system/product/app/MobileFeliCaMenuMainApp",
    "/system/product/app/MobileFeliCaSettingApp", "/system/product/app/MobileFeliCaWebPlugin",
    "/system/product/app/MobileFeliCaWebPluginBoot",
    # --- /system/product/priv-app ---
    "/system/product/priv-app/SettingsIntelligence", "/system/product/priv-app/Contacts",
    # --- /system/system_ext/app ---
    "/system/system_ext/app/AccessibilityMenu", "/system/system_ext/app/Profiles",
    "/system/system_ext/app/embms", "/system/system_ext/app/LocalContactsBackup",
    # --- /system/system_ext/priv-app --- (procedura guidata tolta: provisioning dal servizio)
    "/system/system_ext/priv-app/AudioFX", "/system/system_ext/priv-app/AvatarPicker",
    "/system/system_ext/priv-app/CustomizationSelector", "/system/system_ext/priv-app/EmergencyInfo",
    "/system/system_ext/priv-app/FlipFlap", "/system/system_ext/priv-app/LineageSetupWizard",
    "/system/system_ext/priv-app/QuickAccessWallet", "/system/system_ext/priv-app/Seedvault",
    "/system/system_ext/priv-app/StatementService", "/system/system_ext/priv-app/StorageManager",
    "/system/system_ext/priv-app/ThemePicker", "/system/system_ext/priv-app/Updater",
    "/system/system_ext/priv-app/dpmserviceapp",
] + [f"/system/system_ext/priv-app/SystemUIClocks-{clock}" for clock in
     ("BigNum", "Calligraphy", "Growth", "Inflate", "Metro", "NumOverlap", "Weather", "Words")]

# Cartelle intere che non sono app
EXTRA_DIRS = ["/system/etc/felica", "/system/product/etc/felica"]

OVERLAY_BASE = "/system/product/overlay"
# LilacClockPluginsOverlay (system_ext) resta: è l'allowlist dei plugin di SystemUI e contiene anche
# XperiaParts; i pacchetti degli orologi tolti semplicemente non vengono caricati.
OVERLAY_ENTRIES = [f"DisplayCutoutEmulation{c}" for c in
                   ("Corner", "Double", "Hole", "Tall", "Waterfall")] + [
    "FontNotoSerifSource", "FontGoogleSansFlex", "LineageBlackTheme",
    "TransparentNavigationBar", "NotesRoleEnabled", "DeskClockWidgetColorFix",
    "YoshinoSetupWizardOverlay",
    "EmergencyInfo__lineage_lilac__auto_generated_rro_product.apk",
    "StorageManager__lineage_lilac__auto_generated_rro_product.apk",
    "FlipFlap__lineage_lilac__auto_generated_rro_product.apk",
    "ManagedProvisioning__lineage_lilac__auto_generated_rro_product.apk",
    "Updater__lineage_lilac__auto_generated_rro_product.apk",
    "AvatarPicker__lineage_lilac__auto_generated_rro_product.apk",
    "LineageSetupWizard__lineage_lilac__auto_generated_rro_product.apk",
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
# Un suono per tipo: quello indicato come default dalla proprietà ro.config.* del build.prop di
# product, letto a build time. La cartella ui resta intera (un suono per evento di sistema).
AUDIO_DEFAULT_PROPS = {
    "ringtones": "ro.config.ringtone",
    "notifications": "ro.config.notification_sound",
    "alarms": "ro.config.alarm_alert",
}

SINGLE_FILES = [
    "/system/product/media/bootanimation.zip",
    "/system/product/media/bootanimation-dark.zip",
    # permessi e configurazioni orfani delle app tolte
    "/system/product/etc/permissions/com.android.contacts.xml",
    "/system/product/etc/permissions/org.lineageos.profiles.xml",
    "/system/product/etc/permissions/com.android.settings.intelligence.xml",
    "/system/system_ext/etc/permissions/com.android.emergency.xml",
    "/system/system_ext/etc/permissions/com.android.storagemanager.xml",
    "/system/system_ext/etc/permissions/embms.xml",
    "/system/system_ext/etc/permissions/android.software.theme_picker.xml",
    "/system/system_ext/etc/permissions/permissions_com.stevesoltys.seedvault.xml",
    "/system/system_ext/etc/permissions/AudioFX.xml",
    "/system/system_ext/etc/permissions/FlipFlap.xml",
    "/system/system_ext/etc/permissions/Updater.xml",
    "/system/system_ext/etc/permissions/com.android.statementservice.xml",
    "/system/system_ext/etc/permissions/LineageSetupWizard.xml",
    "/system/system_ext/etc/sysconfig/allowlist_com.stevesoltys.seedvault.xml",
    "/system/system_ext/etc/default-permissions/default-permissions_org.lineageos.updater.xml",
    "/system/system_ext/etc/init/init.lineage-updater.rc",
    "/system/product/etc/sysconfig/com.android.deskclock_allowlist.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.etar.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.glimpse.xml",
    "/system/product/etc/sysconfig/initial-package-stopped-states-org.lineageos.twelve.xml",
    "/system/product/etc/sysconfig/org.lineageos.etar.allowlist.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.etar.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.glimpse.xml",
    "/system/product/etc/sysconfig/preinstalled-packages-org.lineageos.twelve.xml",
    # SO-02K: FeliCa e configurazione NFC CXD224x lato system
    "/system/product/etc/felica_access.xml",
    "/system/product/etc/permissions/com.felicanetworks.felica.xml",
    "/system/product/etc/permissions/com.felicanetworks.felicaextra.xml",
    "/system/product/etc/permissions/com.felicanetworks.mfc.xml",
    "/system/product/etc/permissions/com.felicanetworks.mfm.main.xml",
    "/system/system_ext/etc/init/init.lilac-nfc-cfg.rc",
] + [f"/system/product/framework/{sub}com.felicanetworks.{lib}.{ext}"
     for lib in ("felica", "felicaextra")
     for sub, ext in (("", "jar"), ("oat/arm/", "odex"), ("oat/arm/", "vdex"),
                      ("oat/arm64/", "odex"), ("oat/arm64/", "vdex"))]

# ============================================================================
#  TARGET DI RIMOZIONE (vendor.img, radice = partizione) — SO-02K, controller NFC CXD224x
# ============================================================================
VENDOR_SINGLE_FILES = [
    "/bin/hw/android.hardware.nfc@1.1-service.cxd",
    "/lib/modules/sony_carillon_nfc.ko",
    "/etc/libnfc-cxd-224x02010010.conf",
    "/etc/libnfc-cxd-224x02310011.conf",
    "/etc/libnfc-cxd22xx.conf",
    "/etc/libnfc-nci-cxd224x.conf",
    "/firmware/cxd224x_firmware_ES1.0.bin",
    "/firmware/cxd224x_firmware_ES1.1.bin",
]
# Righe che citano il modulo tolto, da togliere dagli indici dei moduli
VENDOR_MODULE_INDEXES = ["/lib/modules/modules.dep", "/lib/modules/modules.alias"]
VENDOR_REMOVED_MODULE = "sony_carillon_nfc"
VENDOR_FSTAB_CANDIDATES = ["/etc/fstab.lilac", "/vendor/etc/fstab.lilac"]

# ============================================================================
#  AGGIUNTE
# ============================================================================
KSU_DIR = "/system/etc/ksu"
APPLIANCE_DIR = "/system/etc/appliance"
APPLIANCE_RC = "/system/etc/init/appliance.rc"
BUILD_PROP = "/system/build.prop"
PRODUCT_BUILD_PROP = "/system/product/etc/build.prop"

# (sorgente in TOOLS/appliance, destinazione, modo)
APPLIANCE_FILES = [
    ("appliance.sh", f"{APPLIANCE_DIR}/appliance.sh", "0100755"),
    ("common.sh", f"{APPLIANCE_DIR}/common.sh", "0100644"),
    ("appliance.env.example", f"{APPLIANCE_DIR}/appliance.env.example", "0100644"),
]

BUILDPROP_REPLACE = {"ro.debuggable=0": "ro.debuggable=1"}
BUILDPROP_APPEND = """\
####################################
# Appliance-hotspot
####################################
# Nessuna bootanimation: spegne anche il fallback "android" di SurfaceFlinger
debug.sf.nobootanimation=1
# Nessuna procedura guidata: il provisioning lo fa il servizio appliance
ro.setupwizard.mode=DISABLED
# adb anche su TCP per la gestione remota (accesso limitato dal firewall del servizio appliance)
persist.adb.tcp.port=5555
"""
PRODUCT_PROP_REPLACE = {"ro.storage_manager.enabled=true": "ro.storage_manager.enabled=false"}

# Ordine delle note di licenza in THIRD_PARTY_NOTICES.txt (file in TOOLS/licenses)
NOTICE_FILES = ["NOTICE-header.txt", "tailscale-LICENSE.txt", "go2rtc-LICENSE.txt",
                "curl-COPYING.txt", "curl-bundled-libraries.txt", "KernelSU-Next-LICENSE.txt",
                "Apache-2.0.txt", "LGPL-3.0.txt", "GPL-2.0.txt"]

MARKERS = (KSU_DIR, APPLIANCE_DIR)


def assert_pristine(tc, img):
    """L'editing NON è idempotente (mkdir/write incondizionati, build.prop appesa): rifiuta
    un'immagine già processata."""
    for marker in MARKERS + ("/system/etc/tailscale",):
        if tc.exists(img, marker):
            raise ToolchainError(
                f"{marker} esiste già: immagine già processata. Riparti dalla sorgente pristina.")


def _read_text(tc, img, path):
    local = os.path.join(tc.work, os.path.basename(path) + ".orig")
    if os.path.exists(local):
        os.remove(local)
    tc.read_file(img, path, local)
    return open(local, "r", encoding="utf-8", newline="\n").read()


def _prop_value(text, key):
    for line in text.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return None


def audio_keep(tc, img, log=print):
    """{sottocartella: {file da tenere}} dai default ro.config.* di product (ripiego system)."""
    texts = [_read_text(tc, img, p) for p in (PRODUCT_BUILD_PROP, BUILD_PROP) if tc.exists(img, p)]
    keep = {}
    for sub, key in AUDIO_DEFAULT_PROPS.items():
        value = next((v for v in (_prop_value(t, key) for t in texts) if v), None)
        if not value:
            raise ToolchainError(f"{key} non definita: impossibile scegliere il suono da tenere")
        keep[sub] = {value}
        log(f"  suono {sub}: {value}")
    return keep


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

    log("== App e cartelle ==")
    for d in APP_DIRS + EXTRA_DIRS:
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
    for sub, keep in audio_keep(tc, img, log).items():
        base = f"{AUDIO_BASE}/{sub}"
        if not tc.exists(img, base):
            log(f"  [skip] assente: {base}")
            continue
        names = [name for _mode, name in tc.ls_entries(img, base)]
        missing = keep - set(names)
        if missing:
            raise ToolchainError(f"suono di default assente in {base}: {', '.join(missing)}")
        rm_files.extend(f"{base}/{name}" for name in names if name not in keep)

    log("== File singoli ==")
    for f in SINGLE_FILES:
        if tc.exists(img, f):
            rm_files.append(f)
        else:
            log(f"  [skip] assente: {f}")

    return rm_files, rmdir_dirs


def rewrite_text_file(tc, img, path, replace=None, append=None, required=(), log=print):
    """Riscrive un file di testo dell'immagine con sostituzioni e un blocco in coda, conservando
    modo e label; prima di "# end of file" se presente. Le chiavi di required devono esistere."""
    text = _read_text(tc, img, path)
    for old in required:
        if old not in text:
            raise ToolchainError(f"{path}: riga attesa assente: {old}")
    for old, new in (replace or {}).items():
        text = text.replace(old, new)
    if append:
        if "# end of file" in text:
            text = text.replace("# end of file", append + "# end of file")
        else:
            text = text.rstrip("\n") + "\n" + append
    mode = tc.mode_of(img, path)
    ctx = tc.context_of(img, path)
    new = os.path.join(tc.work, os.path.basename(path) + ".new")
    open(new, "w", encoding="utf-8", newline="\n").write(text)
    tc.dbg(img, f"rm {path}", write=True)
    tc.write_file(img, new, path, mode=mode, ctx=ctx)
    log(f"  {path} riscritto (mode {mode[-4:]})")


def compose_notices(tc):
    """THIRD_PARTY_NOTICES.txt dai testi in TOOLS/licenses, nell'ordine di NOTICE_FILES."""
    parts = []
    for name in NOTICE_FILES:
        path = os.path.join(LICENSES_DIR, name)
        if not os.path.isfile(path):
            raise ToolchainError(f"testo di licenza mancante: {path}")
        parts.append(open(path, "r", encoding="utf-8").read().replace("\r\n", "\n").rstrip("\n"))
    out = os.path.join(tc.work, "THIRD_PARTY_NOTICES.txt")
    open(out, "w", encoding="utf-8", newline="\n").write(
        ("\n\n" + "=" * 78 + "\n\n").join(parts) + "\n")
    return out


def _install_appliance(tc, img, ksu_apk, log=print):
    """Manager KSU, servizio appliance, helper di tethering e note di licenza."""
    etc_ctx = tc.context_of(img, "/system/etc")
    init_ctx = tc.context_of(img, "/system/etc/init")
    log(f"  manager KSU -> {KSU_DIR}/{os.path.basename(ksu_apk)}")
    tc.write_file(img, ksu_apk, f"{KSU_DIR}/{os.path.basename(ksu_apk)}", ctx=etc_ctx)
    for source_name, dest, mode in APPLIANCE_FILES:
        source = tc.lf_copy(os.path.join(APPLIANCE_SOURCE_DIR, source_name), source_name)
        tc.write_file(img, source, dest, mode=mode, ctx=etc_ctx)
        log(f"  {dest} ({mode[-4:]})")
    tc.write_file(img, TETHERCTL_DEX, f"{APPLIANCE_DIR}/tetherctl.dex", ctx=etc_ctx)
    tc.write_file(img, compose_notices(tc), f"{APPLIANCE_DIR}/THIRD_PARTY_NOTICES.txt", ctx=etc_ctx)
    rc = tc.lf_copy(os.path.join(APPLIANCE_SOURCE_DIR, "appliance.rc"), "appliance.rc")
    tc.write_file(img, rc, APPLIANCE_RC, ctx=init_ctx)
    log(f"  {APPLIANCE_RC}, tetherctl.dex, THIRD_PARTY_NOTICES.txt")
    log(f"  etichette: {etc_ctx.rstrip(bytes(1)).decode()} / {init_ctx.rstrip(bytes(1)).decode()}")


def check_sources(ksu_apk):
    """File locali che la build incorpora: meglio fermarsi prima di toccare l'immagine."""
    needed = [ksu_apk, TETHERCTL_DEX, os.path.join(APPLIANCE_SOURCE_DIR, "appliance.rc")]
    needed += [os.path.join(APPLIANCE_SOURCE_DIR, s) for s, _d, _m in APPLIANCE_FILES]
    needed += [os.path.join(LICENSES_DIR, n) for n in NOTICE_FILES]
    missing = [p for p in needed if not os.path.isfile(p)]
    if TETHERCTL_DEX in missing:
        raise ToolchainError("tetherctl.dex mancante: lancia TOOLS/tetherctl/build_tetherctl.py")
    if missing:
        raise ToolchainError("file mancanti: " + ", ".join(missing))


def apply_system(tc, img, assets, dry_run=False, log=print):
    """Debloat + aggiunte di base su system.img. Ritorna il numero di file rimossi."""
    ksu_apk = assets[KSU_MANAGER.name]
    check_sources(ksu_apk)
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

    _install_appliance(tc, img, ksu_apk, log)
    rewrite_text_file(tc, img, BUILD_PROP, BUILDPROP_REPLACE, BUILDPROP_APPEND,
                      required=list(BUILDPROP_REPLACE), log=log)
    rewrite_text_file(tc, img, PRODUCT_BUILD_PROP, PRODUCT_PROP_REPLACE,
                      required=list(PRODUCT_PROP_REPLACE), log=log)
    return len(rm_files)


def apply_vendor_debloat(tc, img, dry_run=False, log=print):
    """Toglie i componenti NFC dello SO-02K e le righe dei loro moduli dagli indici."""
    present = [f for f in VENDOR_SINGLE_FILES if tc.exists(img, f)]
    for f in sorted(set(VENDOR_SINGLE_FILES) - set(present)):
        log(f"  [skip] assente: {f}")
    log(f"  file vendor da rm: {len(present)}")
    if dry_run:
        return len(present)
    tc.dbg_batch(img, [f"rm {p}" for p in present], tag="vendor_removals")
    for index in VENDOR_MODULE_INDEXES:
        if not tc.exists(img, index):
            continue
        text = _read_text(tc, img, index)
        kept = [line for line in text.splitlines() if VENDOR_REMOVED_MODULE not in line]
        if len(kept) == len(text.splitlines()):
            continue
        mode, ctx = tc.mode_of(img, index), tc.context_of(img, index)
        new = os.path.join(tc.work, os.path.basename(index) + ".new")
        open(new, "w", encoding="utf-8", newline="\n").write("\n".join(kept) + "\n")
        tc.dbg(img, f"rm {index}", write=True)
        tc.write_file(img, new, index, mode=mode, ctx=ctx)
        log(f"  {index}: righe di {VENDOR_REMOVED_MODULE} tolte")
    return len(present)


def apply_vendor_fbe_off(tc, img, dry_run=False, log=print):
    """Disattiva la File Based Encryption nella riga /data di fstab.lilac."""
    fstab = next((p for p in VENDOR_FSTAB_CANDIDATES if tc.exists(img, p)), None)
    if not fstab:
        raise ToolchainError("fstab.lilac non trovato nel vendor: FBE non disattivabile "
                             "(usa --no-vendor-edit per costruire con la cifratura)")
    text = _read_text(tc, img, fstab)
    if ",fileencryption=ice" not in text:
        log("  [skip] fileencryption già rimossa")
        return False
    if dry_run:
        log(f"  [DRY-RUN] toglierei ',fileencryption=ice' da {fstab}")
        return True
    rewrite_text_file(tc, img, fstab, {",fileencryption=ice": ""}, log=log)
    if tc.context_of(img, fstab, default=b"") != CTX_VENDOR_CONFIG:
        log(f"  avviso: etichetta di {fstab} diversa da vendor_configs_file")
    return True
