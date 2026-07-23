---
name: reference-toolchain-macos
description: Pipeline di rebuild della ROM appliance lilac su macOS (debugfs Homebrew, no workaround write+link)
metadata:
  type: reference
---

Rebuild OTA lilac su **macOS** (alternativa alla toolchain Windows in [[reference-toolchain-debloat]]). Usata per v2 (vedi [[project-appliance-v2-findings]]).

## Strumenti
- `brotli`, `python3`: Homebrew (`/opt/homebrew/bin`).
- e2fsprogs Homebrew `/opt/homebrew/opt/e2fsprogs/sbin/{debugfs,e2fsck,resize2fs}` (**1.47.4**). NB: il bundle `TOOLS/e2fsprogs/` e' Cygwin/Windows, inutile su mac.
- platform-tools utente: `/Users/alesimattia/Downloads/platform-tools/adb`.
- Script: `TOOLS/appliance_system_macos.py` (debloat prudente + install KSU con lib + AlphaInventor + build.prop, tutto via debugfs). `TOOLS/{sdat2img,img2simg,img2sdat}.py` (CLI-compatibili py3).

## Punti chiave
- **debugfs 1.47.4 NON ha il bug extent-dir di 1.44.5**: `write <src> <dest>` crea correttamente il dirent. **Niente workaround write+link**. Basta: `write`, poi `sif <p> mode 0100644|040755`, `sif uid 0`, `sif gid 0`, `ea_set -f <ctxfile> <p> security.selinux` (ctxfile = stringa NUL-terminated, es. `u:object_r:system_file:s0\0`).
- `debugfs mkdir` **NON crea i genitori**: creare ogni dir intermedia esplicitamente (bug corretto in appliance_system_macos.py: costruire tutti gli antenati del path).
- `img2sdat.py` accetta SOLO immagini **sparse** (magic 0xED26FF3A) → serve `img2simg.py` (raw→sparse) PRIMA. Ordine: debugfs edit su raw → `e2fsck -fyD` → `resize2fs -M` → `img2simg` → `img2sdat -v 4 -p <system|vendor>` → `brotli` → zip.
- transfer.list **versione 4** per lilac (system e vendor). `system.patch.dat`/`vendor.patch.dat` = file vuoti.
- Contesti SELinux: `/system/*` = `u:object_r:system_file:s0` (26 byte con NUL); `/vendor/etc/fstab.lilac` = `u:object_r:vendor_configs_file:s0` (34 byte).

## Sorgente e dimensioni v2
- Sorgente pristina estratta: `~/Downloads/lineage-22/` (system.new.dat.br, vendor.new.dat.br, boot.img, recovery.img, META-INF, install). transfer.list v4.
- system.img raw 4,9 GB → post-debloat+resize 1,6 GB → `.br` 672 MB. vendor.img 1,5 GB → resize 427 MB → `.br` 152 MB.
- Zip: copiare `META-INF` (contiene update-binary 2,3 MB + updater-script standard che flasha system+vendor+boot) + `install/` + le 4 dat/transfer + patch.dat vuoti + `boot.img`. NON serve recovery.img (updater-script non lo flasha). Zip `store (-0)`, non firmato → flash TWRP.
