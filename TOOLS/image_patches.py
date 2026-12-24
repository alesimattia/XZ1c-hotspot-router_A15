#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Modifiche al contenuto di file già presenti nella LineageOS 24.0 per lilac: poche istruzioni in
binari di cui non serve ricompilare altro, e APK da cui si tolgono parti inutili. Le liste di
rimozione stanno in appliance_system.py, che chiama apply_system_patches e apply_vendor_patches.

system.img:
  - LineageParts: il cursore del limite di carica parte da 40% invece che da 70%;
  - webview.apk: solo le librerie a 64 bit, le uniche che la ROM può eseguire;
  - LatinIME.apk: dizionari svuotati, la tastiera scrive senza suggerimenti;
  - overlay framework-res: sfondo predefinito nero.
vendor.img:
  - HAL di carica Lineage: dichiara solo l'interruttore, perchè il "bypass" su questo hardware
    stacca l'USB e il framework finisce per riattaccarlo in ciclo;
  - libcameralight.so: corrente minima della torcia a 200 mA per LED invece di 25.

Ogni modifica controlla il contenuto atteso e ferma la build se non lo trova, così una sorgente
diversa non viene alterata alla cieca. Gli APK modificati conservano il blocco firma: Android carica
quelli della partizione di sistema senza riverificarne il contenuto.
"""
import hashlib
import struct
import zlib

from rom_toolchain import ToolchainError

LINEAGE_PARTS_APK = "/system/system_ext/priv-app/LineageParts/LineageParts.apk"
WEBVIEW_APK = "/system/product/app/webview/webview.apk"
LATINIME_APK = "/system/product/app/LatinIME/LatinIME.apk"
WALLPAPER_OVERLAY = "/system/product/overlay/framework-res__lineage_lilac__auto_generated_rro_product.apk"
CHARGE_HAL = "/bin/hw/vendor.lineage.health-service.default"
CAMERA_LIGHT_LIB = "/lib/libcameralight.so"

# const/high16 di 70.0f e di 40.0f nel codice che prepara il cursore (ChargingLimitPreference)
CHARGE_LIMIT_CODE = (bytes.fromhex("15008c42"), bytes.fromhex("15002042"))
# ldr x10,[x0,#0x50]; mov w9,#3 -> #1; mov x19,x8 (getSupportedMode: TOGGLE|BYPASS -> TOGGLE)
CHARGE_HAL_CODE = (bytes.fromhex("0a2840f969008052f30308aa"), bytes.fromhex("0a2840f929008052f30308aa"))
# chip_torch_set_current: soglia e valore minimo, 25000 µA -> 200704 µA (200 mA scritti nel nodo)
TORCH_CODE = (bytes.fromhex("089846f2a711884204dcffe746f2a8100890"),
              bytes.fromhex("08984ff44431884204dcffe74ff444300890"))

EMPTY_DICTIONARY = bytes(4)  # troppo corto per l'intestazione: DictionaryFactory lo scarta
WALLPAPER_SIZE = (720, 1280)

SIGNING_BLOCK_MAGIC = b"APK Sig Block 42"
LOCAL_HEADER = struct.Struct("<4s5H3I2H")
CENTRAL_HEADER = struct.Struct("<4s6H3I5H2I")
END_RECORD = struct.Struct("<4s4H2IH")


def replace_once(data, change, what):
    """Sostituisce una sequenza che deve comparire una volta sola, a parità di lunghezza."""
    old, new = change
    if len(old) != len(new) or data.count(old) != 1:
        raise ToolchainError(f"{what}: sequenza attesa trovata {data.count(old)} volte invece di una")
    return data.replace(old, new)


def patch_dex(data, change, what):
    """replace_once su un file dex, con firma SHA-1 e checksum Adler-32 dell'intestazione rifatti."""
    body = bytearray(replace_once(data, change, what))
    body[12:32] = hashlib.sha1(bytes(body[32:])).digest()
    body[8:12] = struct.pack("<I", zlib.adler32(bytes(body[12:])))
    return bytes(body)


def _apk_entries(data):
    """(voci della central directory, blocco firma, record finale) di un APK."""
    end_offset = data.rfind(b"PK\x05\x06")
    if end_offset < 0:
        raise ToolchainError("APK senza record finale dello zip")
    central_offset = END_RECORD.unpack_from(data, end_offset)[6]
    count = END_RECORD.unpack_from(data, end_offset)[4]
    signing_block = b""
    if data[central_offset - 16:central_offset] == SIGNING_BLOCK_MAGIC:
        size = struct.unpack_from("<Q", data, central_offset - 24)[0] + 8
        signing_block = data[central_offset - size:central_offset]
    entries, position = [], central_offset
    for _ in range(count):
        fields = list(CENTRAL_HEADER.unpack_from(data, position))
        name_end = position + CENTRAL_HEADER.size + fields[10]
        extra_end = name_end + fields[11]
        name = data[position + CENTRAL_HEADER.size:name_end].decode("utf-8")
        entries.append((name, fields, data[name_end:extra_end]))
        position = extra_end + fields[12]
    return entries, signing_block


def rebuild_apk(data, keep=lambda name: True, replace=None):
    """Riscrive un APK senza le voci scartate da keep e con il contenuto di replace {nome: byte}. Le
    altre voci restano identiche, quelle non compresse conservano l'allineamento (4 byte, o la
    pagina per le librerie) e il blocco firma resta davanti alla central directory."""
    replace = dict(replace or {})
    entries, signing_block = _apk_entries(data)
    out, central = bytearray(), bytearray()
    kept = [entry for entry in entries if keep(entry[0])]
    for name, fields, extra in kept:
        offset = fields[16]
        local = LOCAL_HEADER.unpack_from(data, offset)
        start = offset + LOCAL_HEADER.size + local[9] + local[10]
        raw = data[start:start + fields[8]]
        if name in replace:
            raw = replace.pop(name)
            fields[4], fields[7], fields[8], fields[9] = 0, zlib.crc32(raw), len(raw), len(raw)
        fields[3] &= ~0x8  # dimensioni nell'intestazione, senza descrittore in coda
        encoded = name.encode("utf-8")
        padding = 0
        if fields[4] == 0:
            alignment = 4 if not name.endswith(".so") else 16384 if start % 16384 == 0 else 4096
            padding = -(len(out) + LOCAL_HEADER.size + len(encoded)) % alignment
        fields[16] = len(out)
        out += LOCAL_HEADER.pack(b"PK\x03\x04", fields[2], fields[3], fields[4], fields[5], fields[6],
                                 fields[7], fields[8], fields[9], len(encoded), padding)
        out += encoded + bytes(padding) + raw
        fields[10], fields[11], fields[12] = len(encoded), len(extra), 0
        central += CENTRAL_HEADER.pack(*fields) + encoded + extra
    if replace:
        raise ToolchainError(f"voci da sostituire assenti nell'APK: {', '.join(replace)}")
    out += signing_block
    central_offset = len(out)
    out += central
    out += END_RECORD.pack(b"PK\x05\x06", 0, 0, len(kept), len(kept), len(central), central_offset, 0)
    return bytes(out)


def _entry_names(data):
    return [name for name, _fields, _extra in _apk_entries(data)[0]]


def _stored_entry(data, wanted):
    """Contenuto di una voce non compressa di un APK."""
    for name, fields, _extra in _apk_entries(data)[0]:
        if name == wanted and fields[4] == 0:
            local = LOCAL_HEADER.unpack_from(data, fields[16])
            start = fields[16] + LOCAL_HEADER.size + local[9] + local[10]
            return data[start:start + fields[8]]
    raise ToolchainError(f"voce {wanted} assente o compressa nell'APK")


def black_png(width, height):
    """PNG in scala di grigi tutto nero, con le dimensioni di uno sfondo verticale."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">2I5B", width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress(bytes((width + 1) * height), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def lower_charge_limit(data):
    """LineageParts con il limite di carica impostabile da 40%."""
    dex = patch_dex(_stored_entry(data, "classes.dex"), CHARGE_LIMIT_CODE, "minimo del limite di carica")
    return rebuild_apk(data, replace={"classes.dex": dex})


def webview_64bit_only(data):
    """WebView senza le librerie a 32 bit."""
    names = _entry_names(data)
    if not any(n.startswith("lib/arm64-v8a/") for n in names) or not any(n.startswith("lib/armeabi") for n in names):
        raise ToolchainError("webview.apk: librerie a 64 o a 32 bit non trovate")
    return rebuild_apk(data, keep=lambda name: not name.startswith("lib/armeabi"))


def empty_dictionaries(data):
    """LatinIME con tutti i dizionari principali svuotati."""
    dictionaries = [n for n in _entry_names(data) if n.startswith("res/raw/main") and n.endswith(".dict")]
    if not dictionaries:
        raise ToolchainError("LatinIME.apk: nessun dizionario trovato")
    return rebuild_apk(data, replace={name: EMPTY_DICTIONARY for name in dictionaries})


def black_wallpaper(data):
    """Overlay di framework-res con lo sfondo predefinito nero in ogni densità."""
    wallpapers = [n for n in _entry_names(data) if n.endswith("/default_wallpaper.png")]
    if not wallpapers:
        raise ToolchainError("overlay framework-res: sfondo predefinito non trovato")
    image = black_png(*WALLPAPER_SIZE)
    return rebuild_apk(data, replace={name: image for name in wallpapers})


# (descrizione, file, funzione dai byte originali a quelli modificati)
SYSTEM_PATCHES = [
    ("limite di carica da 40%", LINEAGE_PARTS_APK, lower_charge_limit),
    ("WebView solo a 64 bit", WEBVIEW_APK, webview_64bit_only),
    ("dizionari della tastiera svuotati", LATINIME_APK, empty_dictionaries),
    ("sfondo predefinito nero", WALLPAPER_OVERLAY, black_wallpaper),
]
VENDOR_PATCHES = [
    ("HAL di carica senza bypass", CHARGE_HAL,
     lambda data: replace_once(data, CHARGE_HAL_CODE, "HAL di carica")),
    ("torcia a 200 mA", CAMERA_LIGHT_LIB,
     lambda data: replace_once(data, TORCH_CODE, "corrente della torcia")),
]


def _apply(tc, img, patches, dry_run, log):
    for title, path, change in patches:
        original = tc.read_bytes(img, path)
        patched = change(original)
        log(f"  {title}: {path} ({len(original)} -> {len(patched)} byte)")
        if not dry_run:
            tc.replace_bytes(img, path, patched)
    return len(patches)


def apply_system_patches(tc, img, dry_run=False, log=print):
    """Modifiche ai file di system.img; anche in dry-run controlla che il contenuto sia quello atteso."""
    return _apply(tc, img, SYSTEM_PATCHES, dry_run, log)


def apply_vendor_patches(tc, img, dry_run=False, log=print):
    """Modifiche ai file di vendor.img; anche in dry-run controlla che il contenuto sia quello atteso."""
    return _apply(tc, img, VENDOR_PATCHES, dry_run, log)
