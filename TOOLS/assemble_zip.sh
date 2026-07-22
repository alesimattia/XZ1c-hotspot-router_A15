#!/bin/bash
# Assembla l'OTA finale appliance (base KSU): system debloatato + vendor/boot invariati
# (boot gia' rootato KernelSU) + TWRP su FOTAKernel + app KernelSU-Next + modulo animazioni.
# NIENTE Magisk, NIENTE recovery.img stock. Zip creato in C:\xz (A: troppo piccolo).
#
# Prerequisiti:
#   /c/xz/out/system.new.dat.br + system.transfer.list   (system debloatato)
#   /c/xz/rom_extracted/{vendor.new.dat.br,vendor.transfer.list,boot.img,META-INF,install}
#   /a/xz/twrp-3.7.0_9-0-lilac.img
#   /a/xz/TOOLS/KernelSU-Next-v3.3.0.apk
#   /a/xz/TOOLS/magisk_module/{module.prop,service.sh}
#   /a/xz/TOOLS/module_installer.sh   (update-binary del modulo, formato Magisk/KSU)
# @since 16/07/26 Mattia Alesi
set -e
export PATH="/c/Program Files/Git/mingw64/bin:/c/Program Files/Git/usr/bin:$PATH"
SZ="/c/Program Files/7-Zip/7z.exe"

OUT="/c/xz/out"; ROM="/c/xz/rom_extracted"; STAGE="/c/xz/stage"; TOOLS="/a/xz/TOOLS"
FINAL="C:/xz/lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip"
MODULE="C:/xz/appliance_tweaks-ksu.zip"

# ---- 1) Modulo animazioni/provisioning (formato Magisk, compatibile KSU-Next) ----
echo "=== Modulo ==="
MMOD="/c/xz/stage_module"; rm -rf "$MMOD"; mkdir -p "$MMOD/META-INF/com/google/android"
cp "$TOOLS/magisk_module/module.prop" "$MMOD/"
cp "$TOOLS/magisk_module/service.sh"  "$MMOD/"
cp "$TOOLS/module_installer.sh" "$MMOD/META-INF/com/google/android/update-binary"
printf '#MAGISK\n' > "$MMOD/META-INF/com/google/android/updater-script"
rm -f "$MODULE"; ( cd "$MMOD" && "$SZ" a -tzip -mx=1 "$MODULE" module.prop service.sh META-INF >/dev/null )
echo "modulo -> $MODULE ($(stat -c%s "$MODULE") byte)"

# ---- 2) Staging OTA ----
echo "=== Staging ==="
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -r "$ROM/META-INF" "$STAGE/"; cp -r "$ROM/install" "$STAGE/"
cp "$OUT/system.new.dat.br" "$STAGE/"; cp "$OUT/system.transfer.list" "$STAGE/"; printf '' > "$STAGE/system.patch.dat"
cp "$ROM/vendor.new.dat.br" "$STAGE/"; cp "$ROM/vendor.transfer.list" "$STAGE/"; printf '' > "$STAGE/vendor.patch.dat"
cp "$ROM/boot.img" "$STAGE/boot.img"                 # boot KSU invariato (root gia' presente)
cp "/a/xz/twrp-3.7.0_9-0-lilac.img" "$STAGE/twrp.img"
cp "$TOOLS/KernelSU-Next-v3.3.0.apk" "$STAGE/KernelSU-Next-v3.3.0.apk"
cp "$MODULE" "$STAGE/appliance_tweaks-ksu.zip"

# ---- 3) updater-script: flash TWRP su FOTAKernel (dopo boot). NIENTE recovery stock ----
echo "=== updater-script ==="
python - "$STAGE/META-INF/com/google/android/updater-script" <<'PY'
import sys
p=sys.argv[1]; s=open(p,encoding='utf-8').read()
anchor='package_extract_file("boot.img", "/dev/block/bootdevice/by-name/boot");'
add='\nui_print("Flashing TWRP recovery to FOTAKernel...");\npackage_extract_file("twrp.img", "/dev/block/bootdevice/by-name/FOTAKernel");'
if 'FOTAKernel' not in s and anchor in s:
    open(p,'w',encoding='utf-8',newline='\n').write(s.replace(anchor, anchor+add)); print("  TWRP flash aggiunto")
else: print("  anchor mancante o gia' presente")
PY

# ---- 4) Zip finale ----
echo "=== Zip ==="; rm -f "$FINAL"
( cd "$STAGE" && "$SZ" a -tzip -mx=1 "$FINAL" \
    META-INF install system.new.dat.br system.transfer.list system.patch.dat \
    vendor.new.dat.br vendor.transfer.list vendor.patch.dat \
    boot.img twrp.img KernelSU-Next-v3.3.0.apk appliance_tweaks-ksu.zip >/dev/null )
cp -f "$MODULE" "/a/xz/appliance_tweaks-ksu.zip" 2>/dev/null || true
echo "=== FATTO ==="; echo "OTA -> $FINAL ($(stat -c%s "$FINAL") byte)"
"$SZ" l "$FINAL" | tail -18
