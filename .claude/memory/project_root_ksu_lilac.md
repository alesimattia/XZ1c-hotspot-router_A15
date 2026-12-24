---
name: project-root-ksu-lilac
description: Root della ROM appliance lilac 24.0 (build user): dominio u:r:ksu:s0 per i servizi init, manager KernelSU ufficiale solo da /data/app, ksud e funzione adb_root per adbd, allow_shell dalla cmdline, firewall adb, collegamento adb remoto via Tailscale
metadata:
  type: project
---

Root senza concessioni a schermo. Sorgente [[reference-rom-lilac-ksu]], servizio che lo applica [[reference-toolchain-debloat]].

## Driver nel kernel 24.0 (4.4.302-mirvora)
- Firme manager accettate (`check_block`): `0x33b` `c371061b…` = KernelSU ufficiale (tiann); `0x375` `484fcba6…`; `0x377` `d3469712…`. NON KernelSU-Next (`0x3e6` `79e59011…`), che ha interfaccia 5 contro la 7 del driver. Versione driver 35350.
- Manager cercato solo in `/data/app`. Parametri `kernelsu.*`: `allow_shell` (uid 2000 ottiene `su`), `force_feature`, `norc`, `preinit`, `block_modules`.
- Crea il dominio permissivo `u:r:ksu:s0`, con regole per init, binder, logd e servicemanager; il kernel stesso lo usa per far lanciare `ksud` a init.

## Build user
- `u:r:su:s0` esiste nella policy ma init non può entrarci: ogni servizio della ROM usa `seclabel u:r:ksu:s0`.
- `adbd` rifiuta il root ("cannot run as root in production builds"): `ro.debuggable` e `service.adb.root` non servono. Lo dà la funzione `adb_root` di KernelSU (LD_PRELOAD di `/data/adb/ksu/lib/libadbroot.so` su adbd), attiva al riavvio di adbd.

## Nella ROM
- `/system/etc/ksu/`: APK del manager (committato in `TOOLS`, sha256 verificato), `ksud` e `libadbroot.so` estratti dall'APK. `appliance.sh` (`ensure_ksu`, `ensure_adb_root`): `pm install`, `ksud install --libadbroot <file>`, `ksud feature set adb_root 1`, `ksud feature save`, riavvio di adbd. Ripiego sempre valido: `adb shell su`.
- `ro.adb.secure=1`: chiavi adb obbligatorie. Porta 5555 ammessa dal firewall solo da `lo`, `tailscale0` e hotspot.

## Collegamento remoto (Tailscale)
- `adb connect xz1c-gateway:5555` → `adb -s xz1c-gateway:5555 shell`; a fine lavoro `adb disconnect xz1c-gateway:5555`. Il client deve stare nel tailnet; senza MagicDNS l'IP da `tailscale status | grep xz1c-gateway`.
- Prerequisiti: login Tailscale fatto; dati attivi (senza APN per MCC/MNC della SIM resta offline: [[reference-build-rom-zip]]); chiave adb del computer in `/data/misc/adb/adb_keys`.
- La chiave del nodo scade dopo 180 giorni ("Disable key expiry" in console). La rotta `192.168.69.0/24` va approvata in console solo per i client dell'hotspot.
