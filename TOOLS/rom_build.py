#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Orchestratore end-to-end della ROM appliance-hotspot lilac. Identico su macOS e
Windows: le differenze di piattaforma stanno tutte in rom_toolchain.py, le
modifiche alle immagini in appliance_system.py.

Non chiamarlo a mano: usa gli entry point
    macOS   ->  bash TOOLS/build-rom.sh   <ota-sorgente.zip>
    Windows ->  TOOLS\\build-rom.cmd       <ota-sorgente.zip>

Pipeline (build completa):
  1) unzip dell'OTA sorgente            (zipfile, nessuna dipendenza da 7z/unzip)
  2) brotli -d  system/vendor .dat.br   -> .dat
  3) sdat2img                           -> EXTRACTED/{system,vendor}.img (raw ext4)
  4) debloat + aggiunte                 (appliance_system)
  5) e2fsck -fyD  ->  resize2fs -M  ->  e2fsck -fy
  6) img2simg -> img2sdat (v4) -> brotli -q9
  7) staging in EXTRACTED/stage + zip finale (store, non firmato -> flash TWRP)

Con --repack-only si salta 1-4 e si ripacchettizzano le immagini gia' presenti in
EXTRACTED/ (utile dopo una modifica chirurgica fatta a mano).

Lo zip prodotto NON e' firmato: si flasha da TWRP. L'APK del manager KernelSU
finisce in /system/etc/ksu/ e va installato dall'utente al primo boot (vedi
appliance_system.py per il perche').

@since 26/07/26 Mattia Alesi
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import appliance_system as app  # noqa: E402
from rom_toolchain import Toolchain, ToolchainError  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
EXTRACTED = os.path.join(ROOT, "EXTRACTED")
STAGE = os.path.join(EXTRACTED, "stage")

KSU_APK = os.path.join(TOOLS, "KernelSU_Next_v3.2.0_33129-release.apk")
ALPHA_APK = os.path.join(
    ROOT, "com.alphainventor.filemanager_3.8.2-2103082_minAPI21(nodpi)_apkmirror.com.apk")

# Contenuto dello zip OTA, nell'ordine in cui va scritto
ZIP_MEMBERS = ["META-INF", "install", "system.new.dat.br", "system.transfer.list",
               "system.patch.dat", "vendor.new.dat.br", "vendor.transfer.list",
               "vendor.patch.dat", "boot.img"]
SRC_NEEDED = ["system.new.dat.br", "system.transfer.list", "vendor.new.dat.br",
              "vendor.transfer.list", "boot.img"]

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


# ----------------------------------------------------------------- 1) unzip ---
def extract_source(src_zip, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(src_zip) as z:
        names = z.namelist()
        missing = [n for n in SRC_NEEDED if n not in names]
        if missing:
            raise ToolchainError(f"lo zip sorgente non contiene: {', '.join(missing)}")
        for n in names:
            if n.startswith(("META-INF/", "install/")) or n in SRC_NEEDED:
                z.extract(n, dest)
    print(f"  estratto in {dest}")


# ------------------------------------------------- 2-3) .dat.br -> raw ext4 ---
def to_raw_image(tc, src_dir, part):
    br = os.path.join(src_dir, f"{part}.new.dat.br")
    dat = os.path.join(tc.work, f"{part}.new.dat")
    img = os.path.join(EXTRACTED, f"{part}.img")
    print(f"  {part}: brotli -d")
    tc.brotli_decompress(br, dat)
    print(f"  {part}: sdat2img -> {img}")
    if os.path.exists(img):
        os.remove(img)
    run_helper("sdat2img.py", os.path.join(src_dir, f"{part}.transfer.list"), dat, img)
    os.remove(dat)
    print(f"  {part}.img = {os.path.getsize(img)} byte")
    return img


# ------------------------------------------------------- 5) fsck + shrink -----
def fsck_shrink(tc, img):
    tc.fsck(img, rebuild_dirs=True)   # -D: purga i dirent con inode 0
    tc.shrink(img)
    tc.fsck(img)
    print(f"  {os.path.basename(img)} = {os.path.getsize(img)} byte")


# --------------------------------------------------------- 6) raw -> .dat.br --
def pack_image(tc, img, part):
    sparse = os.path.join(tc.work, f"{part}_sparse.img")
    print(f"  {part}: img2simg")
    run_helper("img2simg.py", img, sparse)
    print(f"  {part}: img2sdat -v 4")
    out = os.path.join(tc.work, "out")
    os.makedirs(out, exist_ok=True)
    run_helper("img2sdat.py", sparse, "-o", out, "-v", "4", "-p", part)
    os.remove(sparse)
    print(f"  {part}: brotli -q9")
    br = os.path.join(out, f"{part}.new.dat.br")
    tc.brotli_compress(os.path.join(out, f"{part}.new.dat"), br)
    os.remove(os.path.join(out, f"{part}.new.dat"))
    print(f"  {part}.new.dat.br = {os.path.getsize(br)} byte")
    return br, os.path.join(out, f"{part}.transfer.list")


# ------------------------------------------------------------- 7) staging -----
def stage_and_zip(src_dir, packed, out_zip, twrp=None):
    """packed: {part: (br, transfer_list)}. src_dir=None -> riusa lo stage."""
    os.makedirs(STAGE, exist_ok=True)
    if src_dir:
        for d in ("META-INF", "install"):
            dst = os.path.join(STAGE, d)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(os.path.join(src_dir, d), dst)
        shutil.copy2(os.path.join(src_dir, "boot.img"), os.path.join(STAGE, "boot.img"))
        for part in ("system", "vendor"):
            for name in (f"{part}.new.dat.br", f"{part}.transfer.list"):
                s = os.path.join(src_dir, name)
                if os.path.isfile(s):
                    shutil.copy2(s, os.path.join(STAGE, name))

    for part, (br, tl) in packed.items():
        shutil.copy2(br, os.path.join(STAGE, f"{part}.new.dat.br"))
        shutil.copy2(tl, os.path.join(STAGE, f"{part}.transfer.list"))
    for part in ("system", "vendor"):
        open(os.path.join(STAGE, f"{part}.patch.dat"), "wb").close()

    members = list(ZIP_MEMBERS)
    if twrp:
        shutil.copy2(twrp, os.path.join(STAGE, "twrp.img"))
        members.append("twrp.img")
        patch_updater_script(os.path.join(
            STAGE, "META-INF", "com", "google", "android", "updater-script"))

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
    return out_zip


def patch_updater_script(path):
    """Aggiunge il flash della TWRP su FOTAKernel dopo quello del boot."""
    s = open(path, encoding="utf-8").read()
    if "FOTAKernel" in s:
        print("  updater-script: flash TWRP gia' presente")
        return
    if TWRP_ANCHOR not in s:
        raise ToolchainError("updater-script: anchor del flash boot non trovata")
    open(path, "w", encoding="utf-8", newline="\n").write(
        s.replace(TWRP_ANCHOR, TWRP_ANCHOR + TWRP_ADD))
    print("  updater-script: flash TWRP su FOTAKernel aggiunto")


# ---------------------------------------------------------------------- main --
def main():
    ap = argparse.ArgumentParser(
        description="Build della ROM appliance-hotspot lilac (macOS/Windows).")
    ap.add_argument("src", nargs="?", help="zip OTA sorgente (variante KSU)")
    ap.add_argument("-o", "--out", help="zip di output (default: accanto al progetto)")
    ap.add_argument("--twrp", help="img TWRP da flashare su FOTAKernel (opzionale)")
    ap.add_argument("--parts", default="system,vendor",
                    help="partizioni da ripacchettizzare (default system,vendor)")
    ap.add_argument("--work", help="directory di lavoro (default: temp di sistema)")
    ap.add_argument("--repack-only", action="store_true",
                    help="salta unzip/debloat: ripacchettizza EXTRACTED/*.img")
    ap.add_argument("--no-vendor-edit", action="store_true",
                    help="non disattivare la File Based Encryption in fstab.lilac")
    ap.add_argument("--dry-run", action="store_true",
                    help="enumera le modifiche senza toccare nulla")
    a = ap.parse_args()

    if not a.repack_only and not a.src:
        ap.error("serve lo zip OTA sorgente (oppure --repack-only)")
    parts = [p.strip() for p in a.parts.split(",") if p.strip()]

    tc = Toolchain(TOOLS, work=a.work)
    print(tc.describe())
    os.makedirs(EXTRACTED, exist_ok=True)
    out_zip = a.out or os.path.join(ROOT, "lineage-22.2-lilac-appliance-KSU.zip")
    src_dir = None

    if not a.repack_only:
        step(1, "estrazione OTA sorgente")
        src_dir = os.path.join(tc.work, "src")
        if os.path.isdir(src_dir):
            shutil.rmtree(src_dir)
        extract_source(a.src, src_dir)

        step(2, "brotli -d + sdat2img")
        images = {p: to_raw_image(tc, src_dir, p) for p in parts}

        step(3, "debloat + aggiunte su system.img")
        n = app.apply_system(tc, images["system"], KSU_APK, ALPHA_APK, a.dry_run)
        print(f"  file rimossi: {n}")

        if "vendor" in images and not a.no_vendor_edit:
            step(4, "vendor.img: disattivazione File Based Encryption")
            app.apply_vendor(tc, images["vendor"], a.dry_run)
    else:
        images = {p: os.path.join(EXTRACTED, f"{p}.img") for p in parts}
        for p, i in images.items():
            if not os.path.isfile(i):
                raise ToolchainError(f"manca {i} (serve per --repack-only)")

    if a.dry_run:
        print("\n[DRY-RUN] nessun pacchetto prodotto.")
        return 0

    step(5, "e2fsck -fyD + resize2fs -M")
    for img in images.values():
        fsck_shrink(tc, img)

    step(6, "img2simg + img2sdat + brotli")
    packed = {p: pack_image(tc, img, p) for p, img in images.items()}

    step(7, "staging + zip finale")
    stage_and_zip(src_dir, packed, out_zip, a.twrp)
    print(f"\n=== FATTO ===\nOTA -> {out_zip} ({os.path.getsize(out_zip)} byte)")
    print("Flash: TWRP -> Format Data -> sideload. Al primo boot installa l'APK "
          "del manager da /system/etc/ksu/.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ToolchainError as e:
        print(f"\nERRORE: {e}", file=sys.stderr)
        sys.exit(1)
