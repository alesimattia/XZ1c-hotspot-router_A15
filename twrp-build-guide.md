# Guida build TWRP per lilac + stato device tree (verificato 2026-07-22)

Device: Sony Xperia XZ1 Compact - lilac - G8441 - msm8998 (yoshino) - A-only, recovery su FOTAKernel.

## Stato reale dei device tree TWRP per lilac (ricerca web)
- TeamWin/android_device_sony_lilac (UFFICIALE): branch max = android-9.0 / lineage-15.1 (TWRP ~3.3-3.5, molto vecchio).
- m1zole/twrp_device_sony_lilac_dcm: branch android-9.0 (TWRP 3.7.x su Android 9), aggiornato 2023-07.
  -> E' in pratica l'albero da cui nasce la tua immagine twrp-3.7.0_9 (TWRP su base A9).
- Myself5/device-sony-lilac-twrp: 2017, obsoleto.
- Il tuo twrp-3.6.2_12 (TWRP 3.6.2 su Android 12) proviene da un fork PRIVATO/non pubblicato (build "derfelot"):
  NON reperibile su GitHub (ricerche derfel/twrp_device_sony_lilac negative).
- justinlin099 (maintainer ROM A15): pubblica solo device tree LineageOS (lineage-21/22.2/23.2), NON TWRP.

## Conseguenza (onesta)
Dal sorgente, per lilac, l'unica base full-TWRP pubblicamente compilabile e' Android 9 (m1zole, TWRP 3.7.x).
Compilarla produce un TWRP 3.7.1 su A9 = equivalente/marginale rispetto alla twrp-3.7.0_9 che gia' hai.
Ottenere TWRP 3.7.1 su Android 12 richiede PORTING (il tree A12 non e' pubblico).
Entrambe le tue immagini (3.7.0_9 e 3.6.2_12) sono gia' TWRP COMPLETI con file manager + format avanzato.

---

## TARGET A - TWRP 3.7.1 su Android 9 (riproducibile, basso rischio)
Base m1zole android-9.0. Full TWRP (file manager, format, backup). Flasha la ROM A15 in sideload con WIPE.
Su Linux (Ubuntu 22.04, ~200 GB, repo + toolchain AOSP):
    mkdir twrp9 && cd twrp9
    repo init -u https://github.com/minimal-manifest-twrp -b twrp-9.0
    repo sync -c -j$(nproc)
    mkdir -p device/sony/lilac
    git clone https://github.com/m1zole/twrp_device_sony_lilac_dcm -b android-9.0 device/sony/lilac
    # verificare device/sony/lilac/*.dependencies o local_manifest per kernel/vendor
    source build/envsetup.sh
    lunch omni_lilac-eng        # o twrp_lilac-eng secondo AndroidProducts.mk del tree
    mka recoveryimage           # o bootimage secondo BOARD_USES_RECOVERY_AS_BOOT
    # output: out/target/product/lilac/recovery.img
Per 3.7.1: in bootable/recovery fare checkout del tag 3.7.1 prima di mka.

## TARGET B - TWRP 3.7.1 su Android 12 (migliore, ma richiede porting)
Nessun tree A12 pubblico. Due strade:
1) Recuperare il tree A12 dal maintainer del twrp-3.6.2_12 (autore "derfelot").
2) Auto-generare con twrpdtgen dall'immagine A12 che gia' possiedi, poi correggere a mano:
    pip install twrpdtgen
    python -m twrpdtgen a:/xz/twrp-3.6.2_12-0-20221002-lilac.img -o device_out
    repo init -u https://github.com/minimal-manifest-twrp -b twrp-12.1
    # sync; usare device_out come device/sony/lilac; correggere BoardConfig/recovery.fstab/twrp.flags
    # lunch twrp_lilac-eng; mka recoveryimage
Rischio: il tree auto-generato richiede quasi sempre fix manuali (kernel, decrypt, touch). Nessuna garanzia.

---

## Flash su lilac (comune a tutti i target)
lilac e' A-only, recovery su partizione FOTAKernel. Da bootloader sbloccato:
    fastboot flash recovery recovery.img     # su Sony lilac 'recovery' mappa su FOTAKernel
    fastboot reboot
    # tenere Volume-giu' per entrare in recovery
Verificare i comandi esatti nel README del device tree scelto (alcune build usano boot.img).

## Verifica post-build
    python A:/xz/scripts/parse_bootimg.py out/target/product/lilac/recovery.img
    # controllare os_version, cmdline androidboot.hardware=lilac, versione TWRP in prop.default

---

## Raccomandazione finale
- Solo file manager + format per flashare la ROM A15 con wipe: usa la twrp-3.6.2_12 che GIA' hai (A12, full TWRP). Zero lavoro.
- Build fresca riproducibile: TARGET A (TWRP 3.7.1 su A9). Marginale sopra la 3.7.0_9.
- TWRP 3.7.1 su base A12: TARGET B con porting (tree dal maintainer o twrpdtgen + fix).
- Recovery A15 nativa (GUI minima) gia' scaricata: A:/xz/recovery-lineage-22.2-20260427-lilac-KSU.img
