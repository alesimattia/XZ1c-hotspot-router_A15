#!/system/bin/sh
# Traccia dei guasti, inclusa da appliance.sh: i log di Android stanno in RAM e un riavvio li cancella.
# In /data/adb/appliance/log restano i log dell'avvio in corso, lo stato ogni cinque minuti e, per
# gli ultimi avvii, i log precedenti con il motivo del riavvio e l'ultimo messaggio del kernel.

LOG_DIR="$DATA_DIR/log"
STATE_FILE="$LOG_DIR/state.log"
EVENT_FILE="$LOG_DIR/events.log"
KEPT_BOOTS=5
STATE_INTERVAL_SECONDS=300

# Una volta per avvio: mette da parte i log dell'avvio precedente e tiene gli ultimi KEPT_BOOTS.
archive_previous_boot() {
    mkdir -p "$LOG_DIR"
    if [ "$(cat "$LOG_DIR/boot_id" 2>/dev/null)" = "$boot_id" ]; then
        return
    fi
    archive="$LOG_DIR/boot-$(date '+%Y%m%d-%H%M%S')"
    mkdir -p "$archive"
    mv "$LOG_DIR"/logcat.txt* "$archive/" 2>/dev/null
    cp /sys/fs/pstore/* "$archive/" 2>/dev/null
    getprop | grep -iE 'boot.?reason' > "$archive/bootreason.txt"
    ls -dr "$LOG_DIR"/boot-* | tail -n +$((KEPT_BOOTS + 1)) | while read -r old_archive; do
        rm -rf "$old_archive"
    done
    echo "$boot_id" > "$LOG_DIR/boot_id"
    log_message "avvio registrato: $(getprop ro.boot.bootreason) / $(getprop sys.boot.reason)"
}

# Tiene in vita la copia dei log su file, a rotazione: 8 file da 2 MB.
ensure_log_capture() {
    if [ -n "$logcat_pid" ] && kill -0 "$logcat_pid" 2>/dev/null; then
        return
    fi
    log_buffers=main,system,crash,radio
    if [ "$(getprop ro.logd.kernel)" = true ]; then
        log_buffers=$log_buffers,kernel
    fi
    logcat -b "$log_buffers" -v threadtime -f "$LOG_DIR/logcat.txt" -r 2048 -n 7 >/dev/null 2>&1 &
    logcat_pid=$!
}

# Valore grezzo del sensore che guida le protezioni Sony: a 65 °C spegne il tethering (57 nella
# sorgente, vedi image_patches.py), a 73 il telefono.
device_temperature() {
    if [ -z "$thermal_node" ]; then
        for zone in /sys/class/thermal/thermal_zone*; do
            if [ "$(cat "$zone/type" 2>/dev/null)" = msm_therm ]; then
                thermal_node="$zone/temp"
            fi
        done
        thermal_node=${thermal_node:-none}
    fi
    cat "$thermal_node" 2>/dev/null
}

# Riga di stato periodica: batteria, alimentazione, temperature, rete.
record_state() {
    now=$(uptime_seconds)
    if [ -n "$last_state" ] && [ $((now - last_state)) -lt "$STATE_INTERVAL_SECONDS" ]; then
        return
    fi
    last_state=$now
    battery=/sys/class/power_supply/battery
    log_to "$STATE_FILE" "acceso da $now s, batteria $(cat $battery/capacity)% $(cat $battery/status)" \
        "$(cat $battery/temp) decimi di grado, cavo $(cat "$USB_PRESENT_NODE") online $(cat /sys/class/power_supply/usb/online)," \
        "msm_therm $(device_temperature), rete $(getprop gsm.network.type) $(getprop gsm.operator.alpha)," \
        "hotspot ${current_hotspot:-spento}, memoria libera $(sed -n 's/^MemAvailable: *//p' /proc/meminfo)"
}

# Fotografia della rete e degli ultimi messaggi del kernel in un momento preciso.
record_event() {
    log_to "$EVENT_FILE" "=== $*"
    {
        ip -o addr show | grep -E 'rmnet|wlan|tailscale'
        ip rule show
        ip route show table all | grep '^default'
        getprop | grep -E '\[gsm\.(network|operator|sim|nitz)'
        dmesg | tail -n 60
    } >> "$EVENT_FILE" 2>&1
}
