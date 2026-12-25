---
name: reference-rom-lilac-ksu
description: Sorgente della ROM appliance: LineageOS 24.0 (Android 17, build user, senza GApps) lilac di mirvora; kernel 4.4.302 con KernelSU, boot vanilla, TWRP, proprietà, layout, carica, torcia, fotocamera, limiti hardware
metadata:
  type: reference
---

LineageOS 24.0 UNOFFICIAL per Sony XZ1 Compact `lilac`, `lineage-24.0-20261223-r2-UNOFFICIAL-lilac-mirvora.zip`: Android 17, SDK 37, `ro.build.type=user`. La base è questa, senza GApps: la variante `-gapps-` differisce solo per i file di Google, il suo indirizzo di aggiornamento e le regole SELinux di `gmscore_app`. Toolchain in [[reference-toolchain-debloat]], root in [[project-root-ksu-lilac]].

## Kernel e boot
- `4.4.302-mirvora`, gzip, header boot v0, 2SI, KernelSU compilato nel kernel, kallsyms presente (disassemblabile per simbolo). DM, loop, GPT, pstore ramoops sì; `DEVTMPFS`, f2fs, KPROBES no.
- `lineage-24.0-20261223-r2-boot-vanilla-lilac.img`: stesso kernel (byte per byte), device tree, cmdline e `init` del boot dello zip; nel ramdisk ha in più `/dev/{console,kmsg,null,urandom}`.
- Cmdline della sorgente: `init_fatal_reboot_target=recovery`, `panic_on_oops=1 panic=5`; default del kernel `msm_poweroff.download_mode=1`, `panic_to_recovery=0`.

## Recovery
- TWRP non ufficiale `twrp-3.7.1_12-0-20250728-lilac.img` (base Android 12): la più completa, ha `sgdisk`. Non decifra la FBE, quindi la ROM la spegne. Il vendor della sorgente contiene `recovery.img` e `install-recovery.sh`, avviabili da `persist.vendor.recovery_update`: la ROM li toglie.
- `update-binary` delle versioni con Android 16 o successivo va in abort sotto TWRP (`arc4random data MADV_WIPEONFORK failed`, kernel senza `MADV_WIPEONFORK`): lo zip usa quello della 22.2 (`TOOLS/updater/`).

## Layout e proprietà
- system come root; app in `/system/{app,priv-app}`, `/system/product/…`, `/system/system_ext/…`; vendor.img ha la radice della partizione come `/`. Partizioni: system 5000 MiB, vendor 1536 MiB, TA su `sda1` (stesso disco).
- fstab `/data`: `fileencryption=aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized`.
- ABI in `ro.{system,vendor,odm}.product.cpu.abilist*`, zygote in `ro.zygote` di `/vendor/build.prop`. A 32 bit restano solo servizi nativi (fotocamera, audio, OMX, Widevine).
- `ro.system_settings.service.{adservices,odp}_enabled=false` spengono AdServices e personalizzazione.
- NFC: rilevamento fra NXP (G8441) e CXD224x (SO-02K) con ripiego su NXP.
- Fotocamera Sony: `SemcCameraUI`, `CameraCommon`, add-on a 64 bit `CameraPanorama` e `TimeShiftCamera`.
- Torcia: driver `leds-qpnp-flash-v2` del chip PMI8998, indipendente dalla fotocamera. Comando LED nella sezione sotto. `libcameralight.so` scrive gli stessi nodi; limiti della libreria 25-400, massimo del device tree 200 per LED.
- Termica: `/vendor/etc/thermal-engine.conf`, sezione `[msm_therm]`: terza soglia = `s_tether` (spegne l'hotspot; 57000 nella sorgente, 65000 nella ROM), seconda = riduzione del modem a 56,6 °C, quarta = spegnimento a 73 °C; `[batt_therm]` spegne a 67 °C.
- LiveDisplay: feature `org.lineageos.livedisplay` in `product/etc/permissions`, demoni vendor `vendor.lineage.livedisplay-service.sdm` e `vendor.display.color@1.0-service`.
- zram 3 GiB lz4, `swappiness` 100, da `fstab.lilac`; `CONFIG_ZRAM_WRITEBACK` spento, quindi non può appoggiarsi alla flash.

## Comando LED torcia (root, qualunque ROM lilac)
```sh
cd /sys/class/leds
# acceso: corrente in mA per LED (max 200), poi interruttore comune
echo 100 > led:torch_0/brightness; echo 100 > led:torch_1/brightness; echo 1 > led:switch_0/brightness
# spento
echo 0 > led:switch_0/brightness; echo 0 > led:torch_0/brightness; echo 0 > led:torch_1/brightness
```
- Scavalca fotocamera e Android: se il LED non si accende così, il guasto è hardware e nessuna ROM lo risolve. Guasti rilevati dal driver: `cat led:switch_0/fault_status` e `dmesg | grep flashv2` (`led short/open fault`).
- Ricavato da driver, device tree e `init.lilac.rc`, senza riscontro sul telefono.
- Con il servizio `appliance-torch` nella ROM: `torch on|off|status`, spegnimento automatico dopo `TORCH_OFF_SECONDS`. Scrivendo a mano nei nodi il LED resta acceso finchè non lo si spegne.

## Limiti hardware
Undervolt non applicabile (CPR hardware, nessun nodo di voltaggio); partizioni fisse nel GPT, `resize2fs -M` riduce solo il filesystem.
