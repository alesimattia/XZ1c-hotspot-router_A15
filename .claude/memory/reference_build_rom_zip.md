---
name: reference-build-rom-zip
description: Procedura per produrre lo zip della ROM appliance lilac dalla sorgente 24.0 (comando, opzioni, fasi, vincoli d'ordine, flash e primo avvio, errori tipici)
metadata:
  type: reference
---

Struttura degli script in [[reference-toolchain-debloat]]; ispezione della sorgente in [[reference-extract-rom-zip]].

## Comando
`bash TOOLS/build-rom.sh <sorgente> --boot lineage-24.0-20261223-r2-boot-vanilla-lilac.img -o <zip> --work <cartella esterna>` (Windows: `TOOLS\\build-rom.cmd`). La sorgente è lo zip OTA o la sua cartella estratta, mai modificata.
Opzioni: `--boot <img>` (stessa versione del kernel della sorgente, altrimenti si ferma), `--twrp <img>` (default la TWRP del repository, unica recovery), `--no-boot-patch`, `--no-imou-gw`, `--dry-run`, `--repack-only`. Solo per diagnosi: `--keep-32bit`, `--fbe-variant`, `--no-vendor-edit`.

## Prerequisiti
- Rete per il primo download di Tailscale e go2rtc in `EXTRACTED/assets`; KernelSU, OpenSSH, `tetherctl.dex` e TWRP sono nel repository. Un hash diverso ferma la build.
- La sorgente spacchettata con le immagini originali resta in `EXTRACTED/<nome sorgente>/`; le copie modificate `EXTRACTED/{system,vendor}.img` (5,2 e 1,6 GB) e la cartella di lavoro si cancellano a zip pronto.

## Fasi di rom_build.py
0. asset; 1. sorgente; 2. `brotli -d` e `sdat2img`; 3. system: `appliance_system`, `image_patches`, `openssh_system`, `tailscale_system`, `imou_gateway`; 4. vendor: debloat, `image_patches`, solo 64 bit, FBE spenta; 5. fsck, shrink, limite di `system.img` a 2200 MiB (oltre c'è lo spazio dati `Extra`); 6. `img2simg`, `img2sdat -v 4`, `brotli -q 9`; 7. boot con cmdline modificata, TWRP, `update-binary` della 22.2, zip STORE non firmato.

## Controlli
- Dry-run sulla 24.0 r2: 2024 file e 211 cartelle da system, 58 file da vendor, nessun `[skip] assente`; ogni contenuto da modificare viene cercato anche in dry-run.
- Andata e ritorno: `sdat2img` dei dat dello zip, poi `debugfs` su file, hash, etichetta e modo.

## Pubblicazione
Solo se l'utente la chiede. Release GitHub con due asset: lo zip principale e l'immagine TWRP, che serve alla prima installazione perchè lo zip si flasha da una recovery già presente. La variante `-fbe` non si pubblica.

## Vincoli
- `img2sdat` accetta solo immagini sparse: `img2simg` prima. `transfer.list` versione 4; `*.patch.dat` vuoti ma presenti.
- Rimozioni prima delle scritture: dopo `resize2fs -M` resta poco spazio libero.
- L'editing non è idempotente: `assert_pristine()` rifiuta un'immagine con `/system/etc/ksu`, `/system/etc/appliance` o `/system/etc/tailscale`; si riparte dalla sorgente, oppure `--repack-only` per solo ripacchettizzare.
- Il dry-run deve chiudere senza nessuna voce `[skip] assente`: una voce indica una lista non allineata alla sorgente.

## Flash e primo avvio
Recovery (TWRP), backup, Format Data (obbligatorio passando da un'altra ROM: chiavi di piattaforma diverse e FBE spenta), `adb sideload`. Se la ROM non si avvia si ripristina il backup TWRP. Al primo avvio nessuna procedura guidata: il servizio `appliance` imposta il provisioning, installa il manager KSU, abilita il root di adb anche via TCP, configura e accende l'hotspot e accende i dati; SSID e password dell'hotspot si impostano una volta in Impostazioni. Tailscale apre l'URL di login in Jelly. Root: `adb shell` è già root.
- Sideload da TWRP 3.7.1_12: `adb shell twrp sideload` porta la recovery in stato `sideload`. Installazione circa 97 s; esito in `/tmp/recovery.log` (`script succeeded`, `RC=0`). Dopo il sideload la GUI di TWRP riparte da sola (`TWRP crashed; disabling MTP`): è innocuo e il kernel resta acceso. Avvio della ROM circa 67 s.
- Dati mobili: `apns-conf.xml` della sorgente non copre tutti gli MVNO. Senza APN per l'MCC/MNC della SIM il log radio dà `NO_SUITABLE_DATA_PROFILE`; con un APN sbagliato `SETUP_DATA_CALL` risponde `SERVICE_OPTION_NOT_SUBSCRIBED (0x21)`. Rimedio da adb root: `content insert --uri content://telephony/carriers --bind name:s:.. --bind numeric:s:<mccmnc> --bind mcc:s:.. --bind mnc:s:.. --bind apn:s:.. --bind type:s:default,supl,ia --bind protocol:s:IPV4V6 --bind roaming_protocol:s:IPV4V6 --bind carrier_enabled:i:1`, poi `content insert --uri content://telephony/carriers/preferapn --bind apn_id:i:<_id>`, poi `svc data disable; svc data enable`. Il Format Data cancella l'APN aggiunto. Senza dati `tailscaled` resta in `NeedsLogin` con `network is unreachable`.

## Errori tipici
- `binari mancanti: brotli` → dipendenza assente (su Windows `ucrt64\bin` o `mingw64\bin` di Git).
- `fstab.lilac non trovato nel vendor` → layout del vendor cambiato; `--no-vendor-edit` per costruire con la cifratura.
- `riga attesa assente` o `righe attese assenti` → file di testo della sorgente cambiato; `sequenza attesa trovata N volte` → binario o APK cambiato, la modifica va ricavata di nuovo.
- `tetherctl.dex mancante` → `python TOOLS/tetherctl/build_tetherctl.py`.
- `updater-script: anchor del flash boot non trovata` → updater-script della sorgente cambiato.
