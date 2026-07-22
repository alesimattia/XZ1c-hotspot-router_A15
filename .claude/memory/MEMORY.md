# Memory index — progetto A:\xz (debloat OTA lilac)

- [reference-rom-lilac-ksu](reference_rom_lilac_ksu.md) — caratteristiche ROM sorgente (LineageOS 22.2 lilac, build justinlin099 variante KSU): kernel 4.4.302 con KernelSU-Next integrato, 2 varianti, recovery FOTAKernel non reflashata, app set pristino, build.prop, limiti undervolt/GPT
- [reference-toolchain-debloat](reference_toolchain_debloat.md) — toolchain Windows-native (brotli/7z/e2fsprogs-bundle/magiskboot) + tecniche: debugfs delete-in-place e workaround write+link, e2fsck -fyD (dirent fantasma), MSYS_NO_PATHCONV, grep -a vs strings, root KSU-in-kernel vs Magisk-offline, TWRP, non-fattibili
