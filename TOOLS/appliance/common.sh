#!/system/bin/sh
# Funzioni condivise dai servizi della ROM (appliance, imou-gw, tailscaled); si includono con ".".
# La shell di Android calcola a 32 bit: contatori e dimensioni in byte si confrontano con awk.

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
