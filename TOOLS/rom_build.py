#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Orchestratore end-to-end della ROM appliance-hotspot lilac. Identico su macOS e Windows: le
differenze di piattaforma stanno in rom_toolchain.py, le modifiche alle immagini in
appliance_system.py (base), image_patches.py (contenuto di binari e APK), openssh_system.py (OpenSSH),
tailscale_system.py (Tailscale nativo) e imou_gateway.py (gateway).

Non chiamarlo a mano: usa gli entry point
    macOS   ->  bash TOOLS/build-rom.sh   <sorgente>
    Windows ->  TOOLS\\build-rom.cmd       <sorgente>
dove <sorgente> è lo zip OTA della variante KSU o la sua cartella già estratta.

Pipeline (build completa):
  0) asset di terzi                     (download o cache, verifica sha256)
  1) sorgente                           (cartella usata così com'è, zip estratto in EXTRACTED/<nome>)
  2) brotli -d  system/vendor .dat.br   -> .dat -> sdat2img -> immagini originali in EXTRACTED/<nome>,
     copiate in EXTRACTED/{system,vendor}.img: le modifiche toccano solo le copie
  3) system: modifiche a binari e APK, debloat, servizio appliance, OpenSSH, Tailscale, gateway
  4) vendor: modifiche ai binari, debloat, solo zygote a 64 bit, FBE spenta (la variante -fbe la lascia)
  5) e2fsck -fyD  ->  resize2fs -M  ->  e2fsck -fy, con il limite di dimensione di system
  6) img2simg -> img2sdat (v4) -> brotli -q9
  7) boot.img (della sorgente o di --boot) con i parametri del kernel, TWRP, update-binary della
     22.2, staging in EXTRACTED/stage, zip (store, non firmato)

Con --repack-only si salta 0-4 e si ripacchettizzano le immagini già presenti in EXTRACTED/.
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appliance_system as app  # noqa: E402
import boot_patch  # noqa: E402
import image_patches  # noqa: E402
import imou_gateway as gateway  # noqa: E402
import openssh_system  # noqa: E402
import tailscale_system  # noqa: E402
from rom_assets import fetch_assets, sha256_of  # noqa: E402
from rom_toolchain import Toolchain, ToolchainError  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
EXTRACTED = os.path.join(ROOT, "EXTRACTED")
STAGE = os.path.join(EXTRACTED, "stage")

# Contenuto dello zip OTA, nell'ordine in cui va scritto
ZIP_MEMBERS = ["META-INF", "install", "system.new.dat.br", "system.transfer.list",
               "system.patch.dat", "vendor.new.dat.br", "vendor.transfer.list",
               "vendor.patch.dat", "boot.img"]
SRC_NEEDED = ["system.new.dat.br", "system.transfer.list", "vendor.new.dat.br",
              "vendor.transfer.list", "boot.img"]

# update-binary di LineageOS 22.2 lilac (20260427): quello della sorgente è linkato con la bionic di
# Android 16 o successivo, che va in abort ("arc4random data MADV_WIPEONFORK failed") sul kernel 4.4 della TWRP,
# privo di MADV_WIPEONFORK (Linux 4.14). L'updater-script usa solo comandi che la 22.2 conosce.
UPDATE_BINARY = os.path.join(TOOLS, "updater", "update-binary")
UPDATE_BINARY_SHA256 = "9e37418677d4a274e87c92a34920a521b303dc96d46d85e646c3cf5800075195"

# Unica recovery della ROM, scritta su FOTAKernel; --twrp ne indica un'altra.
TWRP_IMAGE = os.path.join(ROOT, "twrp-3.7.1_12-0-20250728-lilac.img")
TWRP_SHA256 = "260e8a41cd1e58d19b199bb0bf04aeef6ad63739dc31c8170f5bd474c0191a1a"

# Oltre questo punto della partizione system il servizio appliance tiene lo spazio dati extra
# (EXTRA_SPACE_OFFSET in appliance/appliance.sh): una ROM più grande lo sovrascriverebbe.
SYSTEM_IMAGE_LIMIT = 2200 * 1024 * 1024

TWRP_ANCHOR = 'package_extract_file("boot.img", "/dev/block/bootdevice/by-name/boot");'
TWRP_ADD = ('\nui_print("Flashing TWRP recovery to FOTAKernel...");\n'
            'package_extract_file("twrp.img", "/dev/block/bootdevice/by-name/FOTAKernel");')


def step(n, msg):
    print(f"\n### {n}) {msg} ###", flush=True)


def run_helper(script, *args):
    cmd = [sys.executable, os.path.join(TOOLS, script)] + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise ToolchainError(f"{script} fallito:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r


# ---------------------------------------------------------------- 1) sorgente --
def source_name(src):
    """Nome della sorgente senza cartelle nè estensione dello zip."""
    name = os.path.basename(os.path.normpath(src))
    return name[:-4] if name.lower().endswith(".zip") else name


def prepare_source(src, dest):
    """Cartella della sorgente: quella indicata se è già estratta, altrimenti lo zip estratto in dest.
    La cartella dell'utente non si modifica nè si cancella."""
    if os.path.isdir(src):
        missing = [n for n in SRC_NEEDED + ["META-INF", "install"]
                   if not os.path.exists(os.path.join(src, n))]
        if missing:
            raise ToolchainError(f"la cartella sorgente non contiene: {', '.join(missing)}")
        print(f"  sorgente estratta: {src}")
        return src
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        missing = [n for n in SRC_NEEDED if n not in names]
        if missing:
            raise ToolchainError(f"lo zip sorgente non contiene: {', '.join(missing)}")
        for n in names:
            if n.startswith(("META-INF/", "install/")) or n in SRC_NEEDED:
                z.extract(n, dest)
    print(f"  estratto in {dest}")
    return dest


# ------------------------------------------------- 2) .dat.br -> raw ext4 ---
def to_raw_image(tc, src_dir, part, dest_dir):
    """Immagine ext4 originale di una partizione in dest_dir e sua copia da modificare in EXTRACTED;
    ritorna il percorso della copia."""
    br = os.path.join(src_dir, f"{part}.new.dat.br")
    dat = os.path.join(tc.work, f"{part}.new.dat")
    img = os.path.join(dest_dir, f"{part}.img")
    print(f"  {part}: brotli -d")
    tc.brotli_decompress(br, dat)
    print(f"  {part}: sdat2img -> {img}")
    if os.path.exists(img):
        os.remove(img)
    run_helper("sdat2img.py", os.path.join(src_dir, f"{part}.transfer.list"), dat, img)
    os.remove(dat)
    print(f"  {part}.img = {os.path.getsize(img)} byte")
    copy = os.path.join(EXTRACTED, f"{part}.img")
    shutil.copyfile(img, copy)
    return copy


# ------------------------------------------------------- 5) fsck + shrink -----
def fsck_shrink(tc, img):
    tc.fsck(img, rebuild_dirs=True)   # -D: purga i dirent con inode 0
    tc.shrink(img)
    tc.fsck(img)
    print(f"  {os.path.basename(img)} = {os.path.getsize(img)} byte")


# --------------------------------------------------------- 6) raw -> .dat.br --
def pack_image(tc, img, part, out_name="out"):
    """part è il nome della partizione nei file prodotti (vendor anche per la variante)."""
    sparse = os.path.join(tc.work, f"{part}_sparse.img")
    print(f"  {os.path.basename(img)}: img2simg")
    run_helper("img2simg.py", img, sparse)
    print(f"  {os.path.basename(img)}: img2sdat -v 4")
    out = os.path.join(tc.work, out_name)
    os.makedirs(out, exist_ok=True)
    run_helper("img2sdat.py", sparse, "-o", out, "-v", "4", "-p", part)
    os.remove(sparse)
    print(f"  {os.path.basename(img)}: brotli -q9")
    br = os.path.join(out, f"{part}.new.dat.br")
    tc.brotli_compress(os.path.join(out, f"{part}.new.dat"), br)
    os.remove(os.path.join(out, f"{part}.new.dat"))
    print(f"  {part}.new.dat.br = {os.path.getsize(br)} byte")
    return br, os.path.join(out, f"{part}.transfer.list")


def check_system_size(img):
    """Ferma la build se system.img invaderebbe lo spazio dati extra."""
    size = os.path.getsize(img)
    if size > SYSTEM_IMAGE_LIMIT:
        raise ToolchainError(f"system.img di {size} byte oltre il limite di {SYSTEM_IMAGE_LIMIT}: "
                             "invaderebbe lo spazio dati extra")
    print(f"  spazio libero prima dei dati extra: {(SYSTEM_IMAGE_LIMIT - size) // 1048576} MiB")


# ------------------------------------------------------------- 7) staging -----
def prepare_stage(src_dir, twrp, boot=None, boot_args=None):
    """Copia META-INF, install e boot.img (quello di boot, se indicato, con i parametri del kernel
    aggiunti) nello stage, mette al posto dell'update-binary della sorgente quello di UPDATE_BINARY
    (solo con lo sha256 atteso) e aggiunge la TWRP con il suo flash su FOTAKernel. src_dir=None riusa
    lo stage."""
    os.makedirs(STAGE, exist_ok=True)
    if src_dir:
        for d in ("META-INF", "install"):
            dst = os.path.join(STAGE, d)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(src_dir, d), dst)
        boot_source = os.path.join(src_dir, "boot.img")
        if boot:
            boot_patch.check_same_kernel(boot_source, boot)
            boot_source = boot
        boot_dest = os.path.join(STAGE, "boot.img")
        print(f"  boot.img da {boot_source}")
        if boot_args:
            print(f"  riga di comando: {boot_patch.patch_cmdline(boot_source, boot_dest, boot_args)}")
        else:
            shutil.copy2(boot_source, boot_dest)
            print("  boot.img invariato")
    if not os.path.isfile(UPDATE_BINARY) or sha256_of(UPDATE_BINARY) != UPDATE_BINARY_SHA256:
        raise ToolchainError(f"{UPDATE_BINARY} assente o con sha256 diverso da quello atteso")
    shutil.copyfile(UPDATE_BINARY, os.path.join(STAGE, "META-INF", "com", "google", "android", "update-binary"))
    print("  update-binary: quello di LineageOS 22.2, compatibile con il kernel della TWRP")
    shutil.copy2(twrp, os.path.join(STAGE, "twrp.img"))
    patch_updater_script(os.path.join(STAGE, "META-INF", "com", "google", "android", "updater-script"))
    for part in ("system", "vendor"):
        open(os.path.join(STAGE, f"{part}.patch.dat"), "wb").close()


def stage_parts(packed):
    """packed: {partizione: (br, transfer_list)} copiati nello stage."""
    for part, (br, tl) in packed.items():
        shutil.copy2(br, os.path.join(STAGE, f"{part}.new.dat.br"))
        shutil.copy2(tl, os.path.join(STAGE, f"{part}.transfer.list"))


def zip_stage(out_zip):
    members = ZIP_MEMBERS + ["twrp.img"]
    missing = [m for m in members if not os.path.exists(os.path.join(STAGE, m))]
    if missing:
        raise ToolchainError(f"staging incompleto, mancano: {', '.join(missing)}")
    if os.path.exists(out_zip):
        os.remove(out_zip)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_STORED) as z:
        for m in members:
            p = os.path.join(STAGE, m)
            if os.path.isdir(p):
                for base, _dirs, files in os.walk(p):
                    for f in sorted(files):
                        full = os.path.join(base, f)
                        z.write(full, os.path.relpath(full, STAGE).replace(os.sep, "/"))
            else:
                z.write(p, m)
    print(f"  {out_zip} ({os.path.getsize(out_zip)} byte)")
    return out_zip


def patch_updater_script(path):
    """Aggiunge il flash della TWRP su FOTAKernel dopo quello del boot."""
    s = open(path, encoding="utf-8").read()
    if "FOTAKernel" in s:
        print("  updater-script: flash TWRP già presente")
        return
    if TWRP_ANCHOR not in s:
        raise ToolchainError("updater-script: anchor del flash boot non trovata")
    open(path, "w", encoding="utf-8", newline="\n").write(
        s.replace(TWRP_ANCHOR, TWRP_ANCHOR + TWRP_ADD))
    print("  updater-script: flash TWRP su FOTAKernel aggiunto")


def default_output(src):
    """Nome dello zip dal nome della sorgente, senza i marcatori della build originale."""
    stem = source_name(src)
    for marker in ("-UNOFFICIAL", "-KSU", "-lilac"):
        stem = stem.replace(marker, "")
    return os.path.join(ROOT, f"{stem}-lilac-appliance-KSU-debloat.zip")


def variant_name(out_zip):
    base, ext = os.path.splitext(out_zip)
    return f"{base}-fbe{ext}"


# ---------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(description="Build della ROM appliance-hotspot lilac (macOS/Windows).")
    ap.add_argument("src", nargs="?", help="zip OTA sorgente (variante KSU) o sua cartella estratta")
    ap.add_argument("-o", "--out", help="zip di output (default: dal nome della sorgente)")
    ap.add_argument("--boot", help="boot.img al posto di quello della sorgente, con lo stesso kernel")
    ap.add_argument("--twrp", help="img TWRP al posto di quella del repository")
    ap.add_argument("--work", help="directory di lavoro (default: temp di sistema)")
    ap.add_argument("--repack-only", action="store_true",
                    help="salta sorgente e modifiche: ripacchettizza EXTRACTED/*.img")
    ap.add_argument("--no-vendor-edit", action="store_true",
                    help="lascia attiva la File Based Encryption nello zip principale")
    ap.add_argument("--fbe-variant", action="store_true",
                    help="produce anche lo zip -fbe con la cifratura di serie")
    ap.add_argument("--no-boot-patch", action="store_true",
                    help="boot.img senza i parametri del kernel aggiunti dalla ROM")
    ap.add_argument("--keep-32bit", action="store_true",
                    help="solo diagnosi: lascia lo zygote a 32 bit, se il telefono non si avviasse senza")
    ap.add_argument("--dry-run", action="store_true", help="enumera le modifiche senza toccare nulla")
    ap.add_argument("--no-imou-gw", action="store_true",
                    help="non aggiungere il gateway delle telecamere (go2rtc, servizio imou-gw)")
    a = ap.parse_args()

    if not a.repack_only and not a.src:
        ap.error("serve la sorgente (zip o cartella) oppure --repack-only")
    if a.fbe_variant and a.no_vendor_edit:
        ap.error("--fbe-variant e --no-vendor-edit insieme produrrebbero due zip uguali")

    if not a.twrp:
        if not os.path.isfile(TWRP_IMAGE) or sha256_of(TWRP_IMAGE) != TWRP_SHA256:
            raise ToolchainError(f"{TWRP_IMAGE} assente o con sha256 diverso da quello atteso")
        a.twrp = TWRP_IMAGE

    tc = Toolchain(TOOLS, work=a.work)
    print(tc.describe())
    os.makedirs(EXTRACTED, exist_ok=True)
    out_zip = a.out or default_output(a.src or ROOT)
    boot_args = None if a.no_boot_patch else boot_patch.DEFAULT_ARGS
    src_dir = None
    variant_img = os.path.join(EXTRACTED, "vendor_fbe.img")

    if not a.repack_only:
        step(0, "asset di terzi (download e hash)")
        assets_list = app.ASSETS + tailscale_system.ASSETS + ([] if a.no_imou_gw else gateway.ASSETS)
        assets = fetch_assets(assets_list)

        step(1, "sorgente")
        pristine_dir = os.path.join(EXTRACTED, source_name(a.src))
        src_dir = prepare_source(a.src, pristine_dir)
        os.makedirs(pristine_dir, exist_ok=True)

        step(2, "brotli -d + sdat2img")
        images = {p: to_raw_image(tc, src_dir, p, pristine_dir) for p in ("system", "vendor")}

        step(3, "system.img: modifiche, debloat, servizio appliance, OpenSSH, Tailscale, gateway")
        n = app.apply_system(tc, images["system"], assets, a.dry_run, keep_32bit=a.keep_32bit)
        print(f"  file rimossi: {n}")
        image_patches.apply_system_patches(tc, images["system"], a.dry_run)
        openssh_system.apply_openssh(tc, images["system"], a.dry_run)
        tailscale_system.apply_tailscale(tc, images["system"], assets, a.dry_run)
        if not a.no_imou_gw:
            gateway.apply_gateway(tc, images["system"], assets, a.dry_run)

        step(4, "vendor.img: modifiche, debloat, solo 64 bit e File Based Encryption")
        app.apply_vendor_debloat(tc, images["vendor"], a.dry_run)
        image_patches.apply_vendor_patches(tc, images["vendor"], a.dry_run)
        if not a.keep_32bit:
            app.apply_64bit_only(tc, images, a.dry_run)
        if a.fbe_variant and not a.dry_run:
            shutil.copyfile(images["vendor"], variant_img)
            print(f"  copia per la variante -fbe: {variant_img}")
        if not a.no_vendor_edit:
            app.apply_vendor_fbe_off(tc, images["vendor"], a.dry_run)
    else:
        images = {p: os.path.join(EXTRACTED, f"{p}.img") for p in ("system", "vendor")}
        for p, i in images.items():
            if not os.path.isfile(i):
                raise ToolchainError(f"manca {i} (serve per --repack-only)")
        if a.fbe_variant and not os.path.isfile(variant_img):
            raise ToolchainError(f"manca {variant_img} (serve per --fbe-variant con --repack-only)")

    if a.dry_run:
        print("\n[DRY-RUN] nessun pacchetto prodotto.")
        return 0

    step(5, "e2fsck -fyD + resize2fs -M")
    for img in list(images.values()) + ([variant_img] if a.fbe_variant else []):
        fsck_shrink(tc, img)
    check_system_size(images["system"])

    step(6, "img2simg + img2sdat + brotli")
    packed = {p: pack_image(tc, img, p) for p, img in images.items()}
    packed_variant = pack_image(tc, variant_img, "vendor", "out_fbe") if a.fbe_variant else None

    step(7, "boot, staging e zip")
    prepare_stage(src_dir, a.twrp, a.boot, boot_args)
    stage_parts(packed)
    zips = [zip_stage(out_zip)]
    if packed_variant:
        stage_parts({"vendor": packed_variant})
        zips.append(zip_stage(variant_name(out_zip)))
        stage_parts({"vendor": packed["vendor"]})

    print("\n=== FATTO ===")
    for z in zips:
        print(f"OTA -> {z} ({os.path.getsize(z)} byte)")
    print("Flash: recovery -> Format Data (obbligatorio passando da un'altra ROM) -> sideload.")
    print("Al primo avvio il servizio appliance completa il provisioning, installa il manager "
          "KernelSU e accende hotspot e dati; SSID e password dell'hotspot si impostano in Impostazioni.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ToolchainError as e:
        print(f"\nERRORE: {e}", file=sys.stderr)
        sys.exit(1)
