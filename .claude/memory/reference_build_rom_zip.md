---
name: reference-build-rom-zip
description: Procedura per PRODURRE l'OTA .zip appliance lilac (entry point macOS/Windows, fasi, vincoli d'ordine, output attesi, errori tipici)
metadata:
  type: reference
---

Come si costruisce il pacchetto `.zip` appliance-hotspot lilac. Struttura degli script e quirk debugfs in [[reference-toolchain-debloat]]; per estrarre/ispezionare il sorgente vedi [[reference-extract-rom-zip]].

## Comando (un solo passo)
```bash
bash TOOLS/build-rom.sh <ota-sorgente.zip>          # macOS
TOOLS\build-rom.cmd     <ota-sorgente.zip>          # Windows
```
Flag: `-o <zip>` · `--twrp <img>` (aggiunge `twrp.img` + flash su FOTAKernel nell'updater-script; **default off**) · `--repack-only` (riparte dalle `EXTRACTED/*.img` esistenti, salta unzip/debloat) · `--parts system,vendor` · `--no-vendor-edit` (lascia la FBE attiva) · `--dry-run` (enumera le rimozioni) · `--work <dir>`.

## Prerequisiti
- OTA sorgente = **variante KSU** di justinlin099 (`lineage-22.2-...-lilac-KSU.zip`, 1.043.052.896 B). Non la variante liscia: il root sta nel kernel.
- `TOOLS/KernelSU_Next_v3.2.0_33129-release.apk` (versione **vincolata**, vedi [[project-root-ksu-lilac]]).
- `com.alphainventor.filemanager_3.8.2-2103082_minAPI21(nodpi)_apkmirror.com.apk` nella root del progetto (nome esatto, parentesi incluse).
- macOS `brew install e2fsprogs brotli`; Windows bundle `TOOLS/e2fsprogs/` + `brotli.exe` di Git for Windows. **Niente 7-Zip**: zip/unzip via `zipfile`.

## Fasi (`rom_build.py`; i comandi equivalenti a mano, per debug)
1. **unzip** del sorgente in `<work>/src` (solo `META-INF/`, `install/`, i 4 file dat/transfer, `boot.img`).
2. **`brotli -d -o <part>.new.dat <part>.new.dat.br`**
3. **`python3 TOOLS/sdat2img.py <part>.transfer.list <part>.new.dat EXTRACTED/<part>.img`** → raw ext4.
4. **edit** (`appliance_system.py`): debloat + APK manager in `/system/etc/ksu/` + AlphaInventor in `/system/app/AlphaFileManager` + `build.prop` (0600) + FBE off in `/vendor/etc/fstab.lilac`.
5. **`e2fsck -fyD`** (il `-D` e' OBBLIGATORIO dopo le rimozioni batch: purga i dirent con inode 0) → **`resize2fs -M`** → `e2fsck -fy`.
6. **`python3 TOOLS/img2simg.py <raw> <sparse>`** poi **`python3 TOOLS/img2sdat.py <sparse> -o <out> -v 4 -p <system|vendor>`** poi **`brotli -q 9`**.
7. **staging** in `EXTRACTED/stage` + zip **STORE**, non firmato.

## Vincoli d'ordine (violarli rompe il pacchetto)
- `img2sdat` accetta **solo immagini sparse** (magic 0xED26FF3A) ⇒ `img2simg` prima, sempre.
- `transfer.list` **versione 4** per lilac; `system.patch.dat`/`vendor.patch.dat` = **file vuoti** (devono esistere).
- Le rimozioni vanno **prima** delle scritture nello stesso batch: `system.img` post-`resize2fs -M` ha ~7 MB liberi, aggiungere i 10 MB dell'APK funziona solo perche' i 14 MB del vecchio system-app sono stati liberati prima.
- L'editing **non e' idempotente**: `assert_pristine()` blocca con "`/system/etc/ksu` esiste gia': immagine gia' processata". Se scatta, riparti dallo zip pristino (o usa `--repack-only` se volevi solo ripacchettizzare).

## Output attesi (riferimento v3, 26/07/26)
| Artefatto | Byte |
|---|--:|
| `system.img` dopo shrink | 1.686.315.008 |
| `system.new.dat.br` | 698.598.190 |
| `vendor.new.dat.br` | 159.637.002 (invariato) |
| `boot.img` | 18.550.784 (invariato) |
| zip finale | 879.175.225 |
Membri dello zip: 14 file (`META-INF/…` 5, `install/bin/…` 2, 4 dat/transfer, 2 patch.dat vuoti, `boot.img`). `zipfile` non scrive le voci di directory ⇒ ~750 B in meno di un `zip -0`, contenuto identico.

## Dopo il flash
TWRP → **Format Data** (obbligatorio: FBE disattivata) → `adb sideload <zip>` → primo boot: LineageSetupWizard imposta `device_provisioned` → **installare a mano l'APK del manager da `/system/etc/ksu/`** col file manager (deve risultare "In esecuzione — BUILT-IN (LEGACY)", hook Kprobes).

## Errori tipici
- `binari mancanti: brotli` → dipendenza non installata (il messaggio suggerisce il comando per l'OS corrente).
- Windows: build da un drive **`subst`** (es. `A:`) → i processi figli non lo vedono. Progetto su percorso reale; la dir di lavoro sta nel TEMP di sistema.
- `staging incompleto, mancano: …` → `EXTRACTED/stage` privo di `META-INF`/`install`/`boot.img`: serve un giro completo (non `--repack-only`) almeno una volta.
- `updater-script: anchor del flash boot non trovata` (solo con `--twrp`) → l'updater-script del sorgente e' cambiato.

## Modulo KSU (artefatto separato)
`python3 TOOLS/build_module.py [-o out.zip]` → `appliance_tweaks-ksu.zip` = `module.prop` + `service.sh` da `TOOLS/ksu_module/`, installabile dal Manager KSU (che legge `module.prop`). Niente `META-INF`/update-binary: quello vecchio dipendeva da un runtime esterno inesistente su un device KernelSU. Se il Manager non riconoscesse il formato, aggiungere `META-INF/com/google/android/updater-script` con la riga letterale `#MAGISK` (e' il marcatore di formato dei moduli, non una dipendenza). ⚠️ Richiede `ksud`, assente dal ramdisk: oggi il mount dei moduli non funziona.
