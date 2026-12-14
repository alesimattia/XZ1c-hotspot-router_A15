---
name: reference-build-rom-zip
description: Procedura per produrre lo zip della ROM appliance lilac dalla sorgente 23.2 (comando, opzioni, fasi, vincoli d'ordine, flash e primo avvio, errori tipici)
metadata:
  type: reference
---

Struttura degli script in [[reference-toolchain-debloat]]; ispezione della sorgente in [[reference-extract-rom-zip]].

## Comando
`TOOLS\build-rom.cmd <sorgente>` (Windows) o `bash TOOLS/build-rom.sh <sorgente>` (macOS); da Git Bash anche `python TOOLS/rom_build.py <sorgente>`. La sorgente è lo zip OTA della variante KSU o la sua cartella estratta (usata così com'è, mai modificata).
Opzioni: `-o <zip>`, `--twrp <img>` (aggiunge `twrp.img` e il suo flash su FOTAKernel nell'updater-script), `--no-boot-patch` (boot invariato), `--no-imou-gw`, `--work <dir>`, `--dry-run`, `--repack-only`. Solo per diagnosi: `--fbe-variant` (anche `<nome>-fbe.zip` con la cifratura di serie) e `--no-vendor-edit` (cifratura di serie nello zip principale); la ROM pubblicata ha la cifratura di `/data` spenta per requisito.

## Prerequisiti
- Rete per il primo download degli asset (tgz di Tailscale, go2rtc, curl) in `EXTRACTED/assets`; il manager KSU è committato in `TOOLS` e non si scarica. Un hash diverso ferma la build.
- `TOOLS/tetherctl/tetherctl.dex` presente (committato; si rifà con `build_tetherctl.py`), testi in `TOOLS/licenses/`.
- Spazio nella cartella di lavoro: le immagini raw sono circa 5,2 GB (system) e 1,6 GB (vendor), più i dat temporanei.

## Fasi di rom_build.py
0. asset di terzi; 1. sorgente; 2. `brotli -d` e `sdat2img` in `EXTRACTED/{system,vendor}.img`;
3. system: debloat, manager KSU, servizio appliance, `build.prop` di system e product (`appliance_system`), Tailscale (`tailscale_system`), gateway (`imou_gateway`);
4. vendor: componenti SO-02K tolti (con le righe del modulo in `modules.dep` e `modules.alias`), copia per la variante, FBE spenta in `/etc/fstab.lilac`;
5. `e2fsck -fyD`, `resize2fs -M`, `e2fsck -fy`; 6. `img2simg`, `img2sdat -v 4`, `brotli -q 9`;
7. `boot.img` con `kernelsu.allow_shell=1`, `update-binary` sostituito con quello della 22.2 (`TOOLS/updater/`, verifica sha256), staging in `EXTRACTED/stage`, zip STORE non firmato (e la variante con il solo vendor diverso).

## Output attesi con la sorgente 23.2 r2
- Dry-run e build: 723 file e 208 cartelle tolti da system, 8 file da vendor, nessun `[skip] assente`.
- `system.img` dopo lo shrink circa 1,93 GB, `vendor.img` circa 470 MB; `system.new.dat.br` circa 818 MB, `vendor.new.dat.br` circa 167 MB.
- Zip di circa 1,05 GB con 15 membri: metadata, `update-binary`, `updater-script`, `install/bin/backuptool.*`, system e vendor (`new.dat.br`, `transfer.list`, `patch.dat`), `boot.img`, `twrp.img`.
- Verifica di andata e ritorno: `sdat2img` dei dat dello zip, poi `debugfs` su file, hash, etichetta e modo. `debugfs stat` stampa solo i bit dei permessi (`Mode:  0644`), senza il tipo di file. `/system/build.prop` resta 0600 `system_file` come nella sorgente.

## Pubblicazione
Release GitHub con due asset: lo zip principale e l'immagine TWRP, che serve alla prima installazione perchè lo zip si flasha da una recovery già presente. La variante `-fbe` non si pubblica; i binari stanno nella release o si scaricano, tranne il manager KSU e la TWRP, committati.

## Vincoli
- `img2sdat` accetta solo immagini sparse: `img2simg` prima. `transfer.list` versione 4; `*.patch.dat` vuoti ma presenti.
- Rimozioni prima delle scritture: dopo `resize2fs -M` resta poco spazio libero.
- L'editing non è idempotente: `assert_pristine()` rifiuta un'immagine con `/system/etc/ksu`, `/system/etc/appliance` o `/system/etc/tailscale`; si riparte dalla sorgente, oppure `--repack-only` per solo ripacchettizzare.
- Il dry-run deve chiudere senza nessuna voce `[skip] assente`: una voce indica una lista non allineata alla sorgente.

## Flash e primo avvio
Recovery (TWRP), backup, Format Data (obbligatorio passando da un'altra ROM: chiavi di piattaforma diverse e FBE spenta), `adb sideload`. Se la ROM non si avvia si ripristina il backup TWRP. Al primo avvio nessuna procedura guidata: il servizio `appliance` imposta il provisioning, installa il manager KSU, abilita adb root anche via TCP, configura e accende l'hotspot e accende i dati; SSID e password dell'hotspot si impostano una volta in Impostazioni. Tailscale apre l'URL di login in Jelly. Root: `adb shell` è già root.
- Sideload da TWRP 3.7.1_12: `adb shell twrp sideload` porta la recovery in stato `sideload`. Installazione circa 97 s; esito in `/tmp/recovery.log` (`script succeeded`, `RC=0`). Dopo il sideload la GUI di TWRP riparte da sola (`TWRP crashed; disabling MTP`): è innocuo e il kernel resta acceso. Avvio della ROM circa 67 s.
- Dati mobili: `apns-conf.xml` della sorgente non copre tutti gli MVNO. Senza APN per l'MCC/MNC della SIM il log radio dà `NO_SUITABLE_DATA_PROFILE`; con un APN sbagliato `SETUP_DATA_CALL` risponde `SERVICE_OPTION_NOT_SUBSCRIBED (0x21)`. Rimedio da adb root: `content insert --uri content://telephony/carriers --bind name:s:.. --bind numeric:s:<mccmnc> --bind mcc:s:.. --bind mnc:s:.. --bind apn:s:.. --bind type:s:default,supl,ia --bind protocol:s:IPV4V6 --bind roaming_protocol:s:IPV4V6 --bind carrier_enabled:i:1`, poi `content insert --uri content://telephony/carriers/preferapn --bind apn_id:i:<_id>`, poi `svc data disable; svc data enable`. Il Format Data cancella l'APN aggiunto. Senza dati `tailscaled` resta in `NeedsLogin` con `network is unreachable`.

## Errori tipici
- `binari mancanti: brotli` → dipendenza assente (su Windows `ucrt64\bin` o `mingw64\bin` di Git).
- `workaround link fallito` → immagine a metà lavorazione: rifare da capo.
- `fstab.lilac non trovato nel vendor` → layout del vendor cambiato; `--no-vendor-edit` per costruire con la cifratura.
- `riga attesa assente: ro.debuggable=0` o `ro.storage_manager.enabled=true` → `build.prop` della sorgente cambiato.
- `tetherctl.dex mancante` → `python TOOLS/tetherctl/build_tetherctl.py`.
- `updater-script: anchor del flash boot non trovata` (con `--twrp`) → updater-script della sorgente cambiato.
