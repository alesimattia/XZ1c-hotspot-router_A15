# TOOLS: build della ROM appliance lilac

Produce, dalla LineageOS 24.0 (Android 17) per Xperia XZ1 Compact `lilac`, uno zip flashabile da recovery con la ROM appliance-hotspot: componenti superflui tolti, root già attivo, servizi di autoconfigurazione, Tailscale nativo e, a richiesta, il gateway per telecamere IP. La stessa pipeline gira su macOS e su Windows.

## Cosa fa la ROM da sola al primo avvio

| Servizio (init, root, dominio di KernelSU) | Cosa fa |
|---|---|
| `appliance` | provisioning senza procedura guidata; NTP senza Google, controllo di connettività verso Cloudflare; aggiornamenti automatici del sistema spenti; animazioni a zero; KernelSU e root di adb, anche via TCP 5555 con firewall (porta raggiungibile solo da `lo`, `tailscale0` e hotspot); hotspot sempre acceso (banda 2,4 GHz, nessuno spegnimento automatico); dati mobili accesi e recuperati se smettono di passare traffico; telefono sveglio finchè il cavo è collegato; limite di carica; spazio dati extra; traccia dei guasti |
| `appliance-torch` | torcia senza fotocamera: porta sul LED lo stato scelto dal riquadro Torcia o dal comando `torch on`, `torch off`, e la spegne dopo 15 minuti |
| `tailscaled` | Tailscale nativo in modalità TUN, subnet router per `192.168.69.0/24`, login con auth key da file o dall'URL aperto in Jelly; server SSH di Tailscale (`--ssh`, utente root da `/system/etc/passwd`): l'accesso lo decidono le regole `ssh` della policy del tailnet, senza chiavi nella ROM nè sul telefono; il demone riparte se perde il contatto con il control plane mentre internet funziona |
| `imou-gw` (opzionale) | subnet fissa delle telecamere sull'hotspot, firewall delle telecamere, go2rtc per il live |

Configurazioni facoltative in `/data/adb/appliance/appliance.env`, `/data/adb/tailscale/tailscale.env` e `/data/adb/imou-gw/gateway.env`, create dai modelli al primo avvio e rilette quando cambiano. SSID e password dell'hotspot si impostano in Impostazioni: nessun segreto finisce nella ROM o nei file di configurazione.

## Continuità di servizio

- **Rete mobile bloccata**: se risulta attiva ma non passa traffico, dopo circa 20 secondi si riagganciano i dati, dopo un minuto si rifà la registrazione del modem con l'hotspot acceso, dopo 10 minuti si riavvia il telefono, al massimo una volta ogni 6 ore. `NETWORK_RECOVERY=0` lo disattiva.
- **Crash**: i parametri del kernel portano sempre al riavvio normale, mai a una recovery in attesa; il sistema non chiede il ripristino di fabbrica dopo crash ripetuti.
- **Temperatura**: l'hotspot si spegne a 65 °C (57 nella sorgente). Restano invariati la riduzione del modem da 56,6 °C e gli spegnimenti del telefono a 73 °C sulla scheda e a 67 °C sulla batteria.
- **Limite di carica**: si imposta in Impostazioni, Batteria, da 40% in su. Il servizio lo porta nel limite nativo Sony, che ferma la batteria e lascia il telefono alimentato dal cavo; quello di Android stacca l'USB.
- **Traccia dei guasti**: in `/data/adb/appliance/log` i log dell'avvio in corso, lo stato ogni 5 minuti e i log degli ultimi 5 avvii con il motivo del riavvio.

## Torcia

Il LED è pilotato da un driver del kernel separato dalla fotocamera, ma la torcia di Android passa dal servizio fotocamera e senza una fotocamera funzionante non si accende. La ROM collega il riquadro Torcia e la scorciatoia della schermata di blocco direttamente al LED, 200 mA per LED. `TORCH_OFF_SECONDS` in `appliance.env` cambia lo spegnimento automatico (0 = mai): dopo che è scattato, il riquadro resta acceso fino al tocco successivo. La torcia dal tasto di accensione e quella delle altre app usano ancora la fotocamera.

## Indirizzo del progetto

L'indirizzo di questo repository compare in Impostazioni, Info sullo smartphone, Numero build: tenendo premuto si copia.

## Lingue

Le app di sistema contengono solo italiano e inglese; con un'altra lingua i testi compaiono in inglese.

## Spazio dati extra

La ROM occupa meno di metà della partizione system. Dal punto 2200 MiB in poi il servizio crea un filesystem e lo monta come cartella `Extra` della memoria interna, circa 2,9 GB. Resta dopo gli aggiornamenti di questa ROM; si perde installandone un'altra o ripristinando un'immagine di system, quindi non deve contenere copie uniche. La build si ferma se `system.img` supera quel punto. `EXTRA_SPACE=0` lo disattiva.

## Root senza concessioni sullo schermo

Il driver KernelSU è compilato nel kernel della sorgente. La build:
- aggiunge `kernelsu.allow_shell=1` alla riga di comando del `boot.img`: `su` da `adb shell` funziona subito;
- deposita in `/system/etc/ksu/` il manager KernelSU, `ksud` e la libreria per il root di adb. Al primo avvio il servizio `appliance` installa il manager in `/data/app`, dove il driver lo riconosce, e attiva la funzione `adb_root`: `adb shell` è root anche via TCP. L'`adbd` delle build `user` da solo lo rifiuta.

Il manager deve essere KernelSU ufficiale: il kernel della 24.0 non accetta la firma di KernelSU-Next.

## OpenSSH

La LineageOS 24.0 include OpenSSH, ma `sshd` non carica le chiavi host e rifiuta ogni connessione. La ROM sostituisce `libssh.so` e `sshd` con gli stessi sorgenti ricompilati con due correzioni (`openssh/build_openssh.py`). Non lo configura, non lo avvia e non contiene chiavi: `authorized_keys` e avvio (`start-ssh`) restano all'utente.

## Entry point

```bash
# macOS
bash TOOLS/build-rom.sh <sorgente>
```
```bat
rem Windows
TOOLS\build-rom.cmd <sorgente>
```
`<sorgente>` è lo zip OTA o la sua cartella estratta. Esempio completo:
`bash TOOLS/build-rom.sh lineage-24.0-20261223-r2-UNOFFICIAL-lilac-mirvora.zip --boot lineage-24.0-20261223-r2-boot-vanilla-lilac.img -o lineage-24.0-20261223-r2-lilac-appliance-KSU-debloat-v6.zip --work <cartella esterna>`

La sorgente spacchettata, con le immagini originali `system.img` e `vendor.img`, resta in `EXTRACTED/<nome della sorgente>/`; le modifiche si fanno su copie in `EXTRACTED/`.

La ROM ha la cifratura di `/data` spenta: così la TWRP, che non decifra Android 17, legge e scrive `/data`.

| Opzione | Effetto |
|---|---|
| `-o <zip>` | nome dello zip prodotto |
| `--boot <img>` | `boot.img` al posto di quello della sorgente; la build si ferma se la versione del kernel è diversa |
| `--twrp <img>` | TWRP al posto di `twrp-3.7.1_12-0-20250728-lilac.img`, che lo zip scrive sempre su FOTAKernel come unica recovery |
| `--fbe-variant` | solo diagnosi: produce anche `<nome>-fbe.zip` con la cifratura di serie |
| `--no-vendor-edit` | solo diagnosi: cifratura di serie anche nello zip principale |
| `--no-boot-patch` | `boot.img` senza i parametri del kernel aggiunti |
| `--keep-32bit` | solo diagnosi: lascia lo zygote a 32 bit |
| `--no-imou-gw` | senza il gateway delle telecamere |
| `--repack-only` | ripacchettizza le copie modificate `EXTRACTED/{system,vendor}.img` esistenti |
| `--dry-run` | enumera le modifiche senza toccare nulla |
| `--work <dir>` | cartella di lavoro (servono circa 10 GB) |

Lo zip non è firmato: si flasha da TWRP con Format Data (obbligatorio venendo da un'altra ROM) e `adb sideload`.

## Struttura

| File | Ruolo |
|---|---|
| `build-rom.sh` / `build-rom.cmd` | entry point, verificano le dipendenze e delegano |
| `rom_build.py` | orchestrazione: sorgente, brotli e sdat2img, modifiche, fsck e shrink, img2simg e img2sdat, boot, staging, zip |
| `rom_toolchain.py` | il COME: binari per piattaforma e primitive debugfs (scrittura con verifica, label SELinux, cartelle, rimozioni) |
| `rom_assets.py` | binari di terzi accettati solo con lo sha256 atteso: il manager KernelSU committato in `TOOLS`, gli altri scaricati in `EXTRACTED/assets` |
| `appliance_system.py` | il COSA di base: liste di debloat di system e vendor, KernelSU, servizio `appliance`, `build.prop`, solo 64 bit, FBE |
| `image_patches.py` | modifiche al contenuto di binari e APK: limite di carica da 40%, WebView a 64 bit, dizionari, sfondo, torcia di SystemUI senza fotocamera, lingue, HAL di carica, torcia a 200 mA, limite termico dell'hotspot |
| `resource_table.py` | riduzione di una tabella `resources.arsc` ad alcune lingue, senza cambiare gli ID delle risorse |
| `openssh_system.py`, `openssh/` | OpenSSH riparato: script di ricompilazione e binari |
| `tailscale_system.py` | Tailscale nativo |
| `imou_gateway.py` | gateway delle telecamere |
| `boot_patch.py` | parametri aggiunti alla riga di comando del `boot.img` e controllo della versione del kernel |
| `updater/update-binary` | installer dello zip, preso da LineageOS 22.2: quello delle versioni con Android 16 o successivo si interrompe sotto TWRP, il cui kernel 4.4 non ha `MADV_WIPEONFORK`; `rom_build.py` lo mette al posto di quello della sorgente, con verifica sha256 |
| `appliance/`, `tailscale/`, `imou-gw/` | script e rc installati nella ROM |
| `tetherctl/` | `TetherCtl.java` (hotspot via TetheringManager: da Android 16 è la via che attiva sempre DHCP e NAT), `build_tetherctl.py`, `tetherctl.dex` |
| `licenses/` | testi di licenza dei componenti aggiunti, composti nella ROM in `/system/etc/appliance/THIRD_PARTY_NOTICES.txt` |
| helper OTA | `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`; ispezione boot `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py` |

Differenze di piattaforma, tutte in `rom_toolchain.py`: percorsi dei binari e forma `/cygdrive/c/...` dei file locali per il debugfs Cygwin.

## Dipendenze

- macOS: `brew install e2fsprogs brotli`, `python3`.
- Windows: Python 3, bundle e2fsprogs in `TOOLS/e2fsprogs/`, `brotli.exe` di Git for Windows (`mingw64\bin` o `ucrt64\bin`). Niente 7-Zip.
- Solo per ricompilare `tetherctl.dex`: JDK 11 o successivo e `d8.jar` di un Android SDK (`python TOOLS/tetherctl/build_tetherctl.py`).
- Solo per ricompilare OpenSSH: NDK r28 o successivo e la `system.img` della sorgente (`python3 TOOLS/openssh/build_openssh.py`).
- Windows: non lanciare la build da un drive `subst`.

## Componenti di terze parti

| Componente | Versione | Licenza | Sorgente |
|---|---|---|---|
| Tailscale (`tailscaled`, `tailscale`) | 1.106.6 | BSD-3-Clause | https://github.com/tailscale/tailscale |
| go2rtc | 1.10.0 | MIT | https://github.com/AlexxIT/go2rtc |
| Manager KernelSU con `ksud` | 3.3.2-9 (32776) | GPL-3.0 | https://github.com/tiann/KernelSU/tree/dc48a9d7 |
| OpenSSH (`libssh.so`, `sshd`) | 9.0p1 | BSD e simili | https://github.com/LineageOS/android_external_openssh |
| `update-binary` (updater della recovery, solo nello zip) | LineageOS 22.2 lilac 20260427 | Apache-2.0 | https://github.com/Sunplex07/lineageos-lilac-releases |

Il manager KernelSU è committato in `TOOLS` (`KernelSU_v3.3.2-9-gdc48a9d7_32776-release.apk`), OpenSSH in `TOOLS/openssh/`, l'`update-binary` in `TOOLS/updater/`; gli altri binari si scaricano dalle fonti ufficiali. Tutti si accettano solo con lo sha256 atteso (URL e hash nei moduli Python); i testi delle licenze sono in `TOOLS/licenses/`.
