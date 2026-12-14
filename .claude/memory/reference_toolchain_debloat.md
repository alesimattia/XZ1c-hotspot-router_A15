---
name: reference-toolchain-debloat
description: Struttura della toolchain della ROM appliance lilac (moduli, responsabilità, dipendenze macOS e Windows) e quirk di debugfs, e2fsck, label SELinux e marcatori binari
metadata:
  type: reference
---

Debloat e repack dell'OTA block-based LineageOS 23.2 per `lilac`: brotli → sparse dat → ext4, modifiche in-place con debugfs. Sorgente in [[reference-rom-lilac-ksu]]; procedure in [[reference-build-rom-zip]] e [[reference-extract-rom-zip]].

## Moduli (`TOOLS/`)
- `build-rom.sh` / `build-rom.cmd`: entry point, controllano le dipendenze e delegano.
- `rom_toolchain.py`: il COME. Binari per piattaforma, primitive debugfs (batch, `write` con verifica, `mkdir_p`, walk, `context_of` per la label di una cartella, `mode_of`, `lf_copy` per gli script), fsck, shrink, brotli. Tutte le differenze di sistema operativo stanno qui.
- `rom_assets.py`: binari di terzi accettati solo con lo sha256 atteso; il manager KSU è committato in `TOOLS` (un file committato con hash diverso ferma la build, non si riscarica), gli altri si scaricano in `EXTRACTED/assets`; per gli archivi tar si verificano anche i singoli membri.
- `appliance_system.py`: il COSA di base. Liste di debloat di system e vendor, manager KSU, servizio `appliance`, `tetherctl.dex`, note di licenza, `build.prop` di system e di product, FBE.
- `tailscale_system.py`: Tailscale nativo ([[reference-tailscale-native-android]]).
- `imou_gateway.py`: gateway delle telecamere (subnet fissa, firewall, go2rtc, curl); `--no-imou-gw` lo esclude.
- `boot_patch.py`: parametri aggiunti alla cmdline dell'header v0 del boot.
- `tetherctl/`: sorgente `TetherCtl.java`, `build_tetherctl.py`, `tetherctl.dex` committato ([[reference-hotspot-tethering-a16]]).
- `appliance/`, `tailscale/`, `imou-gw/`: script e rc installati nella ROM. `appliance/common.sh` (log con rotazione, interfaccia dell'hotspot) è incluso da tutti i servizi.
- `licenses/`: testi di licenza composti nella ROM in `/system/etc/appliance/THIRD_PARTY_NOTICES.txt`.
- Helper OTA: `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`; ispezione boot: `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py`.

## Dipendenze
- macOS: `brew install e2fsprogs brotli` (e2fsprogs keg-only, 1.47.4), python3.
- Windows: python3, bundle Cygwin in `TOOLS/e2fsprogs/` (1.44.5), `brotli.exe` di Git for Windows in `mingw64\bin` o `ucrt64\bin` (dipende dalla versione di Git; dalla shell di Git Bash è nel PATH). Zip e unzip con `zipfile`, niente 7-Zip.
- Solo per ricompilare `tetherctl.dex`: JDK 11 o successivo (d8 non gira su Java 8) e `d8.jar` di un Android SDK; lo script lancia `d8.jar` direttamente perchè `d8.bat` usa `JAVA_HOME`.

## Differenze di piattaforma (in rom_toolchain.py)
1. Percorsi dei binari.
2. La build Cygwin di debugfs vuole `/cygdrive/c/...` per i file locali dentro i comandi (`Toolchain.local()`).
3. Bug di `write` in e2fsprogs 1.44.5: crea l'inode senza voce di cartella nelle cartelle con extent; dopo ogni `write` si verifica e si applica `link <N> <dest>` (parentesi angolari letterali, con il numero nudo debugfs cerca un file chiamato così).
- Windows: niente build da un drive `subst`; la cartella di lavoro (`--work`) deve stare su un disco con almeno 7 GB liberi.

## Quirk di debugfs ed e2fsck
- `ls -l -p` dà `/inode/mode/uid/gid/name/size/`; `mkdir` non crea i genitori; niente `rm -r`.
- Il `rm` batch può lasciare voci con inode 0: le toglie solo `e2fsck -fyD`, obbligatorio dopo le rimozioni.
- `cat` dei binari rompe la decodifica del subprocess: usare `dump` (o leggere `stdout` in bytes).
- Label con `ea_set -f` da file NUL-terminato; i file aggiunti prendono la label letta dalla cartella di destinazione, quelli riscritti la propria.
- Modifiche in-place: permessi, uid, gid, capability e label dei file rimasti non cambiano, quindi nessun relabel.

## Marcatori binari
Per i marcatori nel kernel o nei binari si usa `grep -a` (o la lettura in Python): `strings | grep` ha dato falsi negativi.

## Non fattibili
Undervolt e ripartizionamento: vedi [[reference-rom-lilac-ksu]].
