---
name: reference-toolchain-debloat
description: Toolchain e tecniche per debloat/repack OTA lilac — pipeline UNIFICATA macOS+Windows (rom_build.py), quirk debugfs, e2fsck -fyD, contesti SELinux, grep -a, non-fattibili
metadata:
  type: reference
---

Debloat + repack dell'OTA block-based LineageOS 22.2 (Android 15) per Sony XZ1 Compact `lilac`. OTA = brotli(.br) → sparse dat → ext4. Caratteristiche della ROM sorgente in [[reference-rom-lilac-ksu]]; root e manager KSU in [[project-root-ksu-lilac]].

## Struttura (unificata il 26/07/26: prima c'erano due pipeline separate per OS)
Entry point: `bash TOOLS/build-rom.sh <ota.zip>` (macOS) · `TOOLS\build-rom.cmd <ota.zip>` (Windows). Verificano solo le dipendenze e delegano.
- `TOOLS/rom_toolchain.py` — **il COME**: risolve i binari per OS e incapsula debugfs (batch, `write` con verifica+workaround, `mkdir` ricorsivo, label SELinux, walk/rm ricorsivi, fsck/shrink, brotli). **Tutte** le differenze di piattaforma stanno qui.
- `TOOLS/appliance_system.py` — **il COSA**: unica fonte di verita' delle liste di rimozione + aggiunte (APK manager in `/system/etc/ksu/`, AlphaInventor in `/system/app/AlphaFileManager`, `build.prop`, FBE off in `fstab.lilac`). Include `assert_pristine()`: l'editing NON e' idempotente (mkdir/write incondizionati, build.prop appesa) → rifiuta un'immagine gia' processata.
- `TOOLS/rom_build.py` — **l'ORCHESTRAZIONE**: unzip → `brotli -d` → sdat2img → edit → `e2fsck -fyD` → `resize2fs -M` → img2simg → img2sdat v4 → brotli → staging in `EXTRACTED/stage` → zip. Flag: `--repack-only` (riparte dalle `EXTRACTED/*.img`), `--twrp <img>` (aggiunge il flash su FOTAKernel), `--parts`, `--no-vendor-edit`, `--dry-run`, `--work`.
- `TOOLS/build_module.py` — assembla `appliance_tweaks-ksu.zip` (indipendente dalla ROM).
- Helper OTA: `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`. Ispezione boot: `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py`.
- **zip/unzip via `zipfile`** ⇒ nessuna dipendenza da 7-Zip o `zip`. brotli resta l'unico CLI esterno oltre a e2fsprogs.

## Dipendenze
- macOS: `brew install e2fsprogs brotli` (e2fsprogs e' keg-only: `/opt/homebrew/opt/e2fsprogs/sbin`, **1.47.4**), python3.
- Windows: python3, bundle Cygwin self-contained in `TOOLS/e2fsprogs/` (**1.44.5**, exe + DLL), `brotli.exe` da `C:\Program Files\Git\mingw64\bin`.

## Differenze di piattaforma (le sole tre, tutte in rom_toolchain.py)
1. **Percorsi binari** (sopra).
2. **Forma dei path**: la build Cygwin vuole `/cygdrive/c/...` per i file LOCALI passati *dentro* i comandi debugfs (il path dell'immagine come argomento accetta `C:/...`). Nessuna conversione su macOS. → `Toolchain.local()`.
3. **BUG `write` in 1.44.5**: alloca l'inode ma NON crea il dirent nelle dir con extent (flag 0x80000 = tutte /system/*); `mkdir`/`ln`/`rm`/`rmdir` funzionano. 1.47.4 non ha il bug. → NON si sniffa la versione: dopo ogni `write` si verifica il dirent e se manca si applica `link <inode> <dest>` (inode da `Allocated inode: N`).
- **`MSYS_NO_PATHCONV` non serve piu'**: i binari sono invocati via `subprocess`, non da git-bash ⇒ nessuna conversione automatica degli argomenti.
- ⚠️ **Windows: mai buildare da un drive `subst`** (es. `A:`): invisibile ai processi figli (python/7z falliscono con path `A:\...` anche se la cwd li mostra). Il progetto va su un percorso reale; la dir di lavoro sta nel TEMP di sistema.

## debugfs: quirk che restano validi
- Formato `ls -l -p`: `/inode/mode/uid/gid/name/size/` (mode `04*`=dir, `10*`=file, `12*`=symlink); nome = 6° campo.
- `mkdir` **NON crea i genitori**: creare ogni dir intermedia (→ `Toolchain.mkdir_p`).
- Niente `rm -r`: ricorsione manuale (walk, rm dei file, rmdir bottom-up) → `Toolchain.rm_tree_cmds`.
- **Dirent fantasma**: il `rm` batch puo' lasciare una voce con **inode 0** (`ls` la mostra, `stat`/`rm` dicono "File not found"). `e2fsck -fy` NON la rimuove; **`e2fsck -fyD`** (rebuild dir) si'. Su FS pieno il `-D` stampa "Failed to optimize / Could not allocate block": innocuo.
- `cat` di binari via debugfs rompe la decodifica del subprocess python: usare `dump`.
- `ea_set -f <file>` con stringa **NUL-terminata**: `u:object_r:system_file:s0\0` = 26 B (senza `-f` perde il NUL = 25 B). `/vendor/etc/fstab.lilac` = `u:object_r:vendor_configs_file:s0\0` = 34 B.
- Cancellazioni/scritture **in-place**: preservano perms/uid/gid/caps/label dei file rimanenti ⇒ nessun rebuild dell'ext4, nessun bootloop da relabel.

## Procedure operative (non duplicate qui)
Estrazione/ispezione del sorgente → [[reference-extract-rom-zip]]. Produzione del pacchetto (comandi, fasi, vincoli d'ordine, output attesi, errori tipici) → [[reference-build-rom-zip]].

## Marker binari nel kernel — usare grep -a, NON strings
Per cercare i marker del driver KernelSU nel kernel decompresso: **`grep -aoiE`**. `strings|grep` ha dato FALSO NEGATIVO (0 match) dove `grep -a` ne trovava 294.

## Layout OS / dimensioni
system = root: app in `/system/{app,priv-app}`, `/system/product/{app,priv-app}`, `/system/system_ext/{app,priv-app}`; overlay `/system/product/overlay`; font `/system/fonts`; audio `/system/product/media/audio/{ringtones,notifications,alarms,ui}`; bootanimation `/system/product/media/bootanimation.zip` **e** `bootanimation-dark.zip`; build.prop `/system/build.prop` (ctx system_file, mode **0600**). `/product` e `/system_ext` sono symlink a `/system/product` e `/system/system_ext`. App di sistema: dir 0755 / apk 0644, entrambi `u:object_r:system_file:s0`. `system.img` pristino e' enorme (~4,9-5,2 GB, molta area libera) → `resize2fs -M` lo porta a ~1,6 GB. Liste esatte di rimozione (app/overlay/font/audio/orfani) in `appliance_system.py`, non duplicate qui.

## Root: gia' nel kernel, il boot NON si tocca
La sorgente e' la variante `-KSU`: il driver KernelSU-Next e' **compilato dentro il kernel** (`drivers/kernelsu/`), non caricato a runtime. Il `boot.img` si flasha **invariato**, non c'e' nulla da patchare — e su un kernel **non-GKI** il driver non sarebbe comunque aggiungibile a un boot prebuilt: va integrato nei sorgenti e ricompilato. Manca solo il **Manager** (app), che e' la UI dell'allowlist e **non** va in `/system/app` → [[project-root-ksu-lilac]].

## TWRP / recovery
Recovery = partizione **FOTAKernel** (`/dev/block/bootdevice/by-name/FOTAKernel`). L'updater-script lilac flasha SOLO system+vendor+boot. `rom_build.py --twrp <img>` inietta `package_extract_file("twrp.img", ".../FOTAKernel")` dopo il flash del boot. In `/system` non esistono `install-recovery.sh` ne' `recovery-from-boot.p`, in `/vendor` nessun `flash_recovery` ⇒ **la TWRP persiste**. Da TWRP: adb shell root, `/system_root` = `/dev/block/sda65`, `/vendor` = sda64.

## Non fattibili (device msm8998)
Undervolt (CPR hardware, nessun sysfs di voltaggio) e ripartizionamento system→userdata (GPT fuori dall'OTA) — vedi [[reference-rom-lilac-ksu]].
