#!/system/bin/sh
# Funzioni condivise dai servizi della ROM (appliance, torch, imou-gw, tailscaled); si includono con ".".
# Girano in ciclo per tutta la vita del sistema: le letture ripetute usano la shell, senza lanciare
# programmi. La shell di Android calcola a 32 bit: contatori e dimensioni in byte si confrontano come
# testo o con awk.

# Intervallo massimo fra due domande al modulo Tethering finchè l'interfaccia dell'hotspot resta attiva
HOTSPOT_CHECK_SECONDS=60

# Scrive una riga datata nel log indicato e lo ruota oltre 512 KB, per non riempire /data.
log_to() {
    log_file=$1
    shift
    mkdir -p "${log_file%/*}"
    if [ -f "$log_file" ] && [ "$(stat -c %s "$log_file" 2>/dev/null || echo 0)" -gt 524288 ]; then
        mv -f "$log_file" "$log_file.1"
    fi
    echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$log_file"
}

# Mette in file_value la prima riga di un file; vuota se il file manca o non si legge.
read_file() {
    file_value=
    if [ -r "$1" ]; then
        read -r file_value < "$1"
    fi 2>/dev/null
}

# Secondi dall'avvio: per gli intervalli non si usa date, che salta quando NTP corregge l'ora.
uptime_seconds() {
    read -r uptime_value _ < /proc/uptime
    echo "${uptime_value%%.*}"
}

# Vero se internet risponde: due indirizzi di gestori diversi, senza DNS.
internet_reachable() {
    ping -c 1 -W 3 1.1.1.1 >/dev/null 2>&1 || ping -c 1 -W 3 9.9.9.9 >/dev/null 2>&1
}

# Interfaccia Wi-Fi dell'hotspot in tethering secondo il modulo Tethering; vuota se è spento.
tethered_wifi_interface() {
    dumpsys tethering 2>/dev/null \
        | sed -n 's/^[[:space:]]*\([A-Za-z0-9_]*\) - TetheredState.*/\1/p' \
        | grep -E '^(wlan|softap|ap_br_|ap)' | head -n 1
}

# Aggiorna tethered_interface, l'interfaccia dell'hotspot. Finchè il kernel la dà attiva si interroga
# il modulo Tethering una volta ogni HOTSPOT_CHECK_SECONDS; se cade o sparisce, subito. Va chiamata
# senza $( ), che perderebbe il valore ricordato. Usata da appliance.sh e gateway.sh.
update_tethered_interface() {
    if [ -n "$tethered_interface" ] && [ $(($(uptime_seconds) - tethered_checked)) -lt "$HOTSPOT_CHECK_SECONDS" ]; then
        read_file "/sys/class/net/$tethered_interface/operstate"
        if [ "$file_value" = up ]; then
            return
        fi
    fi
    tethered_interface=$(tethered_wifi_interface)
    tethered_checked=$(uptime_seconds)
}
