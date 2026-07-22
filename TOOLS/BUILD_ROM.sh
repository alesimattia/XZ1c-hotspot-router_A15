#!/bin/bash
# Processo UNICO: dalla OTA sorgente al pacchetto appliance finale, in una sola
# esecuzione. Stagia i tool su C:\xz (A: subst e' invisibile ai processi figli),
# estrae, applica il debloat completo, build.prop, pre-installa il Manager KSU,
# compatta e riassembla lo zip (boot KernelSU e vendor invariati, TWRP su FOTAKernel).
#
# Uso:  bash BUILD_ROM.sh [ZIP_SORGENTE]
#   default ZIP_SORGENTE = C:/xz/lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip
# Output: C:\xz\lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip
# @since 22/07/26 Mattia Alesi
set -e
export PATH="/c/Program Files/Git/mingw64/bin:/c/Program Files/Git/usr/bin:$PATH"
SZ="/c/Program Files/7-Zip/7z.exe"
TOOLS="/a/xz/TOOLS"
SRC="${1:-C:/xz/lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip}"
W=/c/xz ; E2="$W/e2fsprogs" ; IMG="C:/xz/rom_extracted/system.img"

echo "### 0) stage tool su C: ###"
mkdir -p "$W/out"
rm -rf "$E2"; cp -rf "$TOOLS/e2fsprogs" "$E2"
for f in debloat.py apply_buildprop.py install_sysapp.py img2simg.py \
         sdat2img.py img2sdat.py common.py blockimgdiff.py sparse_img.py rangelib.py; do
  cp -f "$TOOLS/$f" "$W/$f"
done
cp -f "$TOOLS/KernelSU-Next-v3.3.0.apk" "$W/KernelSU-Next-v3.3.0.apk"

echo "### 1) estrazione OTA sorgente ###"
rm -rf "$W/rom_extracted"; mkdir -p "$W/rom_extracted"
"$SZ" x "$SRC" -o"C:/xz/rom_extracted" -y >/dev/null

echo "### 2) system: brotli -d + sdat2img ###"
cd "$W/rom_extracted"
brotli -d -f -o system.new.dat system.new.dat.br
python C:/xz/sdat2img.py system.transfer.list system.new.dat system.img | tail -1

echo "### 3) debloat unico ###"
python C:/xz/debloat.py "$IMG" --apply | tail -4

echo "### 4) e2fsck -fyD (purga dirent fantasma) ###"
"$E2/e2fsck.exe" -fyD "$IMG" >/dev/null 2>&1 || true

echo "### 5) build.prop (locale/usb/sound/setupwizard/storage_manager) ###"
python C:/xz/apply_buildprop.py "$IMG" >/dev/null 2>&1 || true

echo "### 6) pre-install Manager KernelSU-Next ###"
python C:/xz/install_sysapp.py "$IMG" C:/xz/KernelSU-Next-v3.3.0.apk KernelSUNext | tail -2

echo "### 7) fsck + shrink ###"
"$E2/e2fsck.exe" -fy "$IMG" >/dev/null 2>&1 || true
"$E2/resize2fs.exe" -M "$IMG" 2>&1 | tail -1
"$E2/e2fsck.exe" -fy "$IMG" >/dev/null 2>&1 || true

echo "### 8) img2simg + img2sdat + brotli ###"
python C:/xz/img2simg.py "$IMG" C:/xz/out/system.sparse.img | tail -1
rm -f C:/xz/out/system.new.dat C:/xz/out/system.transfer.list
python C:/xz/img2sdat.py C:/xz/out/system.sparse.img -o C:/xz/out -v 4 -p system | tail -1
brotli -q 9 -f -o C:/xz/out/system.new.dat.br C:/xz/out/system.new.dat

echo "### 9) assemble zip finale ###"
bash "$TOOLS/assemble_zip.sh"
echo "### FATTO: processo unico completato ###"
