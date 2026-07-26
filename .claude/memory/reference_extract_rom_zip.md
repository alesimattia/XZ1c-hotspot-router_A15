---
name: reference-extract-rom-zip
description: Procedura per ESTRARRE e ispezionare l'OTA .zip originale lilac (dat.br -> raw ext4, lettura senza mount via debugfs, boot.img/kernel/ramdisk, download di un singolo file da zip remoto via HTTP Range)
metadata:
  type: reference
---

Come si apre e si ispeziona l'OTA sorgente. Per ricostruire il pacchetto vedi [[reference-build-rom-zip]]; quirk debugfs e contesti SELinux in [[reference-toolchain-debloat]]; dimensioni pristine in [[reference-rom-lilac-ksu]].

**Regola di progetto: tutto l'estratto va in `EXTRACTED/`** (gitignored).

## Contenuto dell'OTA block-based
```
META-INF/com/google/android/{update-binary (2.357.944 B), updater-script}
META-INF/com/android/{metadata, metadata.pb, otacert}
install/bin/{backuptool.sh, backuptool.functions}
system.new.dat.br   system.transfer.list   system.patch.dat   (patch.dat = vuoto)
vendor.new.dat.br   vendor.transfer.list   vendor.patch.dat
boot.img            recovery.img
```
`recovery.img` c'e' ma **l'updater-script non lo flasha** (solo system+vendor+boot) ⇒ si puo' ignorare.

## 1) Estrarre lo zip
`unzip`/`zipfile` in `EXTRACTED/`. Su Windows **non** serve 7-Zip. ⚠️ 7z su `system.img` legge i nomi ma **PERDE xattr/label SELinux**: usarlo solo in lettura, mai per ricostruire.

## 2) .dat.br → immagine raw ext4
```bash
brotli -d -o system.new.dat system.new.dat.br
python3 TOOLS/sdat2img.py system.transfer.list system.new.dat EXTRACTED/system.img
```
Idem per `vendor`. `transfer.list` v4. Attese: `system.img` raw ~4,9-5,2 GB (molta area libera), `vendor.img` ~1,5-1,6 GB.

## 3) Leggere l'immagine SENZA montarla
macOS non monta ext4 (e su Windows nemmeno): si usa **debugfs** in sola lettura.
```bash
D=/opt/homebrew/opt/e2fsprogs/sbin/debugfs        # Windows: TOOLS/e2fsprogs/debugfs.exe
$D -R "ls -l -p /system/app"      EXTRACTED/system.img
$D -R "stat /system/build.prop"   EXTRACTED/system.img
$D -R "dump /system/build.prop /tmp/build.prop" EXTRACTED/system.img   # dump, NON cat, sui binari
$D -R "ea_get /system/build.prop security.selinux" EXTRACTED/system.img
```
- `ls -l -p` → `/inode/mode/uid/gid/name/size/`; nome = 6° campo; mode `04*`=dir, `10*`=file, `12*`=symlink.
- Spazio reale: **`dumpe2fs -h` / `tune2fs -l` → "Free blocks"** (× 4096). `df` in TWRP **mente** (mostrava 21 MB con soli 1730 blocchi = ~7 MB liberi).
- In alternativa `TOOLS/rom_toolchain.py` espone le stesse primitive da python (`exists`, `ls_entries`, `walk`, `read_file`), gia' cross-platform.

## 4) boot.img → kernel e ramdisk
```bash
python3 TOOLS/parse_bootimg.py EXTRACTED/stage/boot.img          # header, offset, sha1, cmdline
python3 TOOLS/extract_ramdisk.py boot.img /tmp/b                 # -> /tmp/b.kernel  /tmp/b.ramdisk.gz
gunzip -c /tmp/b.ramdisk.gz > /tmp/rd.cpio
python3 TOOLS/cpio_extract.py /tmp/rd.cpio /tmp/rd               # cpio newc (magic 070701)
```
- Layout header v0: kernel a offset `page_size` (4096), ramdisk a `4096 + align(kernel_size, 4096)`.
- Il kernel lilac e' **gzip**: `gunzip -c` lo apre (44,7 MB decompressi). Non serve nessun tool esterno di unpack del boot.
- Ramdisk lilac (2SI): solo `init` (4 MB = init second stage), `second_stage_resources`, e dir vuote. **Nessun `ksud`**.

## 5) Cercare marker nel kernel: `grep -a`, MAI `strings`
`grep -aoiE "kernelsu|ksu"` sul kernel decompresso. `strings|grep` ha dato **falso negativo** (0 match) dove `grep -a` trovava 294 occorrenze. Utile anche per i path dei sorgenti compilati (`drivers/kernelsu/hook/setuid_hook.c` ecc.) e per il tag di versione (`v3.2.0-legacy`).

## 6) Prendere UN solo file da uno zip remoto (senza scaricare 1 GB)
Le release GitHub supportano `Range`. Usato per confrontare il `boot.img` della build 20260510 scaricando 16 MB invece di 1 GB:
1. `HEAD` → `Content-Length`.
2. Range sugli ultimi ~64 KB → cerca `PK\x05\x06` (EOCD); offset della central directory a `+16`, dimensione a `+12`.
3. Range sulla central directory → per ogni voce (`PK\x01\x02`): metodo a `+10`, compressed size `+20`, nome a `+46`, **offset del local header a `+42`**.
4. Range sul local header → `name_len` a `+26`, `extra_len` a `+28`; i dati iniziano a `lho + 30 + name_len + extra_len`.
5. `zlib.decompress(data, -15)` per il deflate raw.

## 7) Rebuild
Le modifiche si fanno **in-place con debugfs** sull'immagine raw (preserva perms/uid/gid/caps/label ⇒ nessun rebuild dell'ext4, nessun bootloop da relabel), poi si ripacchettizza: vedi [[reference-build-rom-zip]].
