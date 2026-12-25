#!/system/bin/sh
# Avvio e sorveglianza di tailscaled, lanciato da init come root nel dominio di KernelSU (tailscaled.rc).
# Il binario Linux non conosce Android: questo script gli fornisce device TUN, resolver e
# certificati, la regola di routing per il suo traffico e gli agganci netfilter del subnet router,
# poi gestisce login e preferenze. Se lo script termina, init lo riavvia insieme al demone.

SYSTEM_DIR=/system/etc/tailscale
STATE_DIR=/data/adb/tailscale
CONFIG_FILE="$STATE_DIR/tailscale.env"
SOCKET="$STATE_DIR/tailscaled.sock"
LOG_FILE="$STATE_DIR/service.log"
DAEMON_LOG="$STATE_DIR/tailscaled.log"
FALLBACK_FILE="$STATE_DIR/userspace-fallback"
TUN_NAME=tailscale0
# Marca che tailscaled mette sui propri socket (SO_MARK): le sue regole la mandano alla tabella
# main, vuota su Android, quindi la regola 5100 la porta alla tabella della rete di default.
BYPASS_PRIORITY=5100
BYPASS_MARK=0x80000/0xff0000
JELLY_PACKAGE=org.lineageos.jelly
LOOP_SECONDS=10
NEWLINE='
'

. /system/etc/appliance/common.sh

set_defaults() {
    TS_TUN=auto
    TS_HOSTNAME=xz1c-gateway
    TS_ADVERTISE_ROUTES=192.168.69.0/24
    TS_ACCEPT_ROUTES=false
    TS_EXTRA_ARGS=--ssh
    TS_AUTHKEY_FILE="$STATE_DIR/authkey"
    TS_OPEN_LOGIN_URL=1
    TS_PORT=41641
    TS_PROXY_LISTEN=127.0.0.1:1055
    TS_HEALTH_SECONDS=300
}

log_message() {
    log_to "$LOG_FILE" "$@"
}

ts() {
    "$SYSTEM_DIR/bin/tailscale" --socket="$SOCKET" "$@"
}

# Stato del solo nodo locale, chiesto al demone sul suo socket: è la stessa risposta di "tailscale status
# --json", senza lanciare ogni volta quel programma da 32 MB. Con il demone bloccato non risponde
# nessuno: il tempo massimo evita che si fermi anche questo script, che lo deve riavviare.
node_status() {
    curl -s --max-time 10 --unix-socket "$SOCKET" \
        "http://local-tailscaled.sock/localapi/v0/status?peers=false" 2>/dev/null
}

# Rilegge tailscale.env solo quando cambia; le preferenze si riapplicano al giro successivo.
load_config() {
    config_text=
    if [ -r "$CONFIG_FILE" ]; then
        config_text=$(<"$CONFIG_FILE")
    fi
    if [ -n "$config_loaded" ] && [ "$config_text" = "$loaded_text" ]; then
        return
    fi
    config_loaded=1
    loaded_text=$config_text
    set_defaults
    if [ -f "$CONFIG_FILE" ]; then
        . "$CONFIG_FILE"
    fi
    applied_prefs=
    authkey_tried=
    log_message "configurazione caricata"
}

# Preferenze comuni a "tailscale up" e "tailscale set".
pref_flags() {
    netfilter_flag=
    if [ "$mode" = tun ]; then
        # nodivert: tailscaled crea ts-forward e ts-postrouting ma non aggancia INPUT, dove la sua
        # regola sui 100.64.0.0/10 scarterebbe il traffico delle reti mobili in CGNAT.
        netfilter_flag=--netfilter-mode=nodivert
    fi
    echo "--hostname=$TS_HOSTNAME --advertise-routes=$TS_ADVERTISE_ROUTES --accept-dns=false" \
        "--accept-routes=$TS_ACCEPT_ROUTES --snat-subnet-routes=true $netfilter_flag $TS_EXTRA_ARGS"
}

# Valore di un campo dell'ultimo stato letto, testo o vero/falso.
status_field() {
    field_value=${status#*"\"$1\":"}
    if [ "$field_value" = "$status" ]; then
        return
    fi
    field_value=${field_value# }
    field_value=${field_value#\"}
    echo "${field_value%%[\",$NEWLINE]*}"
}

# Regola di priorità 5100 per IPv4 e IPv6 verso la tabella che il kernel usa per il traffico
# senza marca del sistema, cioè la rete di default; si aggiorna quando la rete cambia.
ensure_bypass_rule() {
    for family in 4 6; do
        if [ "$family" = 4 ]; then
            probe=1.1.1.1
        else
            probe=2606:4700:4700::1111
        fi
        route=$(ip -"$family" route get "$probe" 2>/dev/null)
        table=${route#*" table "}
        if [ "$table" = "$route" ]; then
            table=
        fi
        table=${table%%[ $NEWLINE]*}
        rules="$NEWLINE$(ip -"$family" rule show 2>/dev/null)"
        current=${rules#*"$NEWLINE$BYPASS_PRIORITY:"}
        if [ "$current" = "$rules" ]; then
            current=
        fi
        current=${current%%"$NEWLINE"*}
        current=${current##*" lookup "}
        current=${current%% *}
        if [ "$table" = "$current" ]; then
            continue
        fi
        while ip -"$family" rule del pref "$BYPASS_PRIORITY" 2>/dev/null; do :; done
        if [ -n "$table" ]; then
            ip -"$family" rule add pref "$BYPASS_PRIORITY" fwmark "$BYPASS_MARK" lookup "$table" \
                && log_message "regola $BYPASS_PRIORITY IPv$family verso la tabella $table"
        fi
    done
}

# Aggancia in testa alla catena una catena di tailscaled, se questa esiste già; netd non la
# ripristina dopo un proprio riavvio, quindi si controlla a ogni giro.
ensure_hook() {
    tool=$1
    table=$2
    chain=$3
    target=$4
    # La prima riga è la politica della catena, la seconda la sua prima regola
    chain_rules=$($tool -w -t "$table" -S "$chain" 2>/dev/null)
    first_rule=${chain_rules#*"$NEWLINE"}
    if [ "${first_rule%%"$NEWLINE"*}" = "-A $chain -j $target" ]; then
        return
    fi
    if ! $tool -w -t "$table" -nL "$target" >/dev/null 2>&1; then
        return
    fi
    while $tool -w -t "$table" -D "$chain" -j "$target" 2>/dev/null; do :; done
    $tool -w -t "$table" -I "$chain" 1 -j "$target" && log_message "aggancio $tool $table/$chain -> $target"
}

ensure_netfilter_hooks() {
    ensure_hook iptables filter FORWARD ts-forward
    ensure_hook ip6tables filter FORWARD ts-forward
    ensure_hook iptables nat POSTROUTING ts-postrouting
}

# Inoltro IPv4 per il subnet router: tailscaled non lo attiva da sè su Linux generico.
ensure_ip_forward() {
    read_file /proc/sys/net/ipv4/ip_forward
    if [ -n "$TS_ADVERTISE_ROUTES" ] && [ "$file_value" != 1 ]; then
        echo 1 > /proc/sys/net/ipv4/ip_forward
        log_message "ip_forward attivato"
    fi
}

# Login: auth key da file se presente, altrimenti "tailscale up" in attesa e URL di login aperto
# una volta in Jelly, a configurazione iniziale completata.
handle_login() {
    if [ -s "$TS_AUTHKEY_FILE" ]; then
        if [ -z "$authkey_tried" ]; then
            authkey_tried=1
            result=$(ts up --auth-key="file:$TS_AUTHKEY_FILE" $(pref_flags) --timeout=60s 2>&1 | tail -n 3)
            log_message "login con auth key: $(echo "$result" | tr '\n' ' ')"
        fi
        return
    fi
    if [ -z "$login_pid" ] || ! kill -0 "$login_pid" 2>/dev/null; then
        ts up $(pref_flags) >> "$LOG_FILE" 2>&1 &
        login_pid=$!
    fi
    url=$(status_field AuthURL)
    if [ -z "$url" ] || [ "$url" = "$last_url" ]; then
        return
    fi
    last_url=$url
    log_message "login richiesto: $url"
    if [ "$TS_OPEN_LOGIN_URL" = 1 ] && [ "$(settings get secure user_setup_complete)" = 1 ]; then
        am start -a android.intent.action.VIEW -d "$url" -p "$JELLY_PACKAGE" >/dev/null 2>&1 \
            && log_message "URL di login aperto in Jelly"
    fi
}

apply_prefs_if_changed() {
    wanted=$(pref_flags)
    if [ "$wanted" = "$applied_prefs" ]; then
        return
    fi
    result=$(ts set $wanted 2>&1)
    log_message "preferenze: $wanted ${result:+($result)}"
    applied_prefs=$wanted
}

# Riavvia il demone se per TS_HEALTH_SECONDS non ha contatto con il control plane mentre internet
# funziona: BackendState resta Running anche a nodo scollegato, quindi conta il campo Online. Se in
# TUN il contatto non c'è mai stato da quando il demone è partito, in auto si riparte in
# userspace-networking per l'avvio corrente: il subnet router funziona comunque.
check_health() {
    now=$(uptime_seconds)
    if [ "$state" = Stopped ]; then
        last_contact=$now  # fermato a mano con "tailscale down"
        return
    fi
    if { [ "$state" = Running ] && [ "$(status_field Online)" = true ]; } || [ -n "$(status_field AuthURL)" ]; then
        if [ -z "$healthy" ]; then
            log_message "control plane raggiunto in modalità $mode"
        fi
        healthy=1
        last_contact=$now
        return
    fi
    if [ $((now - last_contact)) -lt "$TS_HEALTH_SECONDS" ]; then
        return
    fi
    if ! internet_reachable; then
        last_contact=$now
        return
    fi
    if [ -z "$healthy" ] && [ "$TS_TUN" = auto ] && [ "$mode" = tun ]; then
        echo "$boot_id" > "$FALLBACK_FILE"
        log_message "control plane irraggiungibile in TUN con la rete presente: riavvio in userspace-networking"
    else
        log_message "nodo scollegato da $((now - last_contact)) s con la rete presente (stato ${state:-nessuna risposta}): riavvio del demone"
    fi
    kill "$daemon_pid"
    exit 1
}

rotate_daemon_log() {
    if [ "$(stat -c %s "$DAEMON_LOG" 2>/dev/null || echo 0)" -gt 1048576 ]; then
        cp -f "$DAEMON_LOG" "$DAEMON_LOG.1"
        : > "$DAEMON_LOG"
    fi
}

mkdir -p "$STATE_DIR/tmp"
chmod 700 "$STATE_DIR"
cp -f "$SYSTEM_DIR/tailscale.env.example" "$STATE_DIR/tailscale.env.example"
if [ ! -f "$CONFIG_FILE" ]; then
    cp "$SYSTEM_DIR/tailscale.env.example" "$CONFIG_FILE"
fi
chmod 600 "$STATE_DIR"/tailscale.env*
load_config

export HOME="$STATE_DIR"
export TMPDIR="$STATE_DIR/tmp"
export SSL_CERT_DIR=/system/etc/security/cacerts
export TS_DEBUG_FIREWALL_MODE=iptables

boot_id=$(cat /proc/sys/kernel/random/boot_id)
mode=tun
if [ "$TS_TUN" = userspace ]; then
    mode=userspace
elif [ "$TS_TUN" = auto ] && [ "$(cat "$FALLBACK_FILE" 2>/dev/null)" = "$boot_id" ]; then
    mode=userspace
fi

rotate_daemon_log
if [ "$mode" = tun ]; then
    # wireguard-go apre solo /dev/net/tun, Android crea /dev/tun.
    if [ ! -e /dev/net/tun ]; then
        mkdir -p /dev/net
        ln -s /dev/tun /dev/net/tun
    fi
    "$SYSTEM_DIR/bin/tailscaled" --statedir="$STATE_DIR" --socket="$SOCKET" --tun="$TUN_NAME" \
        --port="$TS_PORT" --no-logs-no-support >> "$DAEMON_LOG" 2>&1 &
else
    "$SYSTEM_DIR/bin/tailscaled" --statedir="$STATE_DIR" --socket="$SOCKET" --tun=userspace-networking \
        --socks5-server="$TS_PROXY_LISTEN" --outbound-http-proxy-listen="$TS_PROXY_LISTEN" \
        --port="$TS_PORT" --no-logs-no-support >> "$DAEMON_LOG" 2>&1 &
fi
daemon_pid=$!
last_contact=$(uptime_seconds)
log_message "tailscaled avviato in modalità $mode (pid $daemon_pid, contesto $(cat /proc/self/attr/current 2>/dev/null))"

while true; do
    if ! kill -0 "$daemon_pid" 2>/dev/null; then
        log_message "tailscaled terminato: lo script esce e init lo riavvia"
        exit 1
    fi
    load_config
    if [ "$mode" = tun ]; then
        ensure_bypass_rule
        ensure_netfilter_hooks
    fi
    ensure_ip_forward
    status=$(node_status)
    state=$(status_field BackendState)
    case "$state" in
        NeedsLogin) handle_login ;;
        Running) apply_prefs_if_changed ;;
    esac
    check_health
    rotate_daemon_log
    sleep "$LOOP_SECONDS"
done
