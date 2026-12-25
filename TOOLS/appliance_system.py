#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
COSA modificare nelle immagini per la ROM appliance-hotspot lilac (LineageOS 24.0, Android 17, build
user). Unica fonte di verità delle liste di debloat e delle aggiunte di base: il COME sta in
rom_toolchain.py, l'ORCHESTRAZIONE in rom_build.py, le modifiche al contenuto di binari e APK in
image_patches.py, OpenSSH in openssh_system.py, Tailscale in tailscale_system.py, il gateway delle
telecamere in imou_gateway.py.

system.img:
  1) DEBLOAT: app, overlay, font, suoni, bootanimation, add-on a 32 bit della fotocamera Sony,
     demoni senza utilizzatori, strumenti di profilazione e file orfani. Restano fotocamera Sony con
     gli add-on a 64 bit, Jelly (login di Tailscale), XperiaParts, DocumentsUI, LineageParts. La
     procedura guidata è tolta: il provisioning lo fa il servizio appliance al primo avvio.
  2) KERNELSU in /system/etc/ksu/: manager, ksud e la libreria per il root di adb. Il driver del
     kernel riconosce il manager solo in /data/app, quindi il servizio appliance lo installa da qui.
  3) SERVIZIO appliance (/system/etc/init/appliance.rc, /system/etc/appliance/): provisioning,
     impostazioni senza Google, root, hotspot e dati mobili sempre accesi, recupero della rete,
     limite di carica, traccia dei guasti, spazio dati extra. Un secondo servizio comanda la torcia
     senza passare dalla fotocamera, con il comando /system/bin/torch.
  4) build.prop: indirizzo del progetto nel numero di build, nessuna bootanimation nè procedura guidata, porta adb TCP, log del kernel in logd,
     nessun factory reset automatico, servizi AdServices e personalizzazione spenti, nessun indirizzo
     di aggiornamento del sistema.

vendor.img (radice = partizione):
  5) componenti NFC dello SO-02K (CXD224x), recovery di serie, demoni senza utilizzatori e demoni dei
     profili colore (LiveDisplay) con le loro voci nel manifest VINTF, librerie orfane; Widevine parte
     solo a richiesta.
  6) /etc/fstab.lilac senza `fileencryption` (salvo variante -fbe): richiede Format Data.

system e vendor:
  7) solo zygote a 64 bit: nessuna app della ROM ha bisogno di quello a 32. I servizi nativi a 32 bit
     (fotocamera, audio) non dipendono da zygote e restano.

Cancellazione e scrittura IN-PLACE: preservano permessi, uid/gid e label SELinux dei file
rimanenti; i file aggiunti prendono la label della cartella che li ospita.
"""
import os
import re
import zipfile

from rom_assets import Asset
from rom_toolchain import CTX_VENDOR_CONFIG, ToolchainError

TOOLS = os.path.dirname(os.path.abspath(__file__))
APPLIANCE_SOURCE_DIR = os.path.join(TOOLS, "appliance")
TETHERCTL_DEX = os.path.join(TOOLS, "tetherctl", "tetherctl.dex")
LICENSES_DIR = os.path.join(TOOLS, "licenses")

# ============================================================================
#  ASSET
# ============================================================================
# Manager KernelSU: il driver del kernel della 24.0 accetta la firma ufficiale (0x33b, c371061b...) e
# non quella di KernelSU-Next, e ha la stessa versione di interfaccia (7) di questa build. È una build
# di sviluppo senza URL stabile: vale solo il file committato in TOOLS.
KSU_MANAGER = Asset(
    "ksu-manager",
    "https://github.com/tiann/KernelSU",
    "9ee670a374e4921a8d37169f265ed23c41689e13a3f3740636af46e716f9a637",
    "KernelSU_v3.3.2-9-gdc48a9d7_32776-release.apk",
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
    # --- /system/priv-app --- (VpnDialogs serve solo alle app VPN: Tailscale è un demone)
    "/system/priv-app/BuiltInPrintService", "/system/priv-app/CalendarProvider",
    "/system/priv-app/CallLogBackup", "/system/priv-app/DeviceAsWebcam",
    "/system/priv-app/DynamicSystemInstallationService", "/system/priv-app/LiveWallpapersPicker",
    "/system/priv-app/LocalTransport", "/system/priv-app/ManagedProvisioning",
    "/system/priv-app/SharedStorageBackup", "/system/priv-app/CellBroadcastLegacyApp",
    "/system/priv-app/UserDictionaryProvider", "/system/priv-app/BackupRestoreConfirmation",
    "/system/priv-app/E2eeContactKeysProvider", "/system/priv-app/ONS",
    "/system/priv-app/VpnDialogs", "/system/priv-app/DeviceDiagnostics",
    "/system/priv-app/PrivateSpace", "/system/priv-app/CredentialManager",
    "/system/priv-app/EyeDropper",
    # Add-on della fotocamera Sony che esistono solo a 32 bit
    "/system/priv-app/ArtFilterCamera", "/system/priv-app/SoundPhotoCamera",
    # --- /system/product/app --- (Jelly resta: browser per il login di Tailscale)
    "/system/product/app/Backgrounds", "/system/product/app/Camelot",
    "/system/product/app/Canvas", "/system/product/app/DeskClock", "/system/product/app/Etar",
    "/system/product/app/ExactCalculator", "/system/product/app/Glimpse",
    "/system/product/app/PhotoTable", "/system/product/app/Recorder",
    "/system/product/app/ThemesStub", "/system/product/app/Twelve",
    # --- /system/product/priv-app --- (ImsServiceEntitlement: chiamate Wi-Fi di operatori USA, con Firebase)
    "/system/product/priv-app/SettingsIntelligence", "/system/product/priv-app/Contacts",
    "/system/product/priv-app/ImsServiceEntitlement",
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
]

# Cartelle intere che non sono app
EXTRA_DIRS = [
    "/system/system_ext/etc/dpm", "/system/etc/perfetto", "/system/system_ext/usr/share/vim",
    # codice precompilato per LineageParts e SystemUI, che image_patches.py modifica: Android lo rifà
    "/system/system_ext/priv-app/LineageParts/oat", "/system/system_ext/priv-app/SystemUI/oat",
]

OVERLAY_BASE = "/system/product/overlay"
OVERLAY_ENTRIES = [f"DisplayCutoutEmulation{c}" for c in
                   ("Corner", "Double", "Hole", "Tall", "Waterfall")] + [
    "FontNotoSerifSource", "FontGoogleSansFlex", "LineageBlackTheme",
    "TransparentNavigationBar", "NotesRoleEnabled", "DeskClockWidgetColorFix",
    "YoshinoSetupWizardOverlay",
    "GlimpseFrameworksBaseOverlay.apk",
] + [f"{app}__lineage_lilac__auto_generated_rro_product.apk" for app in
     ("AvatarPicker", "DeviceDiagnostics", "EmergencyInfo", "FlipFlap", "ImsServiceEntitlement",
      "LineageSetupWizard", "ManagedProvisioning", "StorageManager", "Updater")]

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

PRODUCT_ETC = "/system/product/etc"
SYSTEM_EXT_ETC = "/system/system_ext/etc"
SINGLE_FILES = [
    "/system/product/media/bootanimation.zip",
    "/system/product/media/bootanimation-dark.zip",
    # permessi e configurazioni orfani delle app tolte (la funzione "credentials" è dichiarata anche
    # in vendor: vedi VENDOR_LINE_REMOVALS)
    "/system/etc/permissions/android.software.credentials.xml",
    "/system/etc/default-permissions/default-permissions_bips.xml",
    "/system/etc/default-permissions/default-permissions_printrecommendationservice.xml",
    f"{PRODUCT_ETC}/default-permissions/com.android.deskclock_default-permissions.xml",
    f"{PRODUCT_ETC}/permissions/com.android.contacts.xml",
    f"{PRODUCT_ETC}/permissions/com.android.imsserviceentitlement.xml",
    f"{PRODUCT_ETC}/permissions/org.lineageos.profiles.xml",
    f"{PRODUCT_ETC}/permissions/com.android.settings.intelligence.xml",
    f"{PRODUCT_ETC}/sysconfig/com.android.deskclock_allowlist.xml",
    f"{PRODUCT_ETC}/sysconfig/initial-package-stopped-states-org.lineageos.etar.xml",
    f"{PRODUCT_ETC}/sysconfig/initial-package-stopped-states-org.lineageos.glimpse.xml",
    f"{PRODUCT_ETC}/sysconfig/initial-package-stopped-states-org.lineageos.twelve.xml",
    f"{PRODUCT_ETC}/sysconfig/org.lineageos.etar.allowlist.xml",
    f"{PRODUCT_ETC}/sysconfig/preinstalled-packages-org.lineageos.etar.xml",
    f"{PRODUCT_ETC}/sysconfig/preinstalled-packages-org.lineageos.glimpse.xml",
    f"{PRODUCT_ETC}/sysconfig/preinstalled-packages-org.lineageos.twelve.xml",
    f"{SYSTEM_EXT_ETC}/default-permissions/default-permissions_com.stevesoltys.seedvault.xml",
    f"{SYSTEM_EXT_ETC}/default-permissions/default-permissions_org.calyxos.backup.contacts.xml",
    f"{SYSTEM_EXT_ETC}/default-permissions/default-permissions_org.lineageos.profiles.xml",
    f"{SYSTEM_EXT_ETC}/default-permissions/default-permissions_org.lineageos.updater.xml",
    f"{SYSTEM_EXT_ETC}/permissions/com.android.emergency.xml",
    f"{SYSTEM_EXT_ETC}/permissions/com.android.storagemanager.xml",
    f"{SYSTEM_EXT_ETC}/permissions/embms.xml",
    f"{SYSTEM_EXT_ETC}/permissions/android.software.theme_picker.xml",
    f"{SYSTEM_EXT_ETC}/permissions/permissions_com.stevesoltys.seedvault.xml",
    f"{SYSTEM_EXT_ETC}/permissions/AudioFX.xml",
    f"{SYSTEM_EXT_ETC}/permissions/FlipFlap.xml",
    f"{SYSTEM_EXT_ETC}/permissions/Updater.xml",
    f"{SYSTEM_EXT_ETC}/permissions/com.android.statementservice.xml",
    f"{SYSTEM_EXT_ETC}/permissions/LineageSetupWizard.xml",
    f"{SYSTEM_EXT_ETC}/sysconfig/allowlist_com.stevesoltys.seedvault.xml",
    f"{SYSTEM_EXT_ETC}/init/init.lineage-updater.rc",
    # Qualcomm DPM: demone senza la sua app
    "/system/system_ext/bin/dpmd",
    f"{SYSTEM_EXT_ETC}/init/dpmd.rc",
    f"{SYSTEM_EXT_ETC}/permissions/com.qti.dpmframework.xml",
    f"{SYSTEM_EXT_ETC}/permissions/dpmapi.xml",
    "/system/system_ext/framework/com.qti.dpmframework.jar",
    "/system/system_ext/framework/dpmapi.jar",
    "/system/system_ext/framework/oat/arm64/com.qti.dpmframework.odex",
    "/system/system_ext/framework/oat/arm64/com.qti.dpmframework.vdex",
    "/system/system_ext/framework/oat/arm64/dpmapi.odex",
    "/system/system_ext/framework/oat/arm64/dpmapi.vdex",
    "/system/system_ext/lib64/com.qualcomm.qti.dpm.api@1.0.so",
    "/system/system_ext/lib64/libdpmctmgr.so",
    "/system/system_ext/lib64/libdpmfdmgr.so",
    "/system/system_ext/lib64/libdpmframework.so",
    "/system/system_ext/lib64/libdpmtcm.so",
    # Perfetto e profilazione. Restano init-perfetto.rc, che contiene limiti di sicurezza del kernel,
    # e le librerie client, collegate da framework e SurfaceFlinger
    "/system/bin/perfetto", "/system/bin/trigger_perfetto", "/system/bin/traced",
    "/system/bin/traced_probes", "/system/bin/traced_perf", "/system/bin/heapprofd",
    "/system/bin/simpleperf", "/system/bin/simpleperf_app_runner",
    "/system/etc/init/perfetto.rc", "/system/etc/init/traced_perf.rc",
    "/system/etc/init/heapprofd.rc", "/system/etc/init/simpleperf.rc",
    "/system/lib64/libperfetto.so",
    # AddressSanitizer (libclang_rt.ubsan resta: la usa libinput)
    "/system/lib/libclang_rt.asan-arm-android.so",
    "/system/lib64/libclang_rt.asan-aarch64-android.so",
    # vim
    "/system/system_ext/bin/vim", f"{SYSTEM_EXT_ETC}/vimrc",
] + [
    # librerie client dei demoni vendor tolti, che nessun altro file richiama
    f"/system/{lib}/{name}.so" for lib in ("lib", "lib64") for name in (
        "libFidoCryptoJNI", "libFidoCrypto_system", "libGPQTEEC_system", "libQTEEConnector_system",
        "libseccam", "libsecureui_svcsock_system", "vendor.qti.hardware.qteeconnector@1.0",
        "vendor.qti.hardware.tui_comm@1.0")
] + [f"/system/lib64/{name}.so" for name in (
    "vendor.qti.hardware.qdutils_disp@1.0", "vendor.display.color@1.0", "vendor.display.color@1.1",
    "vendor.display.color@1.2", "vendor.display.postproc@1.0")]

# ============================================================================
#  SOLO 64 BIT
# ============================================================================
# Immagine di avvio e codice precompilato per lo zygote a 32 bit. /system/bin/app_process32 e
# /system/lib restano: libvintf controlla il primo, i servizi nativi a 32 bit usano la seconda.
ZYGOTE32_DIRS = [
    "/system/framework/arm", "/system/framework/oat/arm",
    "/system/product/framework/oat/arm", "/system/system_ext/framework/oat/arm",
]
# (immagine, build.prop, prefisso delle proprietà abilist)
ABI_PROPS = [
    ("system", "/system/build.prop", "ro.system.product.cpu"),
    ("vendor", "/build.prop", "ro.vendor.product.cpu"),
    ("vendor", "/odm/etc/build.prop", "ro.odm.product.cpu"),
]
ZYGOTE_PROP = ("/build.prop", "ro.zygote=zygote64_32", "ro.zygote=zygote64")

# ============================================================================
#  TARGET DI RIMOZIONE (vendor.img, radice = partizione)
# ============================================================================
VENDOR_SINGLE_FILES = [
    # SO-02K, controller NFC CXD224x: sul G8441 il rilevamento ripiega sempre su NXP
    "/bin/hw/android.hardware.nfc@1.1-service.cxd",
    "/lib/modules/sony_carillon_nfc.ko",
    "/etc/libnfc-cxd-224x02010010.conf",
    "/etc/libnfc-cxd-224x02310011.conf",
    "/etc/libnfc-cxd22xx.conf",
    "/etc/libnfc-nci-cxd224x.conf",
    "/firmware/cxd224x_firmware_ES1.0.bin",
    "/firmware/cxd224x_firmware_ES1.1.bin",
    # recovery di serie, che un interruttore delle Impostazioni può scrivere sopra la TWRP
    "/etc/recovery.img", "/bin/install-recovery.sh", "/etc/init/vendor_flash_recovery.rc",
    # demoni senza utilizzatori: accesso condizionato TV, DRM di prova, interfacce TrustZone, DPM
    "/bin/hw/android.hardware.cas@1.2-service", "/etc/init/android.hardware.cas@1.2-service.rc",
    "/etc/vintf/manifest/android.hardware.cas@1.2-service.xml",
    "/lib/android.hardware.cas@1.1.so", "/lib/android.hardware.cas@1.2.so",
    "/lib/mediacas/libclearkeycasplugin.so", "/lib64/mediacas/libclearkeycasplugin.so",
    "/bin/hw/android.hardware.drm-service.clearkey",
    "/etc/init/android.hardware.drm-service.clearkey.rc",
    "/etc/vintf/manifest/android.hardware.drm-service.clearkey.xml",
    "/lib/mediadrm/libdrmclearkeyplugin.so", "/lib64/mediadrm/libdrmclearkeyplugin.so",
    "/bin/hw/vendor.qti.hardware.tui_comm@1.0-service-qti",
    "/etc/init/vendor.qti.hardware.tui_comm@1.0-service-qti.rc",
    "/bin/hw/vendor.qti.hardware.qdutils_disp@1.0-service-qti",
    "/etc/init/vendor.qti.hardware.qdutils_disp@1.0-service-qti.rc",
    "/lib64/vendor.qti.hardware.qdutils_disp@1.0.so",
    "/bin/hw/vendor.qti.hardware.qteeconnector@1.0-service",
    "/etc/init/vendor.qti.hardware.qteeconnector@1.0-service.rc",
    "/lib64/hw/vendor.qti.hardware.qteeconnector@1.0-impl.so",
    "/lib64/vendor.qti.hardware.qteeconnector@1.0.so",
    "/lib/libFidoCrypto_vendor.so", "/lib64/libFidoCrypto_vendor.so",
    "/lib/libQTEEConnector_vendor.so", "/lib64/libQTEEConnector_vendor.so",
    "/lib64/libGPQTEEC_vendor.so",
    "/bin/dpmQmiMgr", "/lib64/libdpmqmihal.so", "/lib64/com.qualcomm.qti.dpm.api@1.0.so",
    # Profili colore: demone di LiveDisplay e demone colore Qualcomm. La funzione dichiarata
    # org.lineageos.livedisplay resta: senza, LineageParts va in errore nelle sue pagine sullo schermo.
    "/bin/hw/vendor.lineage.livedisplay-service.sdm",
    "/etc/init/vendor.lineage.livedisplay-service.sdm.rc",
    "/etc/vintf/manifest/vendor.lineage.livedisplay-service.sdm-dm.xml",
    "/etc/vintf/manifest/vendor.lineage.livedisplay-service.sdm-pa.xml",
    "/lib64/vendor.lineage.livedisplay-V1-ndk.so",
    "/bin/hw/vendor.display.color@1.0-service", "/etc/init/vendor.display.color@1.0-service.rc",
    "/lib64/libsdm-disp-apis.so", "/lib64/vendor.display.color@1.0.so",
    "/lib64/vendor.display.color@1.1.so", "/lib64/vendor.display.postproc@1.0.so",
    # librerie che nessun binario nè APK della ROM richiama
    "/lib64/libfastcvopt.so",
    "/lib/libprotobuf-cpp-full.so", "/lib64/libprotobuf-cpp-full.so",
    "/lib/libprotobuf-cpp-full-3.9.1.so",
    "/lib/libprotobuf-cpp-lite-3.9.1.so", "/lib64/libprotobuf-cpp-lite-3.9.1.so",
    "/lib64/libgarden_haltests_e2e.so",
]
# Voci del manifest VINTF dei demoni tolti (CAS e clearkey hanno un frammento proprio, cancellato)
VENDOR_MANIFEST = "/etc/vintf/manifest.xml"
VENDOR_REMOVED_HALS = ["com.qualcomm.qti.dpm.api", "vendor.qti.hardware.qdutils_disp",
                       "vendor.qti.hardware.qteeconnector", "vendor.qti.hardware.tui_comm",
                       "vendor.display.color", "vendor.display.postproc"]
# (rc, servizio) definiti in un rc comune: si toglie solo il loro blocco
VENDOR_REMOVED_SERVICES = [("/etc/init/hw/init.yoshino.srv.rc", "dpmQmiMgr")]
# file di testo da cui togliere le righe che contengono una di queste stringhe
VENDOR_LINE_REMOVALS = {
    "/lib/modules/modules.dep": ["sony_carillon_nfc"],
    "/lib/modules/modules.alias": ["sony_carillon_nfc"],
    "/etc/public.libraries.txt": ["libfastcvopt.so", "libprotobuf-cpp-full.so"],
    # Funzioni di app tolte. Con "print" dichiarata e senza PrintSpooler, Impostazioni, Dispositivi
    # connessi, Preferenze di connessione resta bloccata in attesa del servizio di stampa; senza
    # "credentials" system_server non avvia il servizio di CredentialManager.
    "/etc/permissions/handheld_core_hardware.xml": ['name="android.software.print"',
                                                    'name="android.software.credentials"'],
}
VENDOR_PROP_REPLACE = {"persist.vendor.dpm.feature=1": "persist.vendor.dpm.feature=0"}
# Widevine: con le interfacce dichiarate nel rc hwservicemanager lo avvia quando un'app lo chiede
WIDEVINE_RC = "/etc/init/android.hardware.drm@1.1-service.widevine.rc"
WIDEVINE_SERVICE = "vendor.drm-widevine-hal-1-1"
WIDEVINE_ON_DEMAND = [
    "interface android.hardware.drm@1.0::ICryptoFactory widevine",
    "interface android.hardware.drm@1.0::IDrmFactory widevine",
    "interface android.hardware.drm@1.1::ICryptoFactory widevine",
    "interface android.hardware.drm@1.1::IDrmFactory widevine",
    "disabled",
    "oneshot",
]
VENDOR_FSTAB_CANDIDATES = ["/etc/fstab.lilac", "/vendor/etc/fstab.lilac"]
FILE_ENCRYPTION_OPTION = re.compile(r",fileencryption=[^,\s]+")

# ============================================================================
#  AGGIUNTE
# ============================================================================
KSU_DIR = "/system/etc/ksu"
APPLIANCE_DIR = "/system/etc/appliance"
APPLIANCE_RC = "/system/etc/init/appliance.rc"
BUILD_PROP = "/system/build.prop"
PRODUCT_BUILD_PROP = "/system/product/etc/build.prop"

# (voce dell'APK del manager, nome in KSU_DIR, modo): ksud si installa da sè in /data/adb, la libreria
# dà il root ad adbd, che nelle build user lo rifiuta
KSU_TOOLS = [
    ("lib/arm64-v8a/libksud.so", "ksud", "0100755"),
    ("lib/arm64-v8a/libadbroot.so", "libadbroot.so", "0100644"),
]

# (sorgente in TOOLS/appliance, destinazione, modo)
APPLIANCE_FILES = [
    ("appliance.sh", f"{APPLIANCE_DIR}/appliance.sh", "0100755"),
    ("common.sh", f"{APPLIANCE_DIR}/common.sh", "0100644"),
    ("network.sh", f"{APPLIANCE_DIR}/network.sh", "0100644"),
    ("diagnostics.sh", f"{APPLIANCE_DIR}/diagnostics.sh", "0100644"),
    ("torch.sh", f"{APPLIANCE_DIR}/torch.sh", "0100755"),
    ("torch-command.sh", "/system/bin/torch", "0100755"),
    ("appliance.env.example", f"{APPLIANCE_DIR}/appliance.env.example", "0100644"),
]

# Pagina del progetto, visibile in Impostazioni, Info sullo smartphone, Numero build. Il valore intero
# resta sotto i 92 caratteri, il limite delle proprietà lette nel modo classico.
PROJECT_URL = "https://github.com/alesimattia/XZ1c-hotspot-router_A15"
DISPLAY_ID = "ro.build.display.id=CP2A.260605.016 release-keys"
DISPLAY_ID_REPLACE = {DISPLAY_ID + "\n": f"{DISPLAY_ID} {PROJECT_URL}\n"}

BUILDPROP_REPLACE = {
    **DISPLAY_ID_REPLACE,
    "persist.vendor.dpm.tcm=1": "persist.vendor.dpm.tcm=0",
    "persist.traced.enable=1": "persist.traced.enable=0",
    "lineage.updater.uri=https://raw.githubusercontent.com/mirvora/lineageos-lilac-releases/main/lilac.json\n": "",
}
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
# Messaggi del kernel in logd, per la traccia dei guasti del servizio appliance
ro.logd.kernel=true
# Dopo crash ripetuti il sistema si riavvia, ma non chiede mai il ripristino di fabbrica
persist.device_config.configuration.disable_rescue_party_factory_reset=true
# AdServices e personalizzazione: system_server non avvia i loro servizi
ro.system_settings.service.adservices_enabled=false
ro.system_settings.service.odp_enabled=false
# Gesto indietro senza animazione
persist.wm.debug.predictive_back_anim=0
"""
PRODUCT_PROP_REPLACE = {
    **DISPLAY_ID_REPLACE,
    "ro.storage_manager.enabled=true": "ro.storage_manager.enabled=false",
}

# Ordine delle note di licenza in THIRD_PARTY_NOTICES.txt (file in TOOLS/licenses)
NOTICE_FILES = ["NOTICE-header.txt", "tailscale-LICENSE.txt", "go2rtc-LICENSE.txt",
                "KernelSU-LICENSE.txt", "OpenSSH-LICENCE.txt"]

MARKERS = (KSU_DIR, APPLIANCE_DIR)


def assert_pristine(tc, img):
    """L'editing NON è idempotente (mkdir/write incondizionati, build.prop appesa): rifiuta
    un'immagine già processata."""
    for marker in MARKERS + ("/system/etc/tailscale",):
        if tc.exists(img, marker):
            raise ToolchainError(
                f"{marker} esiste già: immagine già processata. Riparti dalla sorgente pristina.")


def _read_text(tc, img, path):
    return tc.read_bytes(img, path).decode("utf-8")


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


def build_removals(tc, img, log=print, keep_32bit=False):
    """(rm_files, rmdir_dirs) da rimuovere da system.img, in ordine sicuro. keep_32bit lascia i file
    dello zygote a 32 bit."""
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
    for d in APP_DIRS + EXTRA_DIRS + ([] if keep_32bit else ZYGOTE32_DIRS):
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
    modo, proprietario e label; prima di "# end of file" se presente. Le chiavi di required devono
    esistere."""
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
    tc.replace_bytes(img, path, text.encode("utf-8"))
    log(f"  {path} riscritto")


def drop_lines(text, needles, path):
    """Testo senza le righe che contengono una delle stringhe indicate, che devono comparire tutte."""
    missing = [n for n in needles if n not in text]
    if missing:
        raise ToolchainError(f"{path}: righe attese assenti: {', '.join(missing)}")
    return "\n".join(line for line in text.split("\n") if not any(n in line for n in needles))


def drop_service(text, service, path):
    """Testo di un rc senza il blocco del servizio: la riga "service" e quelle rientrate che seguono."""
    pattern = re.compile(rf"^service {re.escape(service)} .*\n(?:[ \t]+\S.*\n)*", re.M)
    result, count = pattern.subn("", text)
    if count != 1:
        raise ToolchainError(f"{path}: servizio {service} trovato {count} volte")
    return result


def add_service_options(text, service, options, path):
    """Testo di un rc con altre opzioni in coda al blocco del servizio."""
    pattern = re.compile(rf"^service {re.escape(service)} .*\n(?:[ \t]+\S.*\n?)*", re.M)
    match = pattern.search(text)
    if not match:
        raise ToolchainError(f"{path}: servizio {service} non trovato")
    block = match.group(0).rstrip("\n") + "\n" + "".join(f"    {option}\n" for option in options)
    return text[:match.start()] + block + text[match.end():]


def drop_hals(text, names, path):
    """Manifest VINTF senza le voci <hal> con i nomi indicati."""
    for name in names:
        pattern = re.compile(rf"[ \t]*<hal\b[^>]*>\s*<name>{re.escape(name)}</name>.*?</hal>\s*?\n", re.S)
        text, count = pattern.subn("", text)
        if count != 1:
            raise ToolchainError(f"{path}: interfaccia {name} trovata {count} volte")
    return text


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


def _install_kernelsu(tc, img, ksu_apk, log=print):
    """Manager KernelSU e, estratti dallo stesso APK, ksud e la libreria per il root di adb."""
    ctx = tc.context_of(img, "/system/etc")
    tc.write_file(img, ksu_apk, f"{KSU_DIR}/{os.path.basename(ksu_apk)}", ctx=ctx)
    log(f"  manager KernelSU -> {KSU_DIR}/{os.path.basename(ksu_apk)}")
    with zipfile.ZipFile(ksu_apk) as archive:
        for entry, name, mode in KSU_TOOLS:
            local = os.path.join(tc.work, f"ksu_{name}")
            with open(local, "wb") as fh:
                fh.write(archive.read(entry))
            tc.write_file(img, local, f"{KSU_DIR}/{name}", mode=mode, ctx=ctx)
            log(f"  {KSU_DIR}/{name} ({mode[-4:]})")


def _install_appliance(tc, img, log=print):
    """Servizio appliance, helper di tethering e note di licenza."""
    etc_ctx = tc.context_of(img, "/system/etc")
    init_ctx = tc.context_of(img, "/system/etc/init")
    for source_name, dest, mode in APPLIANCE_FILES:
        source = tc.lf_copy(os.path.join(APPLIANCE_SOURCE_DIR, source_name), source_name)
        tc.write_file(img, source, dest, mode=mode, ctx=tc.context_of(img, os.path.dirname(dest), etc_ctx))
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


def apply_system(tc, img, assets, dry_run=False, log=print, keep_32bit=False):
    """Debloat + aggiunte di base su system.img. Ritorna il numero di file rimossi."""
    ksu_apk = assets[KSU_MANAGER.name]
    check_sources(ksu_apk)
    assert_pristine(tc, img)

    rm_files, rmdir_dirs = build_removals(tc, img, log, keep_32bit)
    log(f"\n  file da rm: {len(rm_files)} | dir da rmdir: {len(rmdir_dirs)}")
    if dry_run:
        log("  [DRY-RUN] nessuna modifica a system.img")
        return len(rm_files)

    r = tc.dbg_batch(img, [f"rm {p}" for p in rm_files] +
                          [f"rmdir {p}" for p in rmdir_dirs], tag="removals")
    for line in r.stdout.splitlines():
        if "error" in line.lower():
            log("   " + line)

    _install_kernelsu(tc, img, ksu_apk, log)
    _install_appliance(tc, img, log)
    rewrite_text_file(tc, img, BUILD_PROP, BUILDPROP_REPLACE, BUILDPROP_APPEND,
                      required=list(BUILDPROP_REPLACE), log=log)
    rewrite_text_file(tc, img, PRODUCT_BUILD_PROP, PRODUCT_PROP_REPLACE,
                      required=list(PRODUCT_PROP_REPLACE), log=log)
    return len(rm_files)


def _vendor_text_edits(tc, img):
    """{percorso: testo nuovo} dei file di vendor modificati insieme alle rimozioni."""
    edits = {path: drop_lines(_read_text(tc, img, path), needles, path)
             for path, needles in VENDOR_LINE_REMOVALS.items()}
    edits[VENDOR_MANIFEST] = drop_hals(_read_text(tc, img, VENDOR_MANIFEST), VENDOR_REMOVED_HALS,
                                       VENDOR_MANIFEST)
    for path, service in VENDOR_REMOVED_SERVICES:
        edits[path] = drop_service(edits.get(path) or _read_text(tc, img, path), service, path)
    edits[WIDEVINE_RC] = add_service_options(_read_text(tc, img, WIDEVINE_RC), WIDEVINE_SERVICE,
                                             WIDEVINE_ON_DEMAND, WIDEVINE_RC)
    return edits


def apply_vendor_debloat(tc, img, dry_run=False, log=print):
    """Toglie da vendor.img componenti dello SO-02K, recovery di serie, demoni senza utilizzatori e
    librerie orfane, con le righe e le voci di configurazione che li citano."""
    present = [f for f in VENDOR_SINGLE_FILES if tc.exists(img, f)]
    for f in sorted(set(VENDOR_SINGLE_FILES) - set(present)):
        log(f"  [skip] assente: {f}")
    edits = _vendor_text_edits(tc, img)
    log(f"  file vendor da rm: {len(present)}, file di testo da modificare: {len(edits)}")
    if dry_run:
        return len(present)
    tc.dbg_batch(img, [f"rm {p}" for p in present], tag="vendor_removals")
    for path, text in edits.items():
        tc.replace_bytes(img, path, text.encode("utf-8"))
        log(f"  {path} riscritto")
    rewrite_text_file(tc, img, "/build.prop", VENDOR_PROP_REPLACE, required=list(VENDOR_PROP_REPLACE), log=log)
    return len(present)


def apply_64bit_only(tc, images, dry_run=False, log=print):
    """Avvia solo lo zygote a 64 bit e dichiara solo l'ABI a 64 bit; images: {partizione: immagine}.
    È separata dal debloat perchè è la modifica che più facilmente può impedire l'avvio:
    con --keep-32bit rom_build.py non la chiama e build_removals lascia le cartelle di ZYGOTE32_DIRS."""
    changes = {}
    for part, path, prefix in ABI_PROPS:
        text = _read_text(tc, images[part], path)
        required = [f"{prefix}.abilist=arm64-v8a,armeabi-v7a,armeabi", f"{prefix}.abilist32=armeabi-v7a,armeabi"]
        changes[(part, path)] = ({required[0]: f"{prefix}.abilist=arm64-v8a", required[1]: f"{prefix}.abilist32="},
                                 required)
        missing = [r for r in required if r not in text]
        if missing:
            raise ToolchainError(f"{path}: righe attese assenti: {', '.join(missing)}")
    path, old, new = ZYGOTE_PROP
    changes[("vendor", path)][0][old] = new
    changes[("vendor", path)][1].append(old)
    if dry_run:
        log(f"  [DRY-RUN] solo zygote a 64 bit: {len(changes)} build.prop da modificare")
        return
    for (part, path), (replace, required) in changes.items():
        rewrite_text_file(tc, images[part], path, replace, required=required, log=log)


def apply_vendor_fbe_off(tc, img, dry_run=False, log=print):
    """Disattiva la File Based Encryption nella riga /data di fstab.lilac, qualunque sia la sua forma."""
    fstab = next((p for p in VENDOR_FSTAB_CANDIDATES if tc.exists(img, p)), None)
    if not fstab:
        raise ToolchainError("fstab.lilac non trovato nel vendor: FBE non disattivabile "
                             "(usa --no-vendor-edit per costruire con la cifratura)")
    text = _read_text(tc, img, fstab)
    found = FILE_ENCRYPTION_OPTION.findall(text)
    if len(found) != 1:
        raise ToolchainError(f"{fstab}: opzione fileencryption trovata {len(found)} volte invece di una")
    if dry_run:
        log(f"  [DRY-RUN] toglierei '{found[0]}' da {fstab}")
        return
    rewrite_text_file(tc, img, fstab, {found[0]: ""}, log=log)
    if tc.context_of(img, fstab, default=b"") != CTX_VENDOR_CONFIG:
        log(f"  avviso: etichetta di {fstab} diversa da vendor_configs_file")
