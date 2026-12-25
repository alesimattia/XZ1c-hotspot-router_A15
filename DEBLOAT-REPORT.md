# Report: ROM appliance hotspot lilac, root KernelSU

---
## v6b: torcia senza fotocamera, servizi più leggeri, solo italiano e inglese (build su macOS, 25/12/26)

Costruita da zero dalla stessa sorgente 24.0 della v6, con lo stesso boot e la stessa recovery. Restano tutte le funzioni della v6, compreso l'avvio automatico di hotspot, dati mobili e Tailscale.

**Pacchetto prodotto:** `lineage-24.0-20261223-r2-lilac-appliance-KSU-debloat-v6b.zip`, 864.517.298 byte, sha256 `c6823e8e6522279821c0e0496824b8184fe52f03914562357d6a3bced7e03024`, non firmato, 15 membri, flash da TWRP.

### Novità
- **Torcia indipendente dalla fotocamera**: il riquadro Torcia e la scorciatoia della schermata di blocco comandano il LED tramite il suo driver nel kernel, quindi funzionano anche con la fotocamera guasta. Spegnimento automatico dopo 15 minuti; comando `torch on|off|status` da adb e SSH.
- **Servizi più leggeri**: i programmi lanciati da `appliance`, `imou-gw` e `tailscaled` scendono da 70,7 a 19,7 ogni 10 secondi, con gli stessi controlli e gli stessi tempi.
- **Solo italiano e inglese** nelle app di sistema.
- **Limite termico dell'hotspot** a 65 °C invece di 57.
- **GPS utilizzabile**: il servizio non spegne più la localizzazione a ogni avvio.
- **Aggiornamenti automatici del sistema** spenti e senza indirizzo.
- **Profili colore** (LiveDisplay) tolti: due demoni in meno. Le voci in Impostazioni restano.
- **Tailscale 1.106.6**.
- Indirizzo del progetto in Impostazioni, Info sullo smartphone, Numero build.
- Toolchain: la sorgente spacchettata resta in `EXTRACTED/<nome>/` e le modifiche si fanno su copie.

### Dimensioni
| | Sorgente | v6 | v6b |
|---|--:|--:|--:|
| File di system (byte) | 2.167.311.277 | 1.652.073.032 | 1.448.775.230 |
| File di vendor (byte) | 458.499.608 | 410.969.123 | 410.057.908 |
| `system.img` (byte) | 5.242.880.000 | 1.694.543.872 | 1.483.247.616 |
| Zip (byte) | 1.178.865.089 | 930.509.434 | 864.517.298 |

Tolti da system 2024 file e 211 cartelle, da vendor 58 file. Il codice precompilato di SystemUI, 74 MB, non è più nella ROM: Android lo ricrea al primo avvio, che dura di più.

### Verifiche fatte
- **SystemUI e LineageParts** modificate: accettate dal verificatore della ROM stessa (`dex2oat64`) come le originali; una versione sbagliata apposta viene respinta. SystemUI si compila per intero.
- **Lingue**: nei 15 APK ogni valore predefinito, inglese e italiano è identico alla sorgente; `idmap2` della ROM li legge e dà le stesse mappe degli overlay.
- **Rimozioni**: 3212 programmi e librerie, APEX compresi, senza dipendenze rotte; nessun jar di avvio tolto; 103 app integre, con le librerie e i permessi che richiedono.
- **Confronto con la sorgente**: 36 file modificati, tutti previsti, con modo, proprietario ed etichetta invariati. Le immagini ricavate dallo zip sono identiche a quelle controllate.
- **Script** in un contenitore arm64 con la shell della ROM e comandi Android simulati: avvio da zero, hotspot e dati spenti a mano, cambio di rete, rete ferma, demone Tailscale bloccato, torcia. Lo stato letto dal socket di `tailscaled` vero coincide con quello della CLI.
- **Non provata sul telefono.** Da verificare: avvio, LED della torcia, riquadro Torcia, limite termico, GPS, oltre ai punti della v6.

### Flash
Come la v6: TWRP, backup, Format Data venendo da un'altra ROM, `adb sideload`. Passando dalla v6 senza Format Data la localizzazione resta spenta finchè non la si riaccende in Impostazioni.

---
## v6: LineageOS 24.0 (Android 17), stabilità, KernelSU ufficiale (build su macOS, 24/12/26)

La v6 riparte dalla sorgente 24.0 senza GApps. Corregge le cause trovate di telefono irraggiungibile e riduce ancora il sistema.

**Pacchetto prodotto:** `lineage-24.0-20261223-r2-lilac-appliance-KSU-debloat-v6.zip`, 930.509.434 byte, sha256 `3d24fd2b53f029e8e958f7c9f6be4a26b10a88d72ee39e80a081b2fe777e5166`, non firmato, 15 membri, flash da TWRP, con l'`update-binary` di LineageOS 22.2. Sorgente: `lineage-24.0-20261223-r2-UNOFFICIAL-lilac-mirvora.zip` (Android 17, build `user`, kernel 4.4.302 con KernelSU), sha256 `faeda4e4ec6e5e7c8edb6b8e5210912e2f46d5ee2be83d34a6195f1b55566c10`, con il boot `lineage-24.0-20261223-r2-boot-vanilla-lilac.img`, sha256 `c865af43583db9b7f8f443616fd7c33127fed7252c434d7364fa78021d5ad730`. Unica recovery: `twrp-3.7.1_12-0-20250728-lilac.img`.

### Stabilità
- **Limite di carica**: al limite l'HAL della sorgente sospende l'ingresso USB, Android si vede a batteria e il wakelock veniva rilasciato. Il servizio imposta anche il limite nativo Sony, un punto sotto quello di Android, che ferma solo la batteria; il wakelock segue la presenza del cavo. Il limite si può impostare dal 40%.
- **Crash**: un errore fatale di `init` riavvia Android invece di fermarsi in recovery; niente memory dump nè ripristino di fabbrica automatico.
- **Rete mobile**: controllo di connettività riattivato verso Cloudflare. Senza traffico il servizio riaggancia i dati dopo circa 20 secondi, rifà la registrazione radio dopo 1 minuto e riavvia dopo 10 minuti, al massimo una volta ogni 6 ore.
- **Tailscale**: controllo continuo con tempo massimo sulla CLI; il demone riparte se resta scollegato con internet funzionante.
- **Traccia dei guasti** in `/data/adb/appliance/log`: log a rotazione, motivo del riavvio e pstore degli ultimi 5 avvii.

### Novità
- **KernelSU ufficiale** 3.3.2 (32776) al posto di KernelSU-Next, la cui firma non è accettata dal kernel della 24.0. Servizi in `u:r:ksu:s0`; root di adb con la funzione `adb_root` di KernelSU, perchè `adbd` di una build `user` lo rifiuta.
- **OpenSSH riparato**, non configurato e senza chiavi: `libssh.so` e `sshd` ricompilati con SHA-384/512 e senza il limite che bloccava `poll`. L'accesso SSH pronto all'uso resta quello di Tailscale.
- **Torcia a 200 mA** per LED, il massimo del device tree.
- **Spazio dati extra** nella partizione system oltre i 2200 MiB, montato in `Extra` nella memoria interna (circa 2,6 GiB), senza ripartizionare. Si perde installando un'altra ROM.
- **Impostazioni**: tolte le funzioni dichiarate "stampa" e "gestore credenziali", rimaste senza la loro app. La prima è la causa probabile del blocco di Impostazioni aprendo le preferenze Bluetooth nella v5.
- **Animazioni** tutte spente, comprese tastiera e gesto indietro.

### Debloat
- File di system da 2.167.311.277 a 1.652.073.032 byte, di vendor da 458.499.608 a 410.969.123. Tolti da system 2018 file e 209 cartelle, da vendor 47 file; file APK, overlay compresi, da 186 a 103, nessuno di Google.
- Oltre alle liste della v5: WebView a 32 bit, dizionari della tastiera, ArtFilterCamera e SoundPhotoCamera, ImsServiceEntitlement, sfondo, strumenti di profilazione, vim, recovery di serie, librerie orfane e demoni senza utilizzatori (CAS, clearkey, DPM, `tui_comm`, `qteeconnector`, `qdutils_disp`).
- **Solo zygote a 64 bit**: le app a 32 bit non si installano più. `--keep-32bit` ricostruisce la ROM con entrambi.
- **Widevine** resta e parte solo quando un'app lo chiede.

### Verifiche fatte
- Andata e ritorno sullo zip: ogni file di system e vendor confrontato con la sorgente per contenuto, modo, proprietario ed etichetta. Ci sono solo le differenze previste. File aggiunti uguali a quelli del repository, manifest VINTF valido, nessun servizio rimasto attivo senza il suo binario.
- `system.img` 1.694.543.872 byte, `vendor.img` 409.624.576; la scrittura di system finisce a 1616 MiB, senza comandi `erase`.
- `boot.img`: cambia solo la riga di comando nell'header, con id ricalcolato.
- In un contenitore arm64 con i binari della ROM: servizio `appliance` e recupero della rete con comandi simulati, spazio extra su una partizione finta, controllo di Tailscale, OpenSSH con chiavi ed25519 ed ecdsa-384.
- **Non provata sul telefono.** Da verificare al primo avvio: avvio con il solo zygote a 64 bit, servizi in `u:r:ksu:s0`, root di adb, ritorno in Android dopo un panic del kernel, limite di carica, torcia, spazio extra, VoLTE, NFC, fotocamera e pagina Bluetooth.

### Flash
TWRP, backup, Format Data (obbligatorio: cambiano base e chiavi), `adb sideload`. Se il telefono non si avvia si torna in TWRP e si ricostruisce con `--keep-32bit`.

---
## v5: LineageOS 23.2 (Android 16), autoconfigurata (build su Windows, 14/12/26)

La v5 riparte dalla sorgente 23.2 e riprende quanto fatto nella v4: la base Android è diversa, quindi le liste e gli script sono riscritti sui percorsi della 23.2 invece di modificare lo zip v4.

**Pacchetto prodotto:** `lineage-23.2-20261206-r2-lilac-appliance-KSU-debloat-v5.zip`, 1.045.377.312 byte, sha256 `722818598f5d3272f216c6bc882509277eabc812d1b9973853e7d73bfd148485`, non firmato, 15 membri, flash da TWRP, con l'`update-binary` di LineageOS 22.2 (`TOOLS/updater/`). Sorgente: cartella `lineage-23.2-20261206-r2-UNOFFICIAL-KSU-lilac` (Android 16, `userdebug`, kernel 4.4.302 con KernelSU-Next nel kernel), usata senza modificarla. Recovery inclusa e scritta su FOTAKernel: `twrp-3.7.1_12-0-20250728-lilac.img`, 39.071.744 byte, sha256 `260e8a41cd1e58d19b199bb0bf04aeef6ad63739dc31c8170f5bd474c0191a1a`.

### Novità rispetto alla v4
- **Root senza conferme sullo schermo**: `kernelsu.allow_shell=1` nella cmdline del `boot.img` (`TOOLS/boot_patch.py`, kernel e ramdisk invariati, id dell'header ricalcolato). Manager KernelSU-Next v3.4.2 in `/system/etc/ksu/`, installato dal servizio `appliance` a ogni avvio se manca, perchè il driver lo riconosce solo in `/data/app`.
- **adb root anche via TCP 5555**: `ro.debuggable=1`, adb root di Lineage abilitato, `service.adb.root=1`, `persist.adb.tcp.port=5555`. Un firewall ammette la 5555 solo da `lo`, `tailscale0` e hotspot. Le chiavi adb restano obbligatorie.
- **Servizio `appliance`** (root, `u:r:su:s0`): provisioning senza procedura guidata, impostazioni senza Google, animazioni a zero. Tiene l'hotspot acceso con l'helper `TetherCtl` (`TetheringManager`, perchè su Android 16 un AP avviato da fuori può restare senza DHCP nè NAT) sulla banda 2,4 GHz e senza spegnimento automatico. Accende i dati mobili e tiene un wakelock solo quando il telefono è in carica. SSID e password dell'hotspot si impostano in Impostazioni.
- **Tailscale nativo**: `tailscaled` 1.106.5 Linux arm64 in `/system/etc/tailscale` come servizio init, in TUN con `--netfilter-mode=nodivert`. Lo script aggancia le catene di Tailscale e aggiunge la regola `pref 5100` per i pacchetti marcati, con ripiego automatico in userspace. App Tailscale e VpnDialogs tolte; l'URL di login si apre in Jelly.
- **Gateway `imou-gw`**: subnet delle telecamere, go2rtc e curl; hotspot, adb e impostazioni passano ad `appliance`.
- **Debloat aggiunto**: 8 orologi del lockscreen (`SystemUIClocks-*`) e procedura guidata (LineageSetupWizard con overlay e RRO). Componenti SO-02K: app MobileFeliCa, permessi e jar FeliCa, HAL NFC CXD, modulo `sony_carillon_nfc` con le sue righe in `modules.dep` e `modules.alias`, librerie e firmware CXD224x. Bootanimation, suoni tranne il default di ogni tipo, font tranne i 10 usati. AlphaInventor tolto.
- **Restano**: fotocamera Sony completa con gli add-on, Jelly per il login, `LilacClockPluginsOverlay` (allowlist di XperiaParts).
- **Cifratura di `/data` spenta** in `/etc/fstab.lilac` del vendor.
- Note di licenza dei binari di terzi in `/system/etc/appliance/THIRD_PARTY_NOTICES.txt` e in `TOOLS/licenses/`.

### Verifiche fatte
- Misure: `system.img` dopo lo shrink 1.925.521.408 byte, `vendor.img` 469.487.616; `system.new.dat.br` 818.177.681, `vendor.new.dat.br` 167.423.112. Tolti da system 723 file e 208 cartelle, da vendor 8 file.
- Andata e ritorno sullo zip finale con `sdat2img` e `debugfs`, tutto corrispondente:
  - system: rimozioni e file tenuti; file aggiunti con modo, root:root ed etichetta `system_file`; hash degli asset; fine riga LF degli script; `build.prop` di system (0600) e di product; suoni; nessun dato personale nei file aggiunti.
  - vendor: fstab senza `fileencryption`, file SO-02K assenti, `modules.dep` senza il modulo CXD e con quello NXP.
  - boot e updater: cmdline e id del `boot.img`; `updater-script` con il flash di `twrp.img` su FOTAKernel.
- Emulatore Android 16 QPR2 (`android-36.1` google_apis x86_64, con la stessa sepolicy di `su`), tutto riuscito:
  - servizi in `u:r:su:s0`, `pm install` del manager, adb root via TCP;
  - hotspot con `TetherCtl` in TetheredState e riacceso in automatico, firewall, wakelock;
  - `tailscaled` in TUN da subnet router verso una telecamera simulata;
  - Jelly sulla pagina di login;
  - ripartenza automatica dopo il riavvio.
- Telefono (G8441, TWRP 3.7.1_12):
  - l'`update-binary` della 23.2 si interrompe sotto TWRP (`arc4random data MADV_WIPEONFORK failed`, `Updater process ended with signal: 6`): è linkato con la bionic di Android 16 e il kernel 4.4 della recovery non ha `MADV_WIPEONFORK`. Lo zip usa quello della 22.2, sostituito da `rom_build.py`; installazione in 97 s;
  - avvio in 67 s; `kernelsu.allow_shell=1` nella cmdline, `adb shell` root, `ro.crypto.state=unsupported`; servizi `appliance`, `tailscaled` e `adb_root` attivi; manager KSU installato da solo; hotspot acceso; NFC NXP acceso;
  - Tailscale in TUN raggiunge il control plane e apre il login in Jelly.

### Flash
TWRP (dalla release se il telefono non l'ha già), backup, Format Data (obbligatorio passando da un'altra ROM), `adb sideload`. Al primo avvio nessuna procedura guidata: SSID e password dell'hotspot in Impostazioni, login Tailscale da Jelly, `adb shell` già root.

---
## v4: gateway delle telecamere (LineageOS 22.2, build su Windows, 14/12/26)

Il telefono fa da hotspot per due telecamere IP, da subnet router Tailscale verso la subnet fissa 192.168.69.0/24 e da server del live con go2rtc.

**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v4.zip` (root progetto), 919.043.149 byte, sha256 `da16c39d6105c98b7a770e7c5400561daacfe45506acd1c895954d0908c5cce0`, non firmato, flash via TWRP. Sorgente: `lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip`, sha256 `43e26eb435c5c0ce3f11ee744c9fb44d66c5ddab53eb60b7c7e45a44a36d5445`, in `EXTRACTED/ota/`.

### Aggiunte rispetto alla v3
- **VpnDialogs ripristinato** (`/system/priv-app/VpnDialogs`): è il consenso VPN che Tailscale chiede con `VpnService.prepare`; la sua voce in `privapp-permissions-platform.xml` c'è (controllata dalla build).
- **Tailscale 1.106.5** (APK ufficiale universale, sha256 `ce73d191…98dfe`) come app di sistema in `/system/app/Tailscale/`: nessuna dipendenza da Google, librerie native non compresse e allineate (`extractNativeLibs=false`), quindi niente cartella `lib/`.
- `/system/product/etc/sysconfig/imou-gw-power-save.xml`: Tailscale in `allow-in-power-save`.
- **Servizio `imou-gw`** (`/system/etc/init/imou-gw.rc`): root, `seclabel u:r:su:s0` (transizione `init` → `su` ammessa solo su userdebug, e questa build lo è), avviato su `sys.boot_completed=1`, non oneshot così init lo riavvia se termina. Esegue `/system/etc/imou-gw/boot.sh`, che passa a `gateway.sh` (o alla versione aggiornata in `/data/adb/imou-gw/`).
- `/system/etc/imou-gw/`: `boot.sh`, `gateway.sh`, modelli `gateway.env.example` e `go2rtc.yaml.example`, `bin/go2rtc` (v1.10.0 `linux_arm64`, sha256 `60cf1bd3…0b58`), `bin/curl` (8.24.0 musl aarch64, sha256 `da4d3e5d…7da4`).
- Cosa fa `gateway.sh` a ogni avvio e in ciclo: NTP su `pool.ntp.org`, controllo del captive portal spento, localizzazione spenta (niente servizi Google), VPN sempre attiva su Tailscale, Tailscale esclusa da Doze; hotspot riacceso se spento; seconda subnet 192.168.69.1/24 con route nella tabella 97 e `ip rule` a priorità 9000; firewall delle telecamere in `oem_fwd` (spento finchè non si prova); go2rtc; adbd su TCP 5555; limite di carica se configurato.

### Toolchain
- Nuovo `TOOLS/imou_gateway.py` (passo 0: download con verifica sha256 in `EXTRACTED/assets`; passo 3b: controlli e scrittura con l'etichetta della cartella di destinazione); `rom_build.py --no-imou-gw` per costruire senza gateway.
- **Bug corretto** in `rom_toolchain.write_file`: il workaround del `write` di e2fsprogs 1.44.5 chiamava `link N <dest>` invece di `link <N> <dest>`, quindi sotto Windows ogni file aggiunto restava senza voce di cartella e la build si fermava sull'APK del manager KSU.
- Build su Windows con `--work C:\tmp\xz1\EXTRACTED\work`.

### Verifiche fatte sul pacchetto
- `system.img` dopo shrink 1.818.112.000 byte; `system.new.dat.br` 738.172.626; `vendor.new.dat.br` 159.929.955; `boot.img` identico alla sorgente; 14 membri.
- Andata e ritorno: `system` decompresso dallo zip finale con `sdat2img`, poi `debugfs`: file del gateway, Tailscale, VpnDialogs e APK di KSU presenti, modi e `u:object_r:system_file:s0` corretti, `imou-gw.rc` integro, go2rtc con lo sha256 originale.

### Flash
- TWRP, `adb sideload`. La v3 aveva già la FBE spenta: senza Format Data `/data` dovrebbe restare (non verificato); con il Format Data si reinstalla il manager KSU da `/system/etc/ksu/`.
- Dopo il primo avvio: configurazione in `/data/adb/imou-gw/`, login di Tailscale dal browser (la ROM non ha un browser: se ne installa uno come app utente solo per il login), etichetta e scadenza della chiave impostate dal pannello di Tailscale, subnet routing, riavvio.

---
## ⭐ v2 — Ricostruzione su macOS (23/07/26) · correzione crash

Rebuild da ROM **pristina** (`~/Downloads/lineage-22`) su macOS con debugfs Homebrew (e2fsprogs 1.47.4). Diagnosi eseguita sul device reale via `adb` + `logcat`.

**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v3.zip` (root progetto) — **879.175.225 B (~838 MB)** · non firmato · flash via **TWRP**. La v2 e' stata rimossa: differiva solo per il manager KernelSU (vedi sotto).

### Cause radice individuate (non era "debloat eccessivo")
- **Settings/Launcher/DocumentsUI si chiudevano** → `SettingsHomepageActivity: "Device is not provisioned, exiting"`. Il debloat aveva rimosso **LineageSetupWizard** + `ro.setupwizard.mode=DISABLED`, ma `device_provisioned`/`user_setup_complete` (runtime) non venivano mai impostati: dovevano essere settati dal modulo KSU, **mai installato perché KSU crashava**. Verificato dal vivo: impostando i flag via `settings put`, Settings si apre.
- **KernelSU-Next crash** → `UnsatisfiedLinkError: libkernelsu.so not found`: `install_sysapp.py` copiava solo l'APK, senza estrarre le `.so` native in `lib/arm64/`.
- **Manager KSU mai riconosciuto** (v3) → `"i kernel non-GKI non sono supportati"`: il driver cerca il manager solo in `/data/app` (`search_manager("/data/app", 2)`), quindi un manager in `/system/app` non viene mai incoronato; inoltre l'APK di sistema (33214) faceva rollback al reboot dell'installazione utente. Fix: APK depositato in `/system/etc/ksu/` e installato a mano al primo boot, versione **v3.2.0 (33129)** perche' il driver e' `v3.2.0-legacy` (33132) e il v3.3.0 pretende >= 33188. Verificato sul device: manager "In esecuzione", hook Kprobes.
- **Camera `Available cameras: 0`** → HAL vendor `vendor.somc.hardware.camera.provider@1.0-service` in esecuzione ma 0 sensori: livello **kernel/vendor**, fuori da `/system`. **Fuori scope** (serve root per diagnosi dmesg).
- **Bootanimation "android" lampeggiante** → fallback stock di SurfaceFlinger quando manca `bootanimation.zip`.

### Modifiche v2 rispetto alla v1
- **Debloat più prudente**: ripristinati **LineageSetupWizard** (+ overlay Yoshino + privapp whitelist + RRO), **CertInstaller**, **CompanionDeviceManager**, **DownloadProviderUi**. Tenuti **DocumentsUI** (picker SAF) e **LineageParts** (contiene Trust — non isolabile). 655 file + 207 dir rimossi.
- **Fix KSU (v3)**: il Manager NON e' piu' un'app di sistema. L'APK **v3.2.0 (33129)** viene depositato in `/system/etc/ksu/` (0644, label `system_file`) e installato dall'utente al primo boot: il driver cerca il manager solo in `/data/app`.
- **AlphaInventor File Manager** aggiunto come system app in `/system/app/AlphaFileManager`.
- **build.prop**: `ro.storage_manager.enabled=false`, suoni default, **`debug.sf.nobootanimation=1`** (spegne il fallback). **Nessun** `setupwizard.mode=DISABLED` (wizard ripristinato → provisioning automatico al primo boot).
- **vendor.img**: rimosso `fileencryption=ice` dal `/vendor/etc/fstab.lilac` → **device encryption disabilitata** (richiede **wipe/format di /data**).

### Flash v2
1. Recovery **TWRP** (zip non firmato).
2. **Wipe → Format Data** (obbligatorio: encryption disabilitata; azzera anche lo stato sporco del primo boot v1).
3. `adb sideload lineage-...-v2.zip` (flasha system+vendor+boot).
4. Primo boot: parte **LineageSetupWizard** → completa il setup (imposta `device_provisioned`) → Settings e le altre app si aprono. Nessuna bootanimation (schermo nero in boot = atteso).
5. Installa l'APK del manager da `/system/etc/ksu/` col file manager, poi aprilo: deve mostrare **"In esecuzione — BUILT-IN (LEGACY)"**, hook **Kprobes**. Non aggiornarlo alla v3.3.0 (pretende driver >= 33188).

### Toolchain v2 (macOS)
`TOOLS/rom_build.py` (orchestratore) + `TOOLS/appliance_system.py` (debloat+KSU+AlphaInventor+build.prop) + `TOOLS/rom_toolchain.py` (binari e primitive debugfs per OS) · `sdat2img.py`/`img2simg.py`/`img2sdat.py` · `brotli`/`e2fsprogs`. Immagini intermedie in `EXTRACTED/` (gitignored).

---


**Dispositivo:** Sony Xperia XZ1 Compact (`lilac`) · Android 15 / SDK 35 · kernel **4.4.302-JustinLin099** (msm8998, 2SI, non-GKI) con **KernelSU-Next integrato**
**Sorgente:** `lineage-22.2-20260427-UNOFFICIAL-lilac-KSU.zip` (build justinlin099, variante KSU, firmata)
**Pacchetto prodotto:** `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v3.zip` — **879.175.225 B (~838 MB)** · non firmato · `adb sideload`
**Modulo:** `appliance_tweaks-ksu.zip` (root progetto, da `TOOLS/build_module.py`) · **Script/tool:** `TOOLS/`
**Funzioni mantenute:** foto · SMS · chiamate · Bluetooth · NFC · diagnostica remota · hotspot · XperiaParts. Nessun GApps.

> Unita': **MB decimali** (byte ÷ 1.000.000).

---

## 1. Processo di build (unico)
Il pacchetto si produce con un solo comando, uguale su entrambi gli OS: `bash TOOLS/build-rom.sh <zip-sorgente>` (macOS) oppure `TOOLS\build-rom.cmd <zip-sorgente>` (Windows). In sequenza: estrazione OTA → `brotli -d` + `sdat2img` → **debloat completo** (unica passata) → APK del manager KSU in `/system/etc/ksu/` + AlphaInventor + `build.prop` → FBE off in `fstab.lilac` → `e2fsck -fyD` → `resize2fs -M` → `img2simg`/`img2sdat`/`brotli` → staging + zip. Il boot non viene modificato.

## 2. Root — KernelSU-Next
**La ROM ha gia' il root perche' il driver KernelSU-Next e' compilato dentro il kernel della sorgente.** La variante `-KSU` di justinlin099 e' costruita integrando il driver nell'albero del kernel (`drivers/kernelsu/`), non caricandolo a runtime e non patchando il `boot.img`: verificato con `grep -a` sul kernel decompresso (simboli `drivers/kernelsu/{hook,infra,policy}/*.c`, `/data/adb/ksud`, tag `v3.2.0-legacy`, versione **33132**, hook via **Kprobes**). Il `boot.img` si flasha quindi **invariato**: non c'e' niente da patchare, e su un kernel non-GKI il driver non sarebbe comunque aggiungibile a un boot prebuilt — va integrato nei sorgenti e ricompilato.
Quello che manca al primo avvio non e' il root ma la **UI di gestione**: il Manager (app) che parla col driver e amministra l'allowlist per-app. La sua firma e' quella **ufficiale** KernelSU-Next (cert 998 B, sha256 `79e5901…` = default upstream), quindi nessun problema di autorizzazione.
Il Manager **non e' pre-installato**: l'APK sta in `/system/etc/ksu/` e va installato a mano al primo boot. Il driver cerca il manager solo in `/data/app` (`search_manager("/data/app", 2)`), quindi un manager in `/system/app` non viene mai riconosciuto — l'app segnala "i kernel non-GKI non sono supportati" — e con versionCode maggiore fa anche rollback dell'installazione utente al reboot. Versione **obbligatoria v3.2.0 (33129)**: la v3.3.0 pretende driver >= 33188.
⚠️ `ksud` non e' nel ramdisk del boot.img: il root per-app funziona, il **mount dei moduli KSU no**.

## 3. Componenti del pacchetto
| File | Dimensione | Ruolo |
|---|--:|---|
| `system.new.dat.br` | 698.598.190 B (~666 MB) | system debloatato (brotli), include `/system/etc/ksu/KernelSU_Next_v3.2.0_33129-release.apk` |
| `vendor.new.dat.br` | 160,7 MB | vendor invariato |
| `boot.img` | 18,6 MB | boot KernelSU invariato |
| **`.zip` totale** | **879.175.225 B (~838 MB)** | |

Non incluso: `recovery.img` stock (la ROM non lo re-flasha) e `twrp.img` (l'updater-script di questo pacchetto flasha solo system+vendor+boot; la TWRP va scritta a parte su FOTAKernel, dove resta permanente).

## 4. Dimensioni e risparmio
| Elemento | Sorgente | Appliance | Δ |
|---|--:|--:|--:|
| `system.new.dat.br` | 835,9 MB | 698,6 MB | −137,3 MB |
| `system.img` (raw ext4) | 5.242,9 MB | 1.686,3 MB | −3.556,6 MB |
| `vendor` | 160,7 MB | 160,7 MB | 0 |

Rimozione in-place (debugfs): **671 file + 220 directory** (~339 MB nel filesystem), poi `resize2fs -M` compatta l'immagine.

## 5. Cosa viene rimosso (insieme unico)
- **App (59)**: fotogallery/orologio/calendario/calcolatrice/registratore/lettore musicale (Gallery2, DeskClock, Etar, ExactCalculator, Camelot, Recorder, Twelve, Backgrounds, Glimpse, PhotoTable, LocalContactsBackup), stampa (PrintSpooler, PrintRecommendationService, BuiltInPrintService), backup/enterprise (Seedvault, LocalTransport, SharedStorageBackup, ManagedProvisioning, dpmserviceapp, BackupRestoreConfirmation), wallpaper/temi (LiveWallpapersPicker, WallpaperBackup, ThemePicker, ThemesStub, CustomizationSelector, Backgrounds), Jelly (browser), Contacts (UI), SetupWizard, EmergencyInfo/CellBroadcastLegacyApp, StorageManager, SettingsIntelligence, AccessibilityMenu, AudioFX, FlipFlap, QuickAccessWallet, AvatarPicker, DeviceAsWebcam, DynamicSystemInstallationService, CalendarProvider, CallLogBackup, Stk/SimAppDialog, BasicDreams, BluetoothMidiService, BookmarkProvider, EasterEgg, HTMLViewer, Updater, Profiles, embms, CertInstaller, CompanionDeviceManager, DownloadProviderUi, UserDictionaryProvider, E2eeContactKeysProvider, StatementService, ONS. VpnDialogs, rimosso fino alla v3, è ripristinato nella v4.
- **Overlay (temi/icone/font/trasparenze/cutout + RRO orfani)**: 24× IconPack, 7× IconShape, 5× DisplayCutoutEmulation, Font Lato/Rubik/NotoSerifSource, LineageBlackTheme, TransparentNavigationBar, NotesRoleEnabled, YoshinoSetupWizardOverlay, RRO delle app rimosse.
- **Font**: si mantengono 10 sans standard (Roboto-Regular, RobotoFlex-Regular, RobotoStatic-Regular, DroidSans, DroidSans-Bold, DroidSansMono, AndroidClock, NotoColorEmoji, NotoSansSymbols-Regular-Subsetted + Subsetted2); rimossi CJK/serif/script non-latini.
- **Audio**: un file per tipo (ringtone `Orion.ogg`, notifica `pixiedust.ogg`, sveglia `Alarm_Beep_01.ogg`); mantenuti gli effetti UI. **Nessuna bootanimation** (rimosse `bootanimation.zip` e `bootanimation-dark.zip`).
- **Orfani** permissions/sysconfig delle app rimosse.

## 6. Componenti mantenuti
Aperture + ApertureLensLauncher (foto) · messaging + MmsService + WAPPushManager (SMS/MMS) · Dialer + Telecom + TeleService + ims + ImsServiceEntitlement + CarrierConfig + imssettings + QtiTelephonyService + qcrilmsgtunnel (chiamate/VoLTE) · Bluetooth · NFC (Tag + SecureElement) · webview · LatinIME · TrebuchetQuickStep · DeviceDiagnostics + Shell/ADB · NetworkStack + CaptivePortalLogin (hotspot) · SystemUI · Settings · LineageParts · **XperiaParts** · provider essenziali (Contacts/Telephony/Download/ExternalStorage/MediaProviderLegacy) · PackageInstaller · SoundPicker · DocumentsUI · MtpService · **KernelSU-Next Manager**.

## 7. build.prop
```
ro.product.locale=en-US
persist.sys.usb.config=mtp,adb            # MTP default + ADB (diagnostica)
net.tethering.noprovisioning=true         # hotspot senza check operatore
ro.storage_manager.enabled=false          # StorageManager assente
ro.setupwizard.mode=DISABLED              # device provisioned, nessun wizard
ro.config.ringtone=Orion.ogg
ro.config.notification_sound=pixiedust.ogg
ro.config.alarm_alert=Alarm_Beep_01.ogg
```
Riscritto in-place preservando label SELinux (26 byte), mode 0600, uid/gid 0.

## 8. Animazioni disattivate
Modulo `appliance_tweaks-ksu.zip` (`service.sh`): a ogni boot imposta `window/transition/animator_animation_scale=0` e `device_provisioned=1`/`user_setup_complete=1`. Da installare una volta dal Manager KSU.

## 9. Non fattibili (limiti hardware/OTA)
- **Undervolt −5%**: msm8998 usa CPR (voltaggio adattivo in hardware); il kernel non espone sysfs di voltaggio → richiederebbe ricompilare il kernel.
- **Ripartizionamento system→userdata**: le partizioni sono fisse nel GPT (non incluso nell'OTA); `block_image_update` scrive dentro la partizione esistente. Richiede editare il GPT sul device (rischioso, azzera /data, richiede adiacenza system/userdata). `resize2fs -M` riduce solo il filesystem.

## 10. Flash
```
adb reboot recovery                 # verifica firma disattivata
adb sideload lineage-22.2-20260427-lilac-appliance-KSU-debloat.zip
# flasha: system(debloat) + vendor + boot(KSU) + TWRP su FOTAKernel ; /data azzerabile
# primo boot: lingua EN, nessun wizard. Root: apri "KernelSU Next" (pre-installata);
# installa appliance_tweaks-ksu.zip come modulo per disattivare le animazioni.
```
Verifica: `adb shell su -c id` (uid=0, via KSU) · `pm list packages | grep -iE "jelly|gallery|deskclock|setupwizard"` (vuoto).

## 11. Note operative
- Rigenerabile in un unico comando: `bash TOOLS/build-rom.sh <zip-sorgente>` / `TOOLS\build-rom.cmd <zip-sorgente>` (sorgente online: release justinlin099). Dettagli e caveat in `.claude/memory/`.
- Recovery: nella root del progetto c'e' `twrp-3.7.1_12-0-20250728-lilac.img` (base Android 12), verificata avviabile da FOTAKernel (`product:twrp_lilac`, shell root). Si integra nello zip con `--twrp <img>`. Non esistono OrangeFox/PitchBlack per lilac.
