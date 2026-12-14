#!/system/bin/sh
# Funzioni condivise dai servizi della ROM (appliance, imou-gw, tailscaled); si includono con ".".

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

# Interfaccia Wi-Fi dell'hotspot in tethering secondo il modulo Tethering; vuota se è spento.
tethered_wifi_interface() {
    dumpsys tethering 2>/dev/null \
        | sed -n 's/^[[:space:]]*\([A-Za-z0-9_]*\) - TetheredState.*/\1/p' \
        | grep -E '^(wlan|softap|ap_br_|ap)' | head -n 1
}
