---
name: reference-toolchain-debloat
description: Struttura della toolchain della ROM appliance lilac (moduli, responsabilità, dipendenze macOS e Windows) e quirk di debugfs, e2fsck, label SELinux e marcatori binari
metadata:
  type: reference
---

Debloat e repack dell'OTA block-based LineageOS 24.0 per `lilac`: brotli → sparse dat → ext4, modifiche in-place con debugfs. Sorgente in [[reference-rom-lilac-ksu]]; procedure in [[reference-build-rom-zip]] e [[reference-extract-rom-zip]].

## Moduli (`TOOLS/`)
- `build-rom.sh` / `build-rom.cmd`: entry point, controllano le dipendenze e delegano a `rom_build.py`.
- `rom_toolchain.py`: il COME. Primitive debugfs (`write_file`, `replace_file`/`replace_bytes` che conservano modo, proprietario e label, `read_bytes`, walk), fsck, shrink, brotli.
- `rom_assets.py`: binari di terzi solo con lo sha256 atteso; KernelSU committato in `TOOLS`, gli altri in `EXTRACTED/assets`.
- `appliance_system.py`: liste di debloat di system e vendor, KernelSU, servizio `appliance`, `build.prop`, voci VINTF, servizi negli rc, Widevine a richiesta, solo 64 bit (`apply_64bit_only`), FBE.
- `image_patches.py`: contenuto di binari e APK (limite di carica da 40%, WebView a 64 bit, dizionari, sfondo, torcia di SystemUI senza fotocamera, solo italiano e inglese, HAL di carica, torcia 200 mA, limite termico dell'hotspot). Un APK con dex modificato perde il codice precompilato: la sua cartella `oat` va in `EXTRA_DIRS`. `rebuild_apk` conserva il blocco firma: gli APK di sistema si caricano senza riverifica del contenuto.
- `resource_table.py`: `resources.arsc` ridotta ad alcune lingue: toglie i blocchi `ResTable_type`, aggiorna `typesCount`, i testi inutilizzati puntano a una stringa vuota; indici e ID invariati. Non applicabile agli APK dentro gli APEX (contenuto firmato).
- `openssh_system.py`, `openssh/`: `libssh.so` e `sshd` ricompilati (SHA-384/512 assenti da `config.h`; sandbox con `RLIMIT_NOFILE` 0 che rompe `poll`); `build_openssh.py` li rifà con un NDK.
- `tailscale_system.py` ([[reference-tailscale-native-android]]), `imou_gateway.py` (`--no-imou-gw` lo esclude), `boot_patch.py` (cmdline e versione del kernel), `tetherctl/` ([[reference-hotspot-tethering-a16]]).
- `appliance/`: `appliance.sh` (ciclo), `torch.sh` e `torch-command.sh` (torcia), `common.sh` (incluso da tutti i servizi; `read_file` e `update_tethered_interface` evitano di lanciare programmi a ogni giro), `network.sh` (recupero della rete mobile), `diagnostics.sh` (log su file). `licenses/`: testi composti in `THIRD_PARTY_NOTICES.txt`.
- Helper OTA: `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`; ispezione boot: `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py`.
- La shell di Android (mksh) calcola a 32 bit: byte e contatori si confrontano come testo o con `awk`. `$(<file)` e `read` non lanciano programmi; `printf` non è interno.
- Prova senza telefono: contenitore arm64 privilegiato con `system.img` montata in loop (overlay per scrivere) e i 38 `apex_payload.img` montati in `/apex` (creare i nodi `/dev/loop*`). Con `LD_LIBRARY_PATH` sulle `lib64` di art, i18n, conscrypt, os.statsd e tethering girano `dexdump`, `idmap2` e `dex2oat64 --compiler-filter=verify --abort-on-hard-verifier-error` (`-Xbootclasspath` dalle voci di tipo 3 dei `bootclasspath.pb`), che respinge un dex non valido. Script con comandi Android finti in PATH e `strace -e execve` per contare i programmi lanciati.

## Dipendenze
- macOS: `brew install e2fsprogs brotli` (e2fsprogs keg-only, 1.47.4), python3.
- Windows: python3, bundle Cygwin in `TOOLS/e2fsprogs/` (1.44.5), `brotli.exe` di Git for Windows in `mingw64\bin` o `ucrt64\bin` (dipende dalla versione di Git; dalla shell di Git Bash è nel PATH). Zip e unzip con `zipfile`, niente 7-Zip.
- Solo per ricompilare `tetherctl.dex`: JDK 11 o successivo (d8 non gira su Java 8) e `d8.jar` di un Android SDK; lo script lancia `d8.jar` direttamente perchè `d8.bat` usa `JAVA_HOME`.

## Differenze di piattaforma (in rom_toolchain.py)
1. Percorsi dei binari.
2. La build Cygwin di debugfs vuole `/cygdrive/c/...` per i file locali dentro i comandi (`Toolchain.local()`).
3. `write` di debugfs vuole un nome senza percorso: si entra nella cartella con `cd` (con il percorso intero la 1.44.5 crea nella radice voci che e2fsck rinomina `/.system.etc…`).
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
