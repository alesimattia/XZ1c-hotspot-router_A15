---
name: project-appliance-v2-findings
description: Lezioni delle build appliance lilac: cause di telefono offline (limite di carica che stacca l'USB, crash fermi in recovery, dati bloccati), pacchetti che non si possono togliere o disattivare, funzioni orfane da togliere con le app, provisioning, bootanimation, log spenti
metadata:
  type: project
---

Fatti verificati sul telefono o letti nei binari della sorgente. Sorgente in [[reference-rom-lilac-ksu]], toolchain in [[reference-toolchain-debloat]].

- **Provisioning**: senza procedura guidata nessuno imposta `device_provisioned` e `user_setup_complete`; Impostazioni si chiude con "Device is not provisioned" e SystemUI limita la tendina. Con i due flag a 1 tutto si apre. La ROM toglie la procedura guidata e i flag li imposta il servizio `appliance`, che può farlo perchè gira come servizio init.
- **Bootanimation**: togliere `bootanimation.zip` non basta, SurfaceFlinger mostra il fallback "android" lampeggiante; serve `debug.sf.nobootanimation=1`.
- **Trust** non è un'app isolabile: sta dentro `org.lineageos.lineageparts`; togliere Trust significa togliere LineageParts, che resta.
- **Limite di carica di Android**: a limite raggiunto l'HAL scrive `charging_enabled=0`, che nel driver `smblib` sospende l'ingresso USB: `usb/online` va a 0 con il cavo collegato, Android si vede a batteria. Un wakelock legato allo stato "in carica" si rilascia e il telefono si sospende (l'hotspot acceso non lo impedisce, `gEnableSapSuspend`=1). Si legge `usb/present` e si usa il limite Sony `lrc_socmax`/`lrc_socmin`/`lrc_enable`, che vota `CHG_DISABLE` e lascia attivo l'USB.
- **Crash fermi in recovery**: `androidboot.init_fatal_reboot_target=recovery` e `msm_poweroff.panic_to_recovery=1` lasciano il telefono in TWRP. In `do_msm_restart` un argomento sconosciuto dà il riavvio normale; dopo un panic il kernel scrive `0xC0DEDEAD` (motivo `0x40`): l'esito dipende dal bootloader Sony.
- **Dati bloccati**: `captive_portal_mode 0` fa rispondere sempre "rete valida" a `NetworkMonitor`, quindi `DataStallRecoveryManager` non parte mai.
- **Pacchetti obbligatori**: `com.android.sdksandbox` tolto o disattivato = eccezione in `PackageManagerService` e blocco all'avvio. `libclang_rt.ubsan_standalone` serve a `libinput`; `app_process32` lo controlla `libvintf`; `init-perfetto.rc` contiene limiti di sicurezza del kernel.
- **Funzioni orfane**: togliere un'app non toglie la funzione dichiarata in `/vendor/etc/permissions/handheld_core_hardware.xml`. Con `android.software.print` dichiarata e senza PrintSpooler, Impostazioni resta bloccata in Preferenze di connessione (la pagina con Bluetooth) in attesa del servizio di stampa (letto nel codice, non in un log del telefono).
- **LiveDisplay**: la feature `org.lineageos.livedisplay` non si toglie. Senza, `LiveDisplayManager.getConfig()` è nullo e `LiveDisplaySettings`, `ColorProfileFragment` e `PictureAdjustment` di LineageParts lo usano senza controllo, con le voci ancora visibili in Impostazioni (crash). Si tolgono solo i demoni vendor con i frammenti VINTF: `LineageHardwareManager` usa `waitForDeclaredService`, che senza dichiarazione restituisce nullo.
- **Torcia con fotocamera guasta**: il riquadro usa `CameraManager.setTorchMode`; con zero fotocamere non è disponibile. In SystemUI `mTorchCallback.onTorchModeChanged(String, boolean)` ha la stessa firma, aggiorna i riquadri e scrive `Settings.Secure flashlight_enabled`: la ROM chiama quello e `torch.sh` porta il valore sul LED. Il riquadro attivo nella 24.0 è `FlashlightTileWithLevel`, che legge la fotocamera: si ripiega su `FlashlightTile`.
- **`inotifyd` di toybox**: `y` = file entrato nella cartella (`IN_MOVED_TO`), `m` = file uscito; l'aiuto in linea li scambia. Le impostazioni si salvano per rinomina, quindi serve `y`.
- **CNE serve al VoLTE** (`imsdatadaemon`). La sessione di un add-on Sony a 32 bit richiede lo zygote a 32 bit (ArtFilterCamera, SoundPhotoCamera).
- **Log spenti**: `persist.log.tag=Settings` con `persist.logd.size=65536` e `persist.log.tag.snet_event_log=I` sono il "Buffer del logger: Off" delle Opzioni sviluppatore (il valore inizia per `S` = silent) e la toolchain non li imposta. Ripristino senza riavvio: `setprop persist.log.tag ""; setprop persist.logd.size 1048576; logcat -b all -G 1M`. `log.tag` (non persistente) non scavalca il silenzio.
- Fingerprint del vendor `Sony/G8441/G8441:9/...` (base Android 9 di Sony), `verifiedbootstate=orange` con bootloader sbloccato.
