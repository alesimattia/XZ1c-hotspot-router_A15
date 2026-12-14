---
name: project-appliance-v2-findings
description: Lezioni accertate sul telefono dalle build appliance: provisioning senza procedura guidata, fallback della bootanimation, Trust dentro LineageParts, prompt di adb root
metadata:
  type: project
---

Fatti verificati sul telefono con adb e logcat, validi per la ROM appliance. Sorgente in [[reference-rom-lilac-ksu]], toolchain in [[reference-toolchain-debloat]].

- **Provisioning**: senza procedura guidata nessuno imposta `device_provisioned` e `user_setup_complete`; Impostazioni si chiude con "Device is not provisioned" e SystemUI limita la tendina. Con i due flag a 1 tutto si apre. La ROM toglie la procedura guidata e i flag li imposta il servizio `appliance` (dominio su), che può farlo perchè gira come servizio init.
- **Bootanimation**: togliere `bootanimation.zip` non basta, SurfaceFlinger mostra il fallback "android" lampeggiante; serve `debug.sf.nobootanimation=1` (la stringa è presente anche nel SurfaceFlinger della 23.2).
- **Trust** non è un'app isolabile: sta dentro `org.lineageos.lineageparts`; togliere Trust significa togliere LineageParts, che resta.
- **Prompt di adb root**: "ADB Root access is disabled by system setting - enable in Settings -> System -> Developer options" viene dal servizio `adbroot` spento, non dal debug disabilitato: vedi [[project-root-ksu-lilac]].
- **Log spenti**: `persist.log.tag=Settings` con `persist.logd.size=65536` e `persist.log.tag.snet_event_log=I` sono il "Buffer del logger: Off" delle Opzioni sviluppatore (il valore inizia per `S` = silent) e la toolchain non li imposta. Ripristino senza riavvio: `setprop persist.log.tag ""; setprop persist.logd.size 1048576; logcat -b all -G 1M`. `log.tag` (non persistente) non scavalca il silenzio.
- Fingerprint del vendor `Sony/G8441/G8441:9/...` (base Android 9 di Sony), `verifiedbootstate=orange` con bootloader sbloccato.
