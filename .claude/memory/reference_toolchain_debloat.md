---
name: reference-toolchain-debloat
description: Toolchain e tecniche Windows-native (no WSL) per debloat/repack OTA LineageOS lilac — debugfs delete-in-place, root Magisk-offline O KernelSU-in-kernel, TWRP, con i caveat scoperti
metadata:
  type: reference
---

Progetto `A:\xz`: debloat OTA block-based di LineageOS 22.2 (Android 15) per Sony XZ1 Compact `lilac`. OTA = brotli(.br) → sparse dat → ext4. Vincoli: no WSL, script in `A:\xz\TOOLS`. Caratteristiche della ROM sorgente in [[reference-rom-lilac-ksu]].

## Vincolo ambiente CRITICO — drive A: subst
`A:` e' un drive **subst** visibile alla shell (git-bash vede `/a`) ma NON ai **processi figli Windows** (python `C:\Python314`, 7z): con path `A:\...` falliscono (`os.path.exists('A:/...')`=False anche se cwd mostra A:). => il **processing binario si fa in `C:\xz`**; gli artefatti/tool si copiano in A: con bash. NB: git-bash PUO' eseguire binari da `/a/...` (es. magiskboot), ma python/7z NO. Lo **zip finale** entra in A: solo se c'e' spazio libero (A: e' 2,4 GB): dipende da cosa c'e' in A: — per default tenerlo in `C:\xz`.

## Toolchain (percorsi/versioni)
- brotli 1.1.0: `C:\Program Files\Git\mingw64\bin\brotli.exe`
- 7-Zip: `C:\Program Files\7-Zip\7z.exe` (git-bash NON ha `zip`; usare `7z a -tzip -mx=1`). 7z NON vede A: (subst) → scrivere zip in C: e copiare in A: con bash.
- python 3.14: `C:\Python314` (ha modulo builtin `compression.zstd`)
- **e2fsprogs**: bundle self-contained (exe + DLL Cygwin) in `A:\xz\TOOLS\e2fsprogs` (debugfs/resize2fs/e2fsck/dumpe2fs/mke2fs/tune2fs, v1.44.5; testato standalone). Per gli script python va **staged su C:** (`C:\xz\e2fsprogs`) perche' A: e' invisibile ai processi figli. (Origine: Cygwin quiet-install; MSYS2 non ha e2fsprogs.)
- **Magisk = root ALTERNATIVO a KSU**, isolato in `A:\xz\TOOLS\MAGISK\`: `Magisk-v30.7.apk`, `magiskboot.exe` (PinNaCode 3rd-party), `magisk_apk/` (boot_patch.sh, util_functions.sh, stub.apk, module_installer.sh, lib/arm64-v8a/*), `patch_boot.sh` (path interni → `TOOLS/MAGISK/`). ⚠️ Magisk e KernelSU sono mutuamente esclusivi: la build appliance usa KSU-in-kernel → Magisk NON si applica. Serve solo per un boot NON-KSU (es. variante liscia). Rimossi invece i doppioni: MagiskPatcher.zip (GUI), mb_svoboda, gli archivi .zip.
- Root Manager KSU: `A:\xz\TOOLS\KernelSU-Next-v3.3.0.apk` (Manager per build con KernelSU-Next nel kernel). `module_installer.sh` (update-binary modulo) in `TOOLS\`.
- helper OTA: sdat2img.py, img2sdat.py, common.py, blockimgdiff.py, sparse_img.py, rangelib.py + custom `img2simg.py` (raw→sparse).
- **`BUILD_ROM.sh`** = orchestratore del **processo UNICO** end-to-end (stage tool su C: → estrai OTA → brotli/sdat2img → debloat → e2fsck -fyD → build.prop → install KSU manager → resize2fs -M → img2simg/img2sdat/brotli → assemble_zip). Uso: `bash A:\xz\TOOLS\BUILD_ROM.sh <zip-sorgente>`.
- script custom in TOOLS: `debloat.py` (rimozioni, unica passata), `apply_buildprop.py`, `install_sysapp.py` (pre-installa un APK come app di sistema), `img2simg.py`, `assemble_zip.sh`. Modulo: `magisk_module/{module.prop,service.sh}` + `module_installer.sh` (update-binary formato Magisk/KSU, usato da assemble_zip).

## Pipeline (automatizzata da `BUILD_ROM.sh`, processo unico)
1. `brotli -d system.new.dat.br` → .dat ; `python sdat2img.py system.transfer.list system.new.dat system.img` (raw ext4).
2. Enumerazione: debugfs `ls -l -p` (preferito) o `7z x system.img` (read-only; 7z PERDE xattr/SELinux → solo lettura nomi, MAI per rebuild).
3. Cancellazioni **in-place con debugfs** (preserva perms/uid/gid/caps/label SELinux → niente rebuild, niente bootloop da relabel). `debloat.py --dry-run|--apply` (lista unica completa, una passata).
4. **`e2fsck -fyD`** (il `-D` e' OBBLIGATORIO: ricostruisce le dir e purga i dirent fantasma con inode 0 lasciati dal `rm` batch — vedi caveat). Poi `resize2fs -M` (shrink) e `e2fsck -fy`.
5. build.prop / app di sistema: `apply_buildprop.py`, `install_sysapp.py` (workaround write+link).
6. `python img2simg.py raw sparse` → `python img2sdat.py sparse -o out -v 4 -p system` → `brotli -q9`.
7. Zip con 7z, creato in C: e copiato in A: se ci sta.

## debugfs: quirk e workaround (v1.44.5)
- Path immagine come arg: accetta `C:/xz/...`. File LOCALI dentro i comandi (dump/write/ea_set -f) richiedono `/cygdrive/c/...`. **Niente virgolette** attorno ai path.
- **MSYS_NO_PATHCONV=1**: necessario quando si fa il PARSING con `awk -F/`/`cut -d/` (MSYS converte l'arg `/` in un path Windows → errori tipo "delimiter must be a single character" o awk vuoto). MA rompe gli arg di path per **python Windows** (`/c/xz/x` → `A:\c\xz\x`): quindi NON impostarlo nella stessa riga in cui invochi python; usarlo solo per debugfs/awk. Per python passare path stile `C:/xz/...`.
- Formato `ls -l -p`: `/inode/mode/uid/gid/name/size/` (mode `04*`=dir, `10*`=file, `12*`=symlink); nome = 6° campo (`cut -d/ -f6` o `awk -F/ '{print $6}'`).
- **BUG `write`**: alloca l'inode ma NON crea la voce di dir nelle directory con extent (flag 0x80000 = tutte /system/*). `mkdir`/`ln`/`rm`/`rmdir` funzionano. Workaround scrittura file: `write src dest` → catturare `Allocated inode: N` → `link <N> dest` → `sif dest mode 0100644/0100600` + `sif uid 0` + `sif gid 0` → `ea_set -f ctx.bin dest security.selinux` con ctx.bin=`u:object_r:system_file:s0\0` (26 B, NUL finale; `ea_set` senza -f perde il NUL = 25 B). Vedi `apply_buildprop.py`/`install_sysapp.py`.
- **Dirent fantasma**: il `rm` batch (`-f` cmdfile) puo' lasciare una voce di dir con **inode 0**: `ls` la mostra, `stat`/`rm` dicono "File not found". `e2fsck -fy` normale NON la rimuove; **`e2fsck -fyD`** (Pass 2 / rebuild dir) SI. (Il -D su FS pieno stampa "Failed to optimize ... Could not allocate block": innocuo.)
- Niente `rm -r`: ricorsione manuale (walk con `ls -l -p`, rm dei file, poi rmdir bottom-up).
- `cat` di file binari via debugfs rompe la decodifica cp1252 di python subprocess (usare `dump` o gestire bytes; l'AttributeError finale sul `cat` di verifica in apply_buildprop e' cosmetico).

## Marker binari nel kernel — usare grep -a, NON strings
Per cercare KernelSU/Magisk nel kernel decompresso: **`grep -aoiE`** (binary grep). `strings|grep` ha dato FALSO NEGATIVO (0 match) mentre `grep -a` ne trovava 294. Kernel decompresso da `magiskboot unpack` (magic `0000 7614`, ~44 MB).

## Root — due casi
- **Boot con KernelSU gia' integrato** (es. build KSU justinlin099): NON patchare, lasciare `boot.img` intatto; pre-installare il **Manager KernelSU-Next** come app di sistema con `install_sysapp.py` (+ apk nello zip). Caveat firma-manager (vedi [[reference-rom-lilac-ksu]]).
- **Boot stock non rootato** → **Magisk offline**: eseguire il VERO `boot_patch.sh` dell'apk sotto git-bash con shim `magiskboot`→`mb_real.exe` (nome DISTINTO: se lo shim punta a magiskboot.exe che e' a sua volta lo shim → loop infinito/hang). Env: `SOURCEDMODE=1 BOOTMODE=false` + definire `ui_print/abort/grep_prop`; flag lilac: `KEEPVERITY=false KEEPFORCEENCRYPT=false LEGACYSAR=false RECOVERYMODE=false PATCHVBMETAFLAG=false`. OK = ramdisk con `init`(=magiskinit ~200KB) + `overlay.d/sbin/magisk.xz`. L'exit1 finale del `cpio ... test` (ritorna 1 = "magisk-patched") e' ATTESO. (KernelSU NON e' aggiungibile offline a un boot prebuilt non-GKI: serve integrarlo nei sorgenti kernel.)

## TWRP / recovery
Recovery = partizione **FOTAKernel** (`/dev/block/bootdevice/by-name/FOTAKernel`). L'updater-script LineageOS lilac flasha SOLO system+vendor+boot (NON recovery). Per integrare TWRP: aggiungere `package_extract_file("twrp.img", ".../FOTAKernel")` dopo il flash boot ed ESCLUDERE il recovery.img stock. Verificare che non esista un reflash on-boot (`/system/bin/install-recovery.sh`, `recovery-from-boot.p`, `vendor` flash_recovery); se assenti → TWRP persiste.

## Layout OS / dimensioni
system = root: app in `/system/{app,priv-app}`, `/system/product/{app,priv-app}`, `/system/system_ext/{app,priv-app}`; overlay `/system/product/overlay`; font `/system/fonts`; audio `/system/product/media/audio/{ringtones,notifications,alarms,ui}`; bootanimation `/system/product/media/bootanimation.zip` **e** `bootanimation-dark.zip`; build.prop `/system/build.prop` (ctx system_file, mode 0600). `/product` e `/system_ext` sono symlink a `/system/product` e `/system/system_ext`. Contesto app di sistema di riferimento: dir 0755 / apk 0644, entrambi `u:object_r:system_file:s0`. system.img pristino puo' essere enorme (5,24 GB, molta area libera) → `resize2fs -M` lo porta a ~1,66 GB.

## Font sans-only mantenuti (10)
Roboto-Regular, RobotoFlex-Regular, RobotoStatic-Regular, DroidSans, DroidSans-Bold, DroidSansMono, AndroidClock, NotoColorEmoji, NotoSansSymbols-Regular-Subsetted(+2). Rimossi CJK/serif/script non-latini (tofu accettato, appliance EN-only).

## Non fattibili (device msm8998)
Undervolt (CPR HW, no sysfs voltaggio) e ripartizionamento system→userdata (GPT fuori dall'OTA) — vedi [[reference-rom-lilac-ksu]].
