# TOOLS — build della ROM appliance lilac (debloat + repack OTA, root KernelSU)

Produce l'OTA appliance-hotspot da una ROM LineageOS 22.2 lilac **variante KSU**: il root e' gia' nel kernel della sorgente e il `boot.img` si flasha invariato (vedi *Perche' la ROM ha gia' il root*). La stessa pipeline gira su **macOS** e su **Windows**.

## Perché la ROM ha già il root

Il root **non viene aggiunto dalla build**: c'è già nella sorgente. La variante `-KSU` di justinlin099 è compilata con il driver **KernelSU-Next dentro l'albero del kernel** (`drivers/kernelsu/`), non caricato a runtime e non iniettato nel `boot.img`. Verificabile con `grep -a` sul kernel decompresso: si trovano i path dei sorgenti compilati (`drivers/kernelsu/{hook,infra,policy}/*.c`), la stringa `/data/adb/ksud` e il tag di versione `v3.2.0-legacy` (driver **33132**, hook via **Kprobes**).

Conseguenze pratiche:

- Il `boot.img` si flasha **invariato**. Non c'è nulla da patchare, e non sarebbe nemmeno possibile: su un kernel **non-GKI** come questo (4.4.302, msm8998) il driver non è aggiungibile a un boot prebuilt — va integrato nei sorgenti e il kernel ricompilato. Per lo stesso motivo il `.ko` caricabile delle release KernelSU non serve: è solo per i kernel GKI 5.10+.
- Quello che manca al primo avvio **non è il root** ma la sua interfaccia di gestione: il **Manager**, cioè l'app che dialoga col driver e amministra l'allowlist per-app. Va installata come normale app utente (vedi *Asset*), altrimenti il driver non la riconosce e l'app dichiara di non trovare il kernel.
- Nessun altro meccanismo di root va applicato: sarebbe alternativo, non complementare, a quello già presente nel kernel.

## Entry point

```bash
# macOS
bash TOOLS/build-rom.sh  <ota-sorgente.zip>
```
```bat
rem Windows
TOOLS\build-rom.cmd  <ota-sorgente.zip>
```

Opzioni utili (identiche sui due OS, le gestisce `rom_build.py`):

| Opzione | Effetto |
|---|---|
| `-o <zip>` | nome dello zip prodotto |
| `--twrp <img>` | include `twrp.img` e aggiunge all'updater-script il flash su **FOTAKernel** (di default la TWRP non viene toccata) |
| `--repack-only` | salta unzip/debloat: ripacchettizza le `EXTRACTED/*.img` esistenti (dopo una modifica chirurgica) |
| `--parts system,vendor` | limita le partizioni da ripacchettizzare |
| `--no-vendor-edit` | lascia attiva la File Based Encryption in `fstab.lilac` |
| `--dry-run` | enumera le rimozioni senza toccare nulla |
| `--work <dir>` | directory di lavoro (default: temp di sistema) |

Lo zip prodotto **non e' firmato** → si flasha da TWRP. Sequenza: TWRP → Format Data → sideload → al primo boot il SetupWizard completa il provisioning → si installa a mano l'APK del manager da `/system/etc/ksu/`.

## Struttura

Tre livelli, ognuno con una responsabilita' sola. Le differenze tra i due OS sono confinate nel primo.

| File | Ruolo |
|---|---|
| `build-rom.sh` / `build-rom.cmd` | entry point: verificano le dipendenze del rispettivo OS e delegano |
| `rom_toolchain.py` | **il COME**: risolve i binari per piattaforma e incapsula le primitive debugfs (batch, `write` con verifica, `mkdir` ricorsivo, label SELinux, walk/rm ricorsivi, fsck/shrink, brotli) |
| `appliance_system.py` | **il COSA**: unica fonte di verita' delle liste di debloat + le aggiunte (APK manager, file manager, `build.prop`, FBE off in `fstab.lilac`) |
| `rom_build.py` | **l'ORCHESTRAZIONE**: unzip → brotli -d → sdat2img → edit → e2fsck/resize2fs → img2simg/img2sdat/brotli → staging + zip |
| `build_module.py` | assembla `appliance_tweaks-ksu.zip` (artefatto indipendente dalla ROM) |
| helper OTA | `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py` |
| ispezione boot | `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py` |

Le tre differenze di piattaforma, tutte dentro `rom_toolchain.py`:

1. **Percorsi binari** — e2fsprogs Homebrew (`/opt/homebrew/opt/e2fsprogs/sbin`) su macOS, bundle Cygwin `TOOLS/e2fsprogs/` su Windows; `brotli` da Homebrew o da `Git\mingw64\bin`.
2. **Forma dei path** — la build Cygwin vuole `/cygdrive/c/...` per i file locali passati *dentro* i comandi debugfs (il path dell'immagine come argomento accetta `C:/...`). Nessuna conversione su macOS.
3. **Bug `write` di e2fsprogs 1.44.5** (bundle Cygwin): alloca l'inode ma non crea il dirent nelle dir con extent. Non si sniffa la versione: dopo ogni `write` si verifica il dirent e, se manca, si applica il workaround `link <inode> <dest>`. Funziona su entrambe.

Invocando i binari via `subprocess` non serve `MSYS_NO_PATHCONV` (nessuna shell MSYS di mezzo). Zip e unzip li fa `zipfile`: **nessuna dipendenza da 7-Zip o `zip`**.

## Dipendenze

- **macOS**: `brew install e2fsprogs brotli`, `python3`.
- **Windows**: Python 3, bundle e2fsprogs in `TOOLS/e2fsprogs/` (debugfs/e2fsck/resize2fs + DLL Cygwin, self-contained), `brotli.exe` da Git for Windows.
- ⚠️ **Windows**: non lanciare la build da un drive `subst` (es. `A:`) — i processi figli non lo vedono. Il progetto va su un percorso reale; la dir di lavoro sta comunque nel TEMP di sistema.

## Asset

- `KernelSU_Next_v3.2.0_33129-release.apk` — Manager root. Va SOLO depositato in `/system/etc/ksu/` e installato a mano al primo boot: il driver cerca il manager esclusivamente in `/data/app`, quindi un manager in `/system/app` non viene mai riconosciuto ("i kernel non-GKI non sono supportati") e al reboot fa rollback dell'installazione utente. La versione deve essere la **v3.2.0**: il driver integrato nel kernel lilac e' `v3.2.0-legacy` (33132) e il manager v3.3.0 richiede driver >= 33188.
- `e2fsprogs/` — bundle Cygwin per Windows (inutile su macOS).
- `ksu_module/` (`module.prop`, `service.sh`) — sorgenti del modulo, assemblati da `build_module.py`. ⚠️ Il modulo richiede `ksud`, assente dal ramdisk di questo boot.img: il mount dei moduli oggi non funziona.
