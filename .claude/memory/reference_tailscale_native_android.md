---
name: reference-tailscale-native-android
description: Tailscale nativo (tailscaled Linux) come servizio init root su Android 16: cosa serve al binario Linux, regola 5100 per la tabella main vuota, /dev/net/tun, nodivert e agganci netfilter, CGNAT, DNS, certificati, login con Jelly, Tailscale SSH
metadata:
  type: reference
---

La ROM include i binari Linux ufficiali `tailscaled` e `tailscale` (statici arm64) e li avvia come servizio init root nel dominio di KernelSU (`tailscaled.rc`, script `tailscaled.sh`), senza app e senza VPN di Android. Toolchain in [[reference-toolchain-debloat]].

## Cosa manca al binario Linux su Android (fatti dal sorgente al tag della versione inclusa)
- **Tabella main vuota**: tailscaled marca i propri socket con `SO_MARK 0x80000` e le sue regole (5210 main, 5230 default, 5250 unreachable, 5270 tabella 52) mandano quel traffico alla tabella main, che su Android non ha default route: senza correzione resta irraggiungibile. Lo script aggiunge `pref 5100 fwmark 0x80000/0xff0000 lookup <tabella>` con la tabella letta da `ip route get` (rete di default), per IPv4 e IPv6. La priorità sta fuori dalla fascia 5200-5299, l'unica che tailscaled sorveglia.
- **Marche di netd**: permesso nei bit 18-19 con valori 0, 1, 3; `0x80000/0xff0000` non è mai prodotto da netd, quindi le regole marcate toccano solo tailscaled. Le regole di netd partono da 10000: la 5270 di Tailscale le precede e manda verso `tailscale0` anche il traffico delle app diretto ai nodi.
- **Device TUN**: wireguard-go apre solo `/dev/net/tun`, Android crea `/dev/tun`: lo script crea il collegamento. Tailscale porta su il device da sè; i ripieghi per multiqueue e offload UDP coprono il kernel 4.4.
- **Netfilter**: nf_tables assente, quindi `TS_DEBUG_FIREWALL_MODE=iptables`. Con `--netfilter-mode=nodivert` tailscaled crea `ts-forward` (marca 0x40000 e accetta il traffico da e verso `tailscale0`) e `ts-postrouting` (MASQUERADE delle subnet) senza agganci nè connmark; lo script aggancia `ts-forward` in testa a FORWARD (v4 e v6) e `ts-postrouting` in testa a POSTROUTING e li ripristina se netd li cancella. FORWARD di Android finisce in `tetherctl_FORWARD` con DROP: senza aggancio il subnet router non inoltra.
- **CGNAT**: in modalità `on` tailscaled mette in `ts-input` (agganciata a INPUT) uno scarto dei pacchetti con sorgente 100.64.0.0/10 non arrivati da `tailscale0`, che colpirebbe le reti mobili in CGNAT; con `nodivert` non è agganciata. In alternativa esiste l'attributo di nodo `disable-linux-cgnat-drop-rule` della policy.
- **Inoltro IP**: tailscaled lo attiva da sè solo su gokrazy; su Android lo tiene a 1 il tethering e lo script lo forza quando pubblica route.
- **DNS e certificati**: i binari statici Go e musl leggono `/etc/resolv.conf`, che Android non ha: la ROM aggiunge `/system/etc/resolv.conf` con resolver pubblici. Go non conosce `/system/etc/security/cacerts`: lo script esporta `SSL_CERT_DIR`; tailscaled ha comunque le radici LetsEncrypt incorporate. Servono anche `HOME` e `TMPDIR` (non esiste `/tmp`).
- **MagicDNS** non arriva al resolver di Android: le app usano gli IP 100.x, gli script `tailscale ip <nodo>`.

## Verificato su emulatore Android 16 QPR2 (build userdebug, dominio `u:r:su:s0`)
- Avvio da init in `u:r:su:s0`, regola 5100 che segue il cambio di rete di default, control plane raggiunto, `AuthURL` aperto in Jelly, login, `tailscale set` applicato.
- `nodivert`: catene create da tailscaled, agganci dello script in testa a FORWARD (v4 e v6) e POSTROUTING, prima delle catene di netd.
- Subnet router: da un nodo del tailnet ping e TCP verso un host dietro `192.168.69.1` (namespace con veth) funzionano; in conntrack le risposte tornano a `192.168.69.1`, cioè lo SNAT di `ts-postrouting` è attivo.
- Uid root e shell raggiungono i nodi 100.x; un'app li raggiunge quando è in primo piano. In background Android 16 restituisce EPERM a qualunque traffico dell'app, anche verso internet: è la restrizione di rete per le app in background, non Tailscale.
- Dopo un riavvio tornano senza interventi stato del nodo, regola, agganci e hotspot.

## Servizio della ROM
- Stato del nodo e configurazione in `/data/adb/tailscale` (`tailscale.env`, ricaricato quando cambia); CLI `/system/bin/tailscale` con il socket del demone, da root.
- Default: `--hostname=xz1c-gateway --advertise-routes=192.168.69.0/24 --accept-dns=false --accept-routes=false --snat-subnet-routes=true --netfilter-mode=nodivert`, `--no-logs-no-support` per non consumare traffico in log.
- Login: con `authkey` in file usa `--auth-key=file:`, altrimenti lancia `tailscale up` e apre l'`AuthURL` (dallo stato del nodo) in Jelly dopo la configurazione iniziale. Jelly toglie `; wv` e `Version/4.0` dallo user agent e ha la modalità desktop.
- `BackendState` resta `Running` anche a nodo scollegato: conta `Self.Online`. `check_health` riavvia il demone dopo `TS_HEALTH_SECONDS` senza contatto con internet funzionante.
- Lo stato si legge con `curl --max-time 10 --unix-socket <sock> 'http://local-tailscaled.sock/localapi/v0/status?peers=false'`: stesso JSON di `tailscale status --json --peers=false` (confrontato campo per campo con il demone vero), senza lanciare ogni 10 s il programma da 32 MB. Tempo massimo obbligatorio: con il demone bloccato non risponde nessuno.
- `TS_TUN=auto`: se in TUN il control plane resta irraggiungibile con la rete presente, riparte in `userspace-networking` (con proxy SOCKS5 e HTTP per le app) fino al riavvio successivo.
- Dopo il login restano passi fuori dal telefono: etichetta e scadenza della chiave nel pannello, approvazione della route (o `autoApprovers`), `--accept-routes` sui client che devono raggiungere la subnet.

## Tailscale SSH
- `TS_EXTRA_ARGS=--ssh` nel modello: server SSH di tailscaled sulla 22 del solo IP Tailscale, intercettata da tailscaled (nessun socket sulle altre interfacce, nessuna regola firewall). Nessuna chiave nella ROM nè sul telefono: l'accesso lo decide una regola `ssh` della policy del tailnet (per un nodo con tag serve una regola `accept` o `check` con quel tag in `dst`), altrimenti `tailnet policy does not permit you to SSH to this node`.
- tailscaled è Go statico: cerca l'utente in `/etc/passwd` e `/etc/group`, che LineageOS ha vuoti (label `system_passwd_file` e `system_group_file`; bionic non li usa). `tailscale_system.py` li sostituisce con `root:x:0:0:root:/:/system/bin/sh` e `root:x:0:` conservando modo e label, solo se nella sorgente sono vuoti (prova con debugfs su un'immagine sintetica: contenuto, 0644, label ed e2fsck corretti).
- Su un telefono con una ROM che li ha vuoti si può fare un ponte senza reinstallare: script in `/data/adb/post-fs-data.d/` (eseguito da KernelSU a ogni avvio) che scrive i due file in `/data` e li monta in bind sopra quelli di sistema; shell adb, servizi init e tailscaled condividono lo stesso mount namespace.
- Verificato sul telefono: sessione `uid=0` nel dominio `su`, output in streaming, `getprop`, `settings`, `dumpsys`, `pm`, `cmd` funzionanti. L'ambiente non è quello di init: `PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin` (`/bin` è `/system/bin`), `HOME=/`, niente `BOOTCLASSPATH`: gli strumenti avviati con `app_process` vogliono adb. L'avviso `ssh-unavailable-selinux-enabled` nel log è generico e qui non blocca.
- OpenSSH della LineageOS è un'altra cosa: riparato dalla ROM ma non configurato ([[reference-toolchain-debloat]]).
