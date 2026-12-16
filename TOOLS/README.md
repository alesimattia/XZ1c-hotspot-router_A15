# TOOLS: build della ROM appliance lilac

Produce, dalla LineageOS 23.2 (Android 16) per Xperia XZ1 Compact `lilac` nella variante KSU, uno zip flashabile da recovery con la ROM appliance-hotspot: debloat, root già attivo, servizi di autoconfigurazione, Tailscale nativo e, a richiesta, il gateway per telecamere IP. La stessa pipeline gira su macOS e su Windows.

## Cosa fa la ROM da sola al primo avvio

| Servizio (init, root, dominio su) | Cosa fa |
|---|---|
| `appliance` | provisioning senza procedura guidata; NTP, controllo di connettività e localizzazione senza Google; animazioni a zero; installa il manager KernelSU; adb root anche via TCP 5555 con firewall (porta raggiungibile solo da `lo`, `tailscale0` e hotspot); hotspot sempre acceso (banda 2,4 GHz, nessuno spegnimento automatico); dati mobili accesi; wakelock quando il telefono è in carica |
| `tailscaled` | Tailscale nativo in modalità TUN, subnet router per `192.168.69.0/24`, login con auth key da file o dall'URL aperto in Jelly; server SSH di Tailscale (`--ssh`, utente root da `/system/etc/passwd`): l'accesso lo decidono le regole `ssh` della policy del tailnet, senza chiavi nella ROM nè sul telefono |
| `imou-gw` (opzionale) | subnet fissa delle telecamere sull'hotspot, firewall delle telecamere, go2rtc per il live |

Configurazioni facoltative in `/data/adb/appliance/appliance.env`, `/data/adb/tailscale/tailscale.env` e `/data/adb/imou-gw/gateway.env`, create dai modelli al primo avvio e rilette quando cambiano. SSID e password dell'hotspot si impostano in Impostazioni: nessun segreto finisce nella ROM o nei file di configurazione.

## Root senza concessioni sullo schermo

Il driver KernelSU-Next è compilato nel kernel della sorgente. La build:
- aggiunge `kernelsu.allow_shell=1` alla riga di comando del `boot.img` (solo l'header cambia): `su` da `adb shell` funziona subito;
- deposita il manager KernelSU-Next in `/system/etc/ksu/`: il servizio `appliance` lo installa a ogni avvio se manca, perchè il driver riconosce il manager solo in `/data/app`;
- porta `ro.debuggable` a 1 e abilita il servizio `adbroot` di Lineage: `adb shell` è già root, anche via TCP.

## Entry point

```bash
# macOS
bash TOOLS/build-rom.sh <sorgente>
```
```bat
rem Windows
TOOLS\build-rom.cmd <sorgente>
```
`<sorgente>` è lo zip OTA della variante KSU o la sua cartella estratta. Esempio completo:
`TOOLS\build-rom.cmd lineage-23.2-20261206-r2-UNOFFICIAL-KSU-lilac -o lineage-23.2-20261206-r2-lilac-appliance-KSU-debloat-v5.zip --twrp twrp-3.7.1_12-0-20250728-lilac.img --work C:\tmp\tmp\work`

La ROM ha la cifratura di `/data` spenta: così la TWRP, che non decifra Android 16, legge e scrive `/data`.

| Opzione | Effetto |
|---|---|
| `-o <zip>` | nome dello zip prodotto |
| `--twrp <img>` | include `twrp.img` e lo flasha su FOTAKernel |
| `--fbe-variant` | solo diagnosi: produce anche `<nome>-fbe.zip` con la cifratura di serie |
| `--no-vendor-edit` | solo diagnosi: cifratura di serie anche nello zip principale |
| `--no-boot-patch` | `boot.img` invariato |
| `--no-imou-gw` | senza il gateway delle telecamere |
| `--repack-only` | ripacchettizza le `EXTRACTED/*.img` esistenti |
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
| `appliance_system.py` | il COSA di base: liste di debloat di system e vendor, manager KSU, servizio `appliance`, `build.prop`, FBE |
| `tailscale_system.py` | Tailscale nativo |
| `imou_gateway.py` | gateway delle telecamere |
| `boot_patch.py` | parametri aggiunti alla riga di comando del `boot.img` |
| `updater/update-binary` | installer dello zip, preso da LineageOS 22.2: quello della 23.2 si interrompe sotto TWRP, il cui kernel 4.4 non ha `MADV_WIPEONFORK`; `rom_build.py` lo mette al posto di quello della sorgente, con verifica sha256 |
| `appliance/`, `tailscale/`, `imou-gw/` | script e rc installati nella ROM |
| `tetherctl/` | `TetherCtl.java` (hotspot via TetheringManager: su Android 16 è la via che attiva sempre DHCP e NAT), `build_tetherctl.py`, `tetherctl.dex` |
| `licenses/` | testi di licenza dei componenti aggiunti, composti nella ROM in `/system/etc/appliance/THIRD_PARTY_NOTICES.txt` |
| helper OTA | `sdat2img.py`, `img2sdat.py`, `img2simg.py`, `common.py`, `blockimgdiff.py`, `sparse_img.py`, `rangelib.py`; ispezione boot `parse_bootimg.py`, `extract_ramdisk.py`, `cpio_extract.py` |

Differenze di piattaforma, tutte in `rom_toolchain.py`: percorsi dei binari, forma `/cygdrive/c/...` dei file locali per il debugfs Cygwin, verifica e correzione del bug di `write` di e2fsprogs 1.44.5.

## Dipendenze

- macOS: `brew install e2fsprogs brotli`, `python3`.
- Windows: Python 3, bundle e2fsprogs in `TOOLS/e2fsprogs/`, `brotli.exe` di Git for Windows (`mingw64\bin` o `ucrt64\bin`). Niente 7-Zip.
- Solo per ricompilare `tetherctl.dex`: JDK 11 o successivo e `d8.jar` di un Android SDK (`python TOOLS/tetherctl/build_tetherctl.py`).
- Windows: non lanciare la build da un drive `subst`.

## Componenti di terze parti

| Componente | Versione | Licenza | Sorgente |
|---|---|---|---|
| Tailscale (`tailscaled`, `tailscale`) | 1.106.5 | BSD-3-Clause | https://github.com/tailscale/tailscale |
| go2rtc | 1.10.0 | MIT | https://github.com/AlexxIT/go2rtc |
| curl statico (musl) con OpenSSL, libssh2, nghttp2, nghttp3, zlib, zstd, brotli, c-ares, libpsl, libidn2 | 8.24.0 | curl e licenze delle librerie | https://github.com/stunnel/static-curl |
| Manager KernelSU-Next | 3.4.2 | GPL-3.0 | https://github.com/KernelSU-Next/KernelSU-Next |
| `update-binary` (updater della recovery, solo nello zip) | LineageOS 22.2 lilac 20260427 | Apache-2.0 | https://github.com/Sunplex07/lineageos-lilac-releases |

Il manager KernelSU-Next è committato in `TOOLS` (`KernelSU_Next_v3.4.2_33355-release.apk`), l'`update-binary` in `TOOLS/updater/`; gli altri binari si scaricano dalle fonti ufficiali. Tutti si accettano solo con lo sha256 atteso (URL e hash nei moduli Python); i testi delle licenze sono in `TOOLS/licenses/`.
