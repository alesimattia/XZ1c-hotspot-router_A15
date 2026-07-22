#!/bin/bash
# Patch offline della boot.img con Magisk v30.7, eseguendo il vero boot_patch.sh
# (procedura autorevole) sotto Git-bash, con magiskboot Windows (PinNaCode) come
# unico binario eseguito. I binari ARM (magiskinit/magisk/init-ld/stub) vengono
# solo inseriti nel cpio come dati, mai eseguiti su PC.
#
# Device lilac: 2SI moderno (ramdisk con init), NON legacy-SAR -> LEGACYSAR=false.
# system.img e' stato modificato -> KEEPVERITY=false (nessun blocco dm-verity).
#
# @since 16/07/26 Mattia Alesi
set -e
export PATH="/c/Program Files/Git/mingw64/bin:/c/Program Files/Git/usr/bin:$PATH"

MB="/a/xz/TOOLS/MAGISK/magiskboot.exe"
APK="/a/xz/TOOLS/MAGISK/magisk_apk"
SRC_BOOT="/c/xz/rom_extracted/boot.img"
WORK="/c/xz/work/bootpatch"
OUT="/c/xz/out/boot.img"     # boot patchata (rootata)

rm -rf "$WORK"; mkdir -p "$WORK"; cd "$WORK"

cp "$SRC_BOOT" boot.img
cp "$APK/assets/boot_patch.sh" .
cp "$APK/assets/util_functions.sh" .
cp "$APK/lib/arm64-v8a/libmagiskinit.so" magiskinit
cp "$APK/lib/arm64-v8a/libmagisk.so"     magisk
cp "$APK/lib/arm64-v8a/libinit-ld.so"    init-ld
cp "$APK/assets/stub.apk"                stub.apk
cp "$MB" mb_real.exe
echo "  magiskboot reale: $(stat -c%s mb_real.exe) byte"

# shim: boot_patch.sh invoca ./magiskboot (senza .exe) -> binario reale mb_real.exe
cat > magiskboot <<'SH'
#!/bin/bash
exec "$(dirname "$0")/mb_real.exe" "$@"
SH
chmod +x magiskboot mb_real.exe magiskinit magisk init-ld stub.apk

# ambiente/flag (default Magisk per device 2SI standard)
export SOURCEDMODE=1 BOOTMODE=false
export KEEPVERITY=false KEEPFORCEENCRYPT=false PATCHVBMETAFLAG=false RECOVERYMODE=false LEGACYSAR=false
ui_print(){ echo "  $*"; }
abort(){ echo "ABORT: $*" >&2; exit 1; }
grep_prop(){ return 1; }

echo "=== esecuzione boot_patch.sh (Magisk v30.7) ==="
. ./boot_patch.sh boot.img

if [ ! -f new-boot.img ]; then
  echo "ERRORE: new-boot.img non prodotto"; exit 1
fi
mkdir -p /c/xz/out
cp -f new-boot.img "$OUT"
echo "=== OK: boot rootata -> $OUT ($(stat -c%s "$OUT") byte) ==="

echo "=== verifica: re-unpack e presenza Magisk nel ramdisk ==="
rm -rf verify && mkdir verify && cd verify
cp "$OUT" nb.img
../mb_real.exe unpack nb.img >/dev/null 2>&1
../mb_real.exe cpio ramdisk.cpio "ls" 2>/dev/null | grep -iE "overlay.d|magisk|\binit\b" || true
echo "test stato (1 = magisk-patched atteso):"
../mb_real.exe cpio ramdisk.cpio "test"; echo "cpio-test rc=$?"
