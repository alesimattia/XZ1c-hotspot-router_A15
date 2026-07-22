# TOOLS — build appliance lilac (debloat + repack OTA, root KernelSU)

Strumenti per produrre l'OTA appliance-hotspot da una ROM LineageOS 22.2 lilac con **KernelSU-Next gia' nel kernel** (boot non patchato, niente Magisk). Riferimenti: memorie in `A:\xz\.claude\memory\`.

## Processo UNICO
```
bash A:\xz\TOOLS\BUILD_ROM.sh  [ZIP_SORGENTE]
```
`BUILD_ROM.sh` esegue tutto in una sola volta: stage tool su `C:\xz` → estrazione OTA → `brotli -d`+`sdat2img` → **debloat completo** (`debloat.py`) → `e2fsck -fyD` → `apply_buildprop.py` → pre-install Manager KSU (`install_sysapp.py`) → `resize2fs -M` → `img2simg`/`img2sdat`/`brotli` → `assemble_zip.sh`. Output: `C:\xz\lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip`. Boot (KernelSU) e vendor restano invariati; TWRP viene scritta su FOTAKernel.

## ⚠️ Drive A: (subst)
`A:` non e' visibile ai processi figli Windows (python/7z con `A:\...` falliscono). Per questo `BUILD_ROM.sh` stagia tool e dati su `C:\xz` e lavora li'; la copia in `A:\xz\TOOLS` conserva gli strumenti.

## Script
- `BUILD_ROM.sh` — orchestratore del processo unico (sopra).
- `debloat.py` — rimozione in-place via debugfs dell'intero set non necessario (app/overlay/font/audio/bootanimation/orfani). Modi `--dry-run`/`--apply`.
- `apply_buildprop.py` — riscrive `/system/build.prop` (workaround write+link+ea_set, preserva SELinux).
- `install_sysapp.py` — pre-installa un APK come app di sistema (Manager KernelSU-Next).
- `img2simg.py` — raw ext4 → sparse. `assemble_zip.sh` — staging + updater-script (TWRP→FOTAKernel) + zip.
- Helper OTA: `sdat2img.py`, `img2sdat.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`.

## Asset
- `e2fsprogs/` — debugfs/resize2fs/e2fsck/dumpe2fs/mke2fs/tune2fs + DLL Cygwin (self-contained).
- `KernelSU-Next-v3.3.0.apk` — Manager root (pre-installato + nello zip).
- `magisk_module/` (module.prop, service.sh) + `module_installer.sh` → sorgenti del modulo `appliance_tweaks-ksu.zip` (animazioni off + provisioning).
- `MAGISK/` — root **alternativo** a KernelSU (Magisk-v30.7.apk, magiskboot.exe, magisk_apk/, patch_boot.sh). ⚠️ Magisk e KSU sono mutuamente esclusivi: qui non si usa (serve solo per un boot senza KSU).

## Dipendenze esterne (installate nel sistema)
`python` (`C:\Python314`, con `compression.zstd`), `brotli` (`Git\mingw64\bin`), `7z` (7-Zip).
