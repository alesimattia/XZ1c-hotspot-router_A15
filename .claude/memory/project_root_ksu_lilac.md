---
name: project-root-ksu-lilac
description: Root e debug root della ROM appliance lilac 23.2: driver KernelSU del fork, manager solo da /data/app installato dal servizio appliance, allow_shell dalla cmdline del boot, adb root con adbroot e ro.debuggable, collegamento adb remoto via Tailscale
metadata:
  type: project
---

Root della ROM senza concessioni a schermo. Sorgente [[reference-rom-lilac-ksu]], servizio che lo applica [[reference-toolchain-debloat]].

## Driver (fork sunplex07/KernelSU-Next)
- Firme manager accettate: KernelSU-Next (cert 0x3e6, sha256 `79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7`) e KernelSU tiann (`c371061b…`). Versione driver riportata = versionCode del manager: va bene qualsiasi versione.
- Manager cercati solo in `/data/app` (`throne_tracker.c`, `search_managers("/data/app", 2, …)`), fino a 8: uno in `/system/app` non è mai riconosciuto.
- `kernelsu.allow_shell=1` (parametro del modulo, via cmdline): la shell adb (uid 2000) ottiene `su` senza allowlist.
- Certificato di un APK: seguire la sequenza di u32 del blocco `0x7109871a` come `check_block()`; un parsing annidato ingenuo dà 309 B e un hash sbagliato.

## Root nella ROM
- Manager KernelSU-Next v3.4.2 (in `TOOLS`, sha256 verificato) in `/system/etc/ksu/`; `appliance` lo installa con `pm install` a ogni avvio finchè `pm path com.rifsxd.ksunext` non lo trova. `pm` da init nel dominio su funziona (verificato su emulatore Android 16 con la stessa sepolicy: "Success"); sepolicy con `allow domain su fd use` e binder verso su.
- `boot.img`: `boot_patch.py` aggiunge `kernelsu.allow_shell=1` alla cmdline dell'header (kernel e ramdisk identici; l'id SHA-1 dell'header non dipende dalla cmdline).
- Il ramdisk non ha `ksud`: il driver inietta in `init.rc` le chiamate a `/data/adb/ksud`, che il manager installa alla prima apertura. I servizi della ROM sono servizi init, indipendenti dai moduli KSU.

## adb root (anche TCP)
- `adb root` passa dal servizio `adbroot` (`/system_ext/bin/adb_root`, `class main`), che all'avvio legge `/data/adbroot/enabled` ("1" = abilitato, come l'interruttore delle Opzioni sviluppatore). adbd resta root all'avvio solo con `(ANDROID_DEBUGGABLE || ro.debuggable) && service.adb.root=1`.
- ROM: `ro.debuggable=1` in `/system/build.prop`; `appliance` scrive `/data/adbroot/enabled`, riavvia `adb_root`, imposta `service.adb.root=1` e `persist.adb.tcp.port`, riavvia adbd. `ro.adb.secure=1`: chiavi adb obbligatorie.
- Firewall di `appliance`: porta adb TCP solo da `lo`, `tailscale0` e interfaccia hotspot.

## Collegamento remoto (Tailscale)
- `adb connect xz1c-gateway:5555` → `adb -s xz1c-gateway:5555 shell` (già root, `uid=0`, `u:r:su:s0`); a fine lavoro `adb disconnect xz1c-gateway:5555`. Il client deve stare nel tailnet. `xz1c-gateway` = hostname Tailscale della ROM (`--hostname`), MagicDNS anche come nome breve; senza MagicDNS l'IP da `tailscale status | grep xz1c-gateway`.
- Prerequisiti: login Tailscale fatto (URL aperto in Jelly al primo avvio); dati attivi (senza APN per MCC/MNC della SIM resta offline: [[reference-build-rom-zip]]); chiave adb del computer in `/data/misc/adb/adb_keys` (sopravvive al riavvio). Computer nuovo: richiesta a schermo sul telefono, oppure `~/.android/adbkey.pub` aggiunta ad `adb_keys` da una shell già root.
- Riavvio: torna raggiungibile da solo in circa 90 s (tailscaled e 5555 li riavvia `appliance`); attesa: ciclo `adb connect` + `getprop sys.boot_completed`.
- Nel tempo: la chiave del nodo scade dopo 180 giorni ("Disable key expiry" in console Tailscale); wakelock solo in carica, quindi tenere il telefono alimentato. La rotta `192.168.69.0/24` va approvata in console solo per i client dell'hotspot: adb non ne ha bisogno.
