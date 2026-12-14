#!/system/bin/sh
# Servizio di autoconfigurazione della ROM, lanciato da init come root nel dominio su (appliance.rc).
# Porta il telefono allo stato di esercizio senza interventi sullo schermo e ce lo mantiene: ogni
# passo è idempotente perchè il servizio gira in ciclo per tutta la vita del sistema.

SYSTEM_DIR=/system/etc/appliance
DATA_DIR=/data/adb/appliance
LOG_FILE="$DATA_DIR/appliance.log"
CONFIG_FILE="$DATA_DIR/appliance.env"
KSU_APK_DIR=/system/etc/ksu
KSU_PACKAGE=com.rifsxd.ksunext
ADB_ROOT_STATE=/data/adbroot/enabled
WAKELOCK_NAME=appliance
FIREWALL_CHAIN=appliance_in

. "$SYSTEM_DIR/common.sh"

# Valori di default; appliance.env li sovrascrive (modello in appliance.env.example).
set_defaults() {
    HOTSPOT_ENABLED=1
    HOTSPOT_CONFIGURE=1
    HOTSPOT_BAND=2
    HOTSPOT_RETRY_SECONDS=60
    MOBILE_DATA_ENABLED=1
    ANIMATIONS_OFF=1
    NTP_SERVER=pool.ntp.org
    ADB_ROOT=1
    ADB_TCP_PORT=5555
    ADB_TCP_ALLOW_HOTSPOT=1
    KEEP_AWAKE=charging
    LOOP_SECONDS=10
}

log_message() {
    log_to "$LOG_FILE" "$@"
}

# Rilegge appliance.env solo quando cambia, ripartendo dai default; ritorna 0 se l'ha riletto.
load_config() {
    signature=$(cksum "$CONFIG_FILE" 2>/dev/null)
    if [ -n "$config_loaded" ] && [ "$signature" = "$config_signature" ]; then
        return 1
    fi
    config_loaded=1
    config_signature=$signature
    set_defaults
    if [ -f "$CONFIG_FILE" ]; then
        . "$CONFIG_FILE"
    fi
    log_message "configurazione caricata"
    return 0
}

# Helper di tethering: su Android 16 solo il modulo Tethering accende l'hotspot con DHCP e NAT.
tetherctl() {
    CLASSPATH="$SYSTEM_DIR/tetherctl.dex" app_process /system/bin TetherCtl "$@" 2>&1 | tr '\n' ' '
}

# Impostazioni senza servizi Google e animazioni: Settings persistenti, ripeterle non costa nulla.
apply_system_settings() {
    settings put global ntp_server "$NTP_SERVER"
    settings put global auto_time 1
    settings put global captive_portal_mode 0
    cmd location set-location-enabled false 2>/dev/null || settings put secure location_mode 0
    if [ "$ANIMATIONS_OFF" = 1 ]; then
        settings put global window_animation_scale 0
        settings put global transition_animation_scale 0
        settings put global animator_duration_scale 0
    fi
    log_message "impostazioni applicate (contesto $(cat /proc/self/attr/current 2>/dev/null))"
}

# Provisioning al posto della procedura guidata, che la ROM non contiene: senza questi flag
# Impostazioni si chiude e SystemUI limita la tendina.
ensure_provisioned() {
    if [ -n "$provisioned" ]; then
        return
    fi
    if [ "$(settings get global device_provisioned)" != 1 ]; then
        settings put global device_provisioned 1
        log_message "device_provisioned impostato"
    fi
    if [ "$(settings get secure user_setup_complete)" != 1 ]; then
        settings put secure user_setup_complete 1
        log_message "user_setup_complete impostato"
    fi
    provisioned=1
}

# Il driver KernelSU riconosce il manager solo in /data/app: lo si installa dall'APK in /system
# finchè PackageManager non lo conferma.
ensure_ksu_manager() {
    if [ -n "$ksu_installed" ]; then
        return
    fi
    if pm path "$KSU_PACKAGE" 2>/dev/null | grep -q '^package:'; then
        ksu_installed=1
        return
    fi
    apk=$(ls "$KSU_APK_DIR"/*.apk 2>/dev/null | head -n 1)
    if [ -n "$apk" ]; then
        log_message "manager KernelSU, pm install ${apk##*/}: $(pm install -r "$apk" 2>&1 | tr '\n' ' ')"
    fi
}

# Debug root: abilita il servizio adbroot di Lineage (equivale all'interruttore delle Opzioni
# sviluppatore), chiede ad adbd di restare root e di ascoltare anche su TCP.
ensure_adb_root() {
    if [ "$ADB_ROOT" != 1 ]; then
        return
    fi
    if [ "$(cat "$ADB_ROOT_STATE" 2>/dev/null)" != 1 ]; then
        mkdir -p "${ADB_ROOT_STATE%/*}"
        echo 1 > "$ADB_ROOT_STATE"
        restorecon "$ADB_ROOT_STATE" 2>/dev/null
        setprop ctl.restart adb_root
        log_message "debug root abilitato in adbroot"
    fi
    adbd_restart=
    if [ -n "$ADB_TCP_PORT" ] && [ "$(getprop persist.adb.tcp.port)" != "$ADB_TCP_PORT" ]; then
        setprop persist.adb.tcp.port "$ADB_TCP_PORT"
        adbd_restart=1
    fi
    if [ "$(getprop service.adb.root)" != 1 ]; then
        setprop service.adb.root 1
        adbd_restart=1
    fi
    if [ -n "$adbd_restart" ]; then
        setprop ctl.restart adbd
        log_message "adbd riavviato come root, TCP ${ADB_TCP_PORT:-spento}"
    fi
}

# La porta adb TCP resta raggiungibile solo da lo, tailscale0 ed eventualmente dall'hotspot: adbd
# ascolta su tutte le interfacce, compresa la rete mobile, anche in IPv6.
ensure_adb_firewall() {
    if [ -z "$ADB_TCP_PORT" ]; then
        return
    fi
    hotspot_interface=$1
    for tool in iptables ip6tables; do
        if ! $tool -w -C INPUT -j "$FIREWALL_CHAIN" 2>/dev/null; then
            $tool -w -N "$FIREWALL_CHAIN" 2>/dev/null
            $tool -w -I INPUT 1 -j "$FIREWALL_CHAIN"
            firewall_state=
        fi
    done
    wanted_state="$ADB_TCP_PORT|$ADB_TCP_ALLOW_HOTSPOT|$hotspot_interface"
    if [ "$wanted_state" = "$firewall_state" ]; then
        return
    fi
    for tool in iptables ip6tables; do
        $tool -w -F "$FIREWALL_CHAIN"
        $tool -w -A "$FIREWALL_CHAIN" -i lo -j RETURN
        $tool -w -A "$FIREWALL_CHAIN" -i tailscale0 -j RETURN
        if [ "$ADB_TCP_ALLOW_HOTSPOT" = 1 ] && [ -n "$hotspot_interface" ]; then
            $tool -w -A "$FIREWALL_CHAIN" -i "$hotspot_interface" -j RETURN
        fi
        $tool -w -A "$FIREWALL_CHAIN" -p tcp --dport "$ADB_TCP_PORT" -j DROP
    done
    firewall_state=$wanted_state
    log_message "firewall adb: porta $ADB_TCP_PORT da lo, tailscale0 ${hotspot_interface:+e $hotspot_interface}"
}

# Riaccende l'hotspot quando è spento, al più una volta ogni HOTSPOT_RETRY_SECONDS; la prima volta
# per avvio sistema anche banda e spegnimento automatico nella configurazione salvata.
ensure_hotspot() {
    hotspot_interface=$1
    if [ "$HOTSPOT_ENABLED" != 1 ] || [ -n "$hotspot_interface" ]; then
        return
    fi
    now=$(date +%s)
    if [ $((now - last_hotspot_attempt)) -lt "$HOTSPOT_RETRY_SECONDS" ]; then
        return
    fi
    last_hotspot_attempt=$now
    if [ "$HOTSPOT_CONFIGURE" = 1 ] && [ -z "$hotspot_configured" ]; then
        log_message "hotspot, configurazione: $(tetherctl configure --band "$HOTSPOT_BAND" --no-autoshutdown)"
        hotspot_configured=1
    fi
    log_message "hotspot spento, avvio: $(tetherctl start)"
}

# Dati mobili accesi; senza SIM il comando non ha effetto, quindi si riprova al più ogni minuto.
ensure_mobile_data() {
    if [ "$MOBILE_DATA_ENABLED" != 1 ] || [ "$(settings get global mobile_data)" = 1 ]; then
        return
    fi
    now=$(date +%s)
    if [ $((now - last_data_attempt)) -lt 60 ]; then
        return
    fi
    last_data_attempt=$now
    svc data enable
    log_message "dati mobili: svc data enable"
}

# Wakelock del kernel secondo KEEP_AWAKE: con charging solo quando dumpsys battery indica
# alimentazione esterna, così i cicli dei servizi non si fermano con lo schermo spento.
ensure_wakelock() {
    case "$KEEP_AWAKE" in
        always) wanted=1 ;;
        charging)
            if dumpsys battery 2>/dev/null | grep -qE '^ *(AC|USB|Wireless|Dock) powered: true'; then
                wanted=1
            else
                wanted=0
            fi
            ;;
        *) wanted=0 ;;
    esac
    if [ "$wanted" = "$wakelock_state" ]; then
        return
    fi
    if [ "$wanted" = 1 ]; then
        echo "$WAKELOCK_NAME" > /sys/power/wake_lock
        log_message "wakelock acquisito (KEEP_AWAKE=$KEEP_AWAKE)"
    else
        echo "$WAKELOCK_NAME" > /sys/power/wake_unlock 2>/dev/null
        log_message "wakelock rilasciato (KEEP_AWAKE=$KEEP_AWAKE)"
    fi
    wakelock_state=$wanted
}

mkdir -p "$DATA_DIR"
chmod 700 "$DATA_DIR"
cp -f "$SYSTEM_DIR/appliance.env.example" "$DATA_DIR/appliance.env.example"
if [ ! -f "$CONFIG_FILE" ]; then
    cp "$SYSTEM_DIR/appliance.env.example" "$CONFIG_FILE"
fi
chmod 600 "$DATA_DIR"/appliance.env*

load_config
log_message "servizio avviato da $0"
apply_system_settings
last_hotspot_attempt=0
last_data_attempt=0

while true; do
    if load_config; then
        apply_system_settings
    fi
    ensure_provisioned
    ensure_ksu_manager
    ensure_adb_root
    current_hotspot=$(tethered_wifi_interface)
    ensure_hotspot "$current_hotspot"
    ensure_adb_firewall "$current_hotspot"
    ensure_mobile_data
    ensure_wakelock
    sleep "$LOOP_SECONDS"
done
