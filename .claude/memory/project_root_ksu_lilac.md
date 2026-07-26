---
name: project-root-ksu-lilac
description: Root KernelSU-Next su lilac — perche' il manager diceva "kernel non-GKI non supportati" e la coppia driver/manager corretta (v3.2.0), verificato sul device 26/07/26
metadata:
  type: project
---

Root della ROM appliance lilac. Diagnosi + fix **verificati sul device reale** (adb + screencap + TWRP) il 26/07/26. Supera i caveat sul manager in [[reference-rom-lilac-ksu]] e la ricetta "manager come system app" in [[reference-toolchain-debloat]].

## Driver nel kernel: c'e' ed e' sano
- `boot.img` justinlin099 (20260427 **e** 20260510) = kernel `4.4.302-JustinLin099`, driver **KernelSU-Next branch `dev`** copiato in `drivers/kernelsu/` → path nei simboli: `drivers/kernelsu/{hook/setuid_hook.c,infra/file_wrapper.c,policy/allowlist.c,policy/feature.c}` (layout `hook/ infra/ policy/` = branch dev, non il vecchio flat).
- Interfaccia **ioctl/supercall** (non piu' solo prctl): `KernelSU IOCTL Commands`, `get_hook_mode`, `get_version_tag`, `get_wrapper_fd`, fd installato via kprobe su `sys_reboot` con magic. Hook mode = **Kprobes**.
- Versione driver = **33132**, tag **v3.2.0-legacy**.

## Causa vera del messaggio "I kernel non-GKI non sono supportati. Integra il driver legacy"
`kernel/manager/throne_tracker.c` → `search_manager("/data/app", 2, &uid_list)`: il driver cerca il manager **SOLO in /data/app**. Manager pre-installato in `/system/app` = mai "incoronato" → l'app legge versione 0 → non essendo GKI non puo' proporre l'LKM → stampa quel messaggio. **Non** e' un problema di kernel ne' di firma. `adb install -r` dello stesso APK → subito "In esecuzione / BUILT-IN (LEGACY)".

## Aggravante: rollback al reboot
APK di sistema con versionCode piu' alto ri-vince sempre sull'installazione utente:
`W PackageManager: System package updated; com.rifsxd.ksunext; 33129 --> 33214; /data/app/... --> /system/app/KernelSUNext`
→ preinstallare il manager in `/system/app` non e' inutile, **impedisce attivamente** il root. Fix: APK in `/system/etc/ksu/` (0644, uid/gid 0, `u:object_r:system_file:s0`) + installazione manuale al primo boot dal file manager.

## Pinning versione manager (OBBLIGATORIO)
- driver 33132 ⇒ manager **v3.2.0 (33129)** = `KernelSU_Next_v3.2.0_33129-release.apk` in `TOOLS/`. Stato sano: nessun banner, Kprobes, feature toggle (Compatibilita' SU / Kernel umount / Spoofing AVC) leggibili+scrivibili = ioctl manager-only ⇒ root autenticato.
- manager **v3.3.0 (33214) NON usabile**: pretende driver ≥ 33188 e ha uapi 2 contro uapi 0 del driver ("Mancata corrispondenza tra la versione uapi del manager (2) e la versione uapi del driver (0)").

## Firma manager: OK, ma attenzione al parsing
- cert v2 dell'APK ufficiale = **998 byte (0x3e6)**, sha256 `79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7`, subject `O=KernelSU-Next, CN=Rifat Azad`. Identico a `KSU_NEXT_MANAGER_SIZE`/`KSU_NEXT_MANAGER_HASH` di default in `kernel/Kbuild` upstream (usati come `EXPECTED_MANAGER_SIZE/HASH` in `kernel/manager/apk_sign.c`).
- ⚠️ Per estrarre il cert seguire la sequenza di u32 del blocco `0x7109871a` come fa `check_block()`: `[signer-seq len][signer len][signed-data len][digests-seq len + skip][certificates len][certificate len][cert]`. Un parsing "annidato" ingenuo restituisce **309 byte** e un hash diverso ⇒ falso mismatch di firma (errore commesso e corretto).
- Le release KSU-Next hanno hash diversi per versione ⇒ non usarli per dedurre la versione: usare `Kbuild`.

## /system saturo dopo resize2fs -M
`system.img` v2 = 414630 blocchi da 4 KB, **free blocks 1730 (~7 MB)** ⇒ da TWRP il push di un APK da 10 MB fallisce con `No space left on device`. `df -h` in TWRP **mente** (mostra 21M): fidarsi di `tune2fs -l | grep "Free blocks"`. Nel rebuild non serve far crescere l'immagine: cancellare prima `/system/app/KernelSUNext` (14 MB) e scrivere dopo, nello stesso batch debugfs.

## ksud assente
Il ramdisk del boot.img non contiene `ksud` (solo `init` + `second_stage_resources`) e il manager non offre un flusso per installarlo (la voce "Installa" e' solo boot-patch LKM per GKI) ⇒ home mostra `Sistema di montaggio: Meta | Non installato`: **root per-app OK, mount dei moduli KSU no**. Impatta solo `appliance_tweaks-ksu.zip`.

## Nessun kernel piu' recente per lilac
`boot.img` della build 20260510 (scaricato via HTTP range dallo zip: EOCD → central directory → inflate della sola entry) ha **stesso** kernel `4.4.302-JustinLin099` e **stesso** driver `v3.2.0-legacy` della 20260427, ed e' una variante **DCM** marcata "only for nfc testing". msm8998 resta sulla linea 4.4 ⇒ il kernel in uso e' il piu' aggiornato esistente. Alternativa scartata dall'utente: ricompilare da `justinlin099/android_kernel_sony_msm8998` (branch `lineage-22.2`) + KSU-Next dev per salire a driver ≥ 33214.

## Artefatti
- La v3 e' stata prodotta con una chirurgia incrementale su `EXTRACTED/system.img` (rm del system-app, APK in /system/etc/ksu, e2fsck -fyD, resize2fs -M, img2simg→img2sdat v4→brotli, zip), perche' la sorgente OTA pristina non era piu' su disco. Lo script one-shot e' stato poi ritirato: la stessa cosa si fa con `rom_build.py --repack-only`, e per una build da zero il fix e' dentro `appliance_system.py` (vedi [[reference-toolchain-debloat]]).
- Output: `lineage-22.2-20260427-lilac-appliance-KSU-debloat-v3.zip` (879.175.225 B), system.img 1.686.315.008 B.
- TWRP su FOTAKernel **avviabile** (`product:twrp_lilac`, shell root, `/system_root` = `/dev/block/sda65`) ⇒ via per rimuovere file da /system senza reflash.
