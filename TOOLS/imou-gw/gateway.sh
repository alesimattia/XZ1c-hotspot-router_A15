#!/system/bin/sh
# Ciclo del gateway delle telecamere, eseguito come root nel dominio su. Aggiunge all'hotspot la
# subnet fissa delle telecamere con route e regola di routing, ricostruisce il firewall e tiene in
# vita go2rtc; l'hotspot lo riaccende il servizio appliance. Ogni passo è idempotente perchè
# Tethering e netd possono togliere indirizzi, route e regole in qualunque momento.

SYSTEM_DIR=/system/etc/imou-gw
DATA_DIR=/data/adb/imou-gw
LOG_DIR="$DATA_DIR/log"
LOG_FILE="$LOG_DIR/gateway.log"
CONFIG_FILE="$DATA_DIR/gateway.env"
LOCAL_NETWORK_TABLE=97
RULE_PRIORITY=9000
LOOP_SECONDS=5

. /system/etc/appliance/common.sh

# Valori di default; gateway.env li sovrascrive (modello in gateway.env.example).
set_defaults() {
    FIXED_NETWORK=192.168.69.0/24
    FIXED_GATEWAY=192.168.69.1
    FIXED_PREFIX_LENGTH=24
    FIREWALL_ENABLED=0
    GO2RTC_ENABLED=1
    CHARGE_CONTROL_NODE=
    CHARGE_ON_VALUE=1
    CHARGE_OFF_VALUE=0
    CHARGE_STOP_PERCENT=80
    CHARGE_RESUME_PERCENT=60
}

GO2RTC_BINARY="$SYSTEM_DIR/bin/go2rtc"
GO2RTC_CONFIG="$DATA_DIR/go2rtc.yaml"
GO2RTC_PID_FILE="$DATA_DIR/go2rtc.pid"
FIREWALL_STATE_FILE="$DATA_DIR/firewall.iface"

log_message() {
    log_to "$LOG_FILE" "$@"
}

# Rilegge gateway.env solo quando cambia, ripartendo dai default; al cambio il firewall si ricostruisce.
load_config() {
    signature=$(cksum "$CONFIG_FILE" 2>/dev/null)
    if [ -n "$config_loaded" ] && [ "$signature" = "$config_signature" ]; then
        return
    fi
    config_loaded=1
    config_signature=$signature
    set_defaults
    if [ -f "$CONFIG_FILE" ]; then
        . "$CONFIG_FILE"
    fi
    rm -f "$FIREWALL_STATE_FILE.ok"
    log_message "configurazione caricata"
}

# Interfaccia dell'hotspot in esercizio, dallo stato del Tethering con la tabella local_network
# come riserva; vuota se l'hotspot è spento.
find_hotspot_interface() {
    interface_name=$(tethered_wifi_interface)
    if [ -z "$interface_name" ]; then
        interface_name=$(ip -4 route show table "$LOCAL_NETWORK_TABLE" 2>/dev/null \
            | grep -v "^$FIXED_NETWORK " | sed -E -n 's/.* dev ((wlan|softap|ap)[0-9]+) .*/\1/p' | head -n 1)
    fi
    echo "$interface_name"
}

# Aggiunge indirizzo, route nella tabella local_network e regola di priorità più alta di
# quelle di netd. Ritorna 0 se ha dovuto riaggiungere l'indirizzo, così go2rtc si riavvia
# sul socket nuovo, 1 se era già tutto a posto.
ensure_fixed_subnet() {
    hotspot_interface=$1
    address_added=1
    if ! ip -4 addr show dev "$hotspot_interface" | grep -q " $FIXED_GATEWAY/"; then
        ip addr add "$FIXED_GATEWAY/$FIXED_PREFIX_LENGTH" dev "$hotspot_interface" \
            && log_message "indirizzo $FIXED_GATEWAY aggiunto a $hotspot_interface"
        address_added=0
        random_address=$(ip -4 -o addr show dev "$hotspot_interface" \
            | sed -n 's/.* inet \([0-9.]*\)\/.*/\1/p' | grep -v "^$FIXED_GATEWAY\$" | head -n 1)
        case "$random_address" in
            "${FIXED_GATEWAY%.*}".*) log_message "avviso: la subnet casuale dell'hotspot coincide con $FIXED_NETWORK" ;;
        esac
    fi
    ip route replace "$FIXED_NETWORK" dev "$hotspot_interface" table "$LOCAL_NETWORK_TABLE" \
        proto static scope link src "$FIXED_GATEWAY"
    if ! ip rule show | grep -q "to $FIXED_NETWORK lookup"; then
        ip rule add to "$FIXED_NETWORK" lookup "$LOCAL_NETWORK_TABLE" priority "$RULE_PRIORITY" \
            && log_message "regola to $FIXED_NETWORK lookup $LOCAL_NETWORK_TABLE aggiunta"
    fi
    return $address_added
}

# Limita le telecamere a DNS e NTP verso internet nella catena oem_fwd, che netd riserva alle
# regole OEM e svuota solo al proprio riavvio. Si ricostruisce quando cambia l'interfaccia o
# quando le regole spariscono. REJECT invece di DROP perchè alcune telecamere senza risposta si
# riavviano in ciclo.
ensure_firewall() {
    hotspot_interface=$1
    if [ "$FIREWALL_ENABLED" != "1" ]; then
        if [ -f "$FIREWALL_STATE_FILE" ]; then
            iptables -w -F oem_fwd; ip6tables -w -F oem_fwd
            rm -f "$FIREWALL_STATE_FILE"
            log_message "firewall delle telecamere tolto"
        fi
        return
    fi
    if [ -f "$FIREWALL_STATE_FILE.ok" ] && [ "$(cat "$FIREWALL_STATE_FILE" 2>/dev/null)" = "$hotspot_interface" ] \
        && [ "$(iptables -w -S oem_fwd | grep -c "$FIXED_NETWORK")" -ge 5 ]; then
        return
    fi
    iptables -w -F oem_fwd
    iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -p udp --dport 53 -j RETURN
    iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -p tcp --dport 53 -j RETURN
    iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -p udp --dport 123 -j RETURN
    iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -p tcp -j REJECT --reject-with tcp-reset \
        || iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -p tcp -j DROP
    iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -j REJECT \
        || iptables -w -A oem_fwd -i "$hotspot_interface" -s "$FIXED_NETWORK" -j DROP
    ip6tables -w -F oem_fwd
    ip6tables -w -A oem_fwd -i "$hotspot_interface" -j DROP
    echo "$hotspot_interface" > "$FIREWALL_STATE_FILE"
    : > "$FIREWALL_STATE_FILE.ok"
    log_message "firewall delle telecamere ricostruito su $hotspot_interface"
}

# Vero se il PID salvato è ancora un processo go2rtc.
is_go2rtc_running() {
    go2rtc_pid=$(cat "$GO2RTC_PID_FILE" 2>/dev/null)
    [ -n "$go2rtc_pid" ] && grep -q go2rtc "/proc/$go2rtc_pid/cmdline" 2>/dev/null
}

stop_go2rtc() {
    if is_go2rtc_running; then
        kill "$(cat "$GO2RTC_PID_FILE")"
        log_message "go2rtc fermato"
    fi
    rm -f "$GO2RTC_PID_FILE"
}

# Avvia go2rtc solo con la configurazione dell'utente presente: senza spettatori non apre
# connessioni verso le telecamere, quindi tenerlo acceso non consuma banda.
ensure_go2rtc() {
    if [ "$GO2RTC_ENABLED" != "1" ] || [ ! -f "$GO2RTC_CONFIG" ]; then
        stop_go2rtc
        return
    fi
    if is_go2rtc_running; then
        return
    fi
    cd "$DATA_DIR" || return
    "$GO2RTC_BINARY" -config "$GO2RTC_CONFIG" >> "$LOG_DIR/go2rtc.log" 2>&1 &
    echo $! > "$GO2RTC_PID_FILE"
    log_message "go2rtc avviato (pid $!)"
}

# Tiene la batteria fra CHARGE_RESUME_PERCENT e CHARGE_STOP_PERCENT con il nodo sysfs
# indicato in gateway.env: il telefono resta sempre in carica e la ROM non ha un limite.
ensure_charge_limit() {
    if [ -z "$CHARGE_CONTROL_NODE" ] || [ ! -w "$CHARGE_CONTROL_NODE" ]; then
        return
    fi
    battery_capacity=$(cat /sys/class/power_supply/battery/capacity 2>/dev/null)
    if [ -z "$battery_capacity" ]; then
        return
    fi
    if [ "$battery_capacity" -ge "$CHARGE_STOP_PERCENT" ]; then
        echo "$CHARGE_OFF_VALUE" > "$CHARGE_CONTROL_NODE"
    elif [ "$battery_capacity" -le "$CHARGE_RESUME_PERCENT" ]; then
        echo "$CHARGE_ON_VALUE" > "$CHARGE_CONTROL_NODE"
    fi
}

load_config
log_message "gateway avviato da $0 (contesto $(cat /proc/self/attr/current 2>/dev/null))"

while true; do
    load_config
    hotspot_interface=$(find_hotspot_interface)
    if [ -n "$hotspot_interface" ]; then
        if ensure_fixed_subnet "$hotspot_interface"; then
            stop_go2rtc
        fi
        ensure_firewall "$hotspot_interface"
        ensure_go2rtc
    fi
    ensure_charge_limit
    sleep "$LOOP_SECONDS"
done
