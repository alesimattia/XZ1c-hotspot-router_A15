---
name: reference-extract-rom-zip
description: Come ispezionare la sorgente lilac senza montarla: contenuto dell'OTA, dat.br in ext4, debugfs, boot.img con kernel, ramdisk e IKCONFIG, moduli capex, file da zip remoto con HTTP Range
metadata:
  type: reference
---

Ricostruzione del pacchetto in [[reference-build-rom-zip]]; quirk di debugfs in [[reference-toolchain-debloat]]. Tutto l'estratto va in `EXTRACTED/` (escluso da git).

## Contenuto dell'OTA block-based
`META-INF/com/google/android/{update-binary,updater-script}`, `META-INF/com/android/{metadata,metadata.pb,otacert}`, `install/bin/{backuptool.sh,backuptool.functions}`, `{system,vendor}.{new.dat.br,transfer.list,patch.dat}`, `boot.img`, `recovery.img` (l'updater-script non lo flasha). Zip estraibile con `zipfile`; 7-Zip legge le immagini ext4 ma perde le label SELinux.

## dat.br → ext4
`brotli -d` e poi `sdat2img.py <transfer.list> <dat> <img>`; `transfer.list` versione 4.

## Lettura senza montare
debugfs in sola lettura (`ls -l -p`, `stat`, `dump`, `ea_get <file> security.selinux`). Spazio reale da `tune2fs -l` (Free blocks): `df` in TWRP sovrastima. Per molti file conviene un solo processo Python che chiama debugfs con stdin chiuso e legge `stdout` in bytes: i cicli di Git Bash con un debugfs per file falliscono per errori di fork. Un elenco completo con modo e dimensione (`<img>.lst`) si ottiene camminando `ls -l -p` in ricorsione.

## boot.img
- `parse_bootimg.py` (header, offset, cmdline), `extract_ramdisk.py` (kernel e ramdisk), `cpio_extract.py`. Header v0, kernel gzip.
- Configurazione del kernel: blob gzip fra i marcatori `IKCFG_ST` e `IKCFG_ED` nel kernel decompresso.
- Marcatori del driver KernelSU e parametri dei moduli (`kernelsu.allow_shell`) con `grep -a` sul kernel decompresso.

## Moduli mainline (apex compressi)
`/system/apex/<modulo>.capex` è uno zip che contiene `original_apex`, a sua volta uno zip con `apex_payload.img` ext4 non compresso: le stringhe dei dex e dei binari si cercano in memoria sul payload senza estrarlo (usato per Tethering e adbd).

## Dex e manifest
I dex dentro gli APK e i jar si leggono in memoria con `zipfile`; i manifest binari hanno lo string pool all'inizio (chunk 0x0001), utile per pacchetti e librerie richieste.

## Un solo file da uno zip remoto
Con `Range`: EOCD negli ultimi 64 KB (offset e dimensione della central directory), voce della central directory (metodo, dimensione compressa, offset del local header), local header (`name_len`, `extra_len`), poi `zlib.decompress(data, -15)`.
