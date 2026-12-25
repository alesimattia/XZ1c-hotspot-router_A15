# Obiettivo
- questo progetto contiene la toolchain che produce, dalla build .zip di LineageOS per smartphone sony xz1 compact codename lilac, una ROM appliance flashabile da recovery; la sorgente attuale è LineageOS 24.0 (android 17) con kernel KernelSU
- l'obiettivo è quello di fare un debloat del sistema operativo rendendolo leggero anche eliminando funzionalità di base del sistema operativo
- se l'eliminazione di una funzionalità comporta l'eliminazione di dipendenze collegate allora avvisami e ponimi una scelta
- lo smartphone ha già il bootloader sbloccato. La ROM deve avere già il root, senza concessioni da fare sullo schermo, e il debug root via adb anche da remoto
- la ROM e il repository sono pubblici: nessun dato personale, nessuna credenziale, nessun riferimento all'infrastruttura privata dell'utente; unica eccezione il link al repository GitHub, mostrato nel numero di build

# Regole comportamentali per Claude
- Non creare backup
- Se estrai file devi posizionarli nella cartella EXTRACTED nella root di progetto
- se crei script posizionali tutti nella cartella TOOLS nella root
- i file temporanei della build vanno in una cartella di lavoro esterna (`--work`), da cancellare quando lo zip è pronto

# Caratteristiche del OS finale
- il sistema deve funzionare esclusivamente come un hotspot: puoi rimuovere quanti più apk ritieni opportuno che non compromettano il funzionamento dell'hotspot mobile.
- non verrà installato alcun gapps o servizio google.
- il sistema deve mantenere SOLAMENTE la possibilità di scattare foto e leggere sms e effettuare chiamate e connettività bluetooth e diagnostica remota e webview e NFC e GPS e torcia (che funziona anche con la fotocamera guasta); la fotocamera Sony resta con gli add-on a 64 bit (ArtFilterCamera e SoundPhotoCamera, solo a 32 bit, sono tolti)
- vanno rimossi wallpaper e immagini e temi e tutto il superfluo e widget e orologi della lockscreen e i componenti dello SO-02K e tutti i suoni tranne 1 per ogni tipo di notifica
- la ROM deve essere il più possibile autoconfigurata: nessuna procedura guidata, hotspot e dati mobili accesi all'avvio (SSID e password dell'hotspot li imposta l'utente in Impostazioni)
- Tailscale nativo nella partizione di sistema, usabile anche dalle app del telefono, con un browser minimale (Jelly) per il login
- la recovery inclusa nello zip è la TWRP con più funzionalità disponibile per lilac
