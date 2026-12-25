#!/system/bin/sh
# Servizio di autoconfigurazione della ROM, lanciato da init come root nel dominio di KernelSU
# (appliance.rc). Porta il telefono allo stato di esercizio senza interventi sullo schermo e ce lo
# mantiene: ogni passo è idempotente perchè il servizio gira in ciclo per tutta la vita del sistema.

SYSTEM_DIR=/system/etc/appliance
DATA_DIR=/data/adb/appliance
LOG_FILE="$DATA_DIR/appliance.log"
CONFIG_FILE="$DATA_DIR/appliance.env"
KSU_DIR=/system/etc/ksu
KSU_PACKAGE=me.weishu.kernelsu
KSUD=/data/adb/ksud
KSU_ADB_LIBRARY=/data/adb/ksu/lib/libadbroot.so
WAKELOCK_NAME=appliance
FIREWALL_CHAIN=appliance_in
USB_PRESENT_NODE=/sys/class/power_supply/usb/present
BATTERY_DIR=/sys/class/power_supply/battery
CHARGE_LIMIT_INTERVAL_SECONDS=60
SYSTEM_PARTITION=/dev/block/bootdevice/by-name/system
# Inizio dello spazio extra nella partizione system, 2200 MiB: rom_build.py non lascia che la ROM lo
# superi, quindi spostarlo significa perdere i dati già scritti.
EXTRA_SPACE_OFFSET=2306867200
EXTRA_SPACE_LABEL=appliance-extra
EXTRA_SPACE_DIR=/data/media/0/Extra
# Pacchetti dentro moduli di sistema che non si possono togliere. com.android.sdksandbox non va mai
# aggiunto: PackageManager lo pretende e senza non si avvia.
BACKGROUND_PACKAGES="com.android.healthconnect.controller com.android.health.connect.backuprestore
    com.android.devicelockcontroller"

boot_id=$(cat /proc/sys/kernel/random/boot_id)

. "$SYSTEM_DIR/common.sh"
. "$SYSTEM_DIR/diagnostics.sh"
. "$SYSTEM_DIR/network.sh"

# Valori di default; appliance.env li sovrascrive (modello in appliance.env.example).
set_defaults() {
    HOTSPOT_ENABLED=1
    HOTSPOT_CONFIGURE=1
    HOTSPOT_BAND=2
    HOTSPOT_RETRY_SECONDS=60
    MOBILE_DATA_ENABLED=1
    NETWORK_RECOVERY=1
    ANIMATIONS_OFF=1
    NTP_SERVER=pool.ntp.org
    ADB_ROOT=1
    ADB_TCP_PORT=5555
    ADB_TCP_ALLOW_HOTSPOT=1
    KEEP_AWAKE=charging
    EXTRA_SPACE=1
    LOOP_SECONDS=10
}

log_message() {
    log_to "$LOG_FILE" "$@"
}

# Rilegge appliance.env solo quando cambia, ripartendo dai default; ritorna 0 se l'ha riletto.
load_config() {
    config_text=
    if [ -r "$CONFIG_FILE" ]; then
        config_text=$(<"$CONFIG_FILE")
    fi
    if [ -n "$config_loaded" ] && [ "$config_text" = "$loaded_text" ]; then
        return 1
    fi
    config_loaded=1
    loaded_text=$config_text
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

# Impostazioni senza servizi Google e animazioni: Settings persistenti, ripeterle non costa nulla. Il
# controllo di connettività resta acceso, verso Cloudflare: senza, Android considera sempre valida la
# rete mobile e non prova mai a recuperarla. Gli aggiornamenti automatici del sistema restano spenti: la
# ROM si aggiorna solo da recovery.
apply_system_settings() {
    settings put global ntp_server "$NTP_SERVER"
    settings put global auto_time 1
    settings put global captive_portal_http_url http://cp.cloudflare.com/generate_204
    settings put global captive_portal_https_url https://cp.cloudflare.com/generate_204
    settings put global captive_portal_fallback_url http://cp.cloudflare.com/generate_204
    settings put global captive_portal_other_fallback_urls http://cp.cloudflare.com/generate_204
    settings put global captive_portal_mode 1
    settings put global ota_disable_automatic_update 1
    if [ "$ANIMATIONS_OFF" = 1 ]; then
        settings put global window_animation_scale 0
        settings put global transition_animation_scale 0
        settings put global animator_duration_scale 0
        settings put global fancy_ime_animations 0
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

# Installa KernelSU senza passaggi sullo schermo: il manager, che il driver riconosce solo in
# /data/app, e ksud con la libreria per il root di adb. Si ripete finchè entrambi risultano presenti.
ensure_ksu() {
    if [ -n "$ksu_installed" ]; then
        return
    fi
    if ! pm path "$KSU_PACKAGE" 2>/dev/null | grep -q '^package:'; then
        apk=$(ls "$KSU_DIR"/*.apk 2>/dev/null | head -n 1)
        log_message "manager KernelSU, pm install ${apk##*/}: $(pm install -r "$apk" 2>&1 | tr '\n' ' ')"
        return
    fi
    if [ ! -x "$KSUD" ] || [ ! -f "$KSU_ADB_LIBRARY" ]; then
        log_message "ksud install: $("$KSU_DIR/ksud" install --libadbroot "$KSU_DIR/libadbroot.so" 2>&1 | tr '\n' ' ')"
        return
    fi
    ksu_installed=1
}

# Utente con cui gira adbd; vuoto se è spento.
adbd_uid() {
    adbd_pid=$(pidof adbd) && stat -c %u "/proc/${adbd_pid%% *}" 2>/dev/null
}

# Debug root: adbd delle build user rifiuta il root, quindi lo dà la funzione adb_root di KernelSU,
# che agisce al riavvio di adbd. La funzione salvata vale dagli avvii successivi. Tre tentativi al
# massimo: se non riesce resta "adb shell su", ammesso dal kernel.
ensure_adb_root() {
    if [ "$ADB_ROOT" != 1 ] || [ -z "$ksu_installed" ] || [ "$adb_root_attempts" -ge 3 ]; then
        return
    fi
    # Finchè resta in vita l'adbd già controllato, con la stessa porta, non c'è altro da fare
    if [ -n "$checked_adbd" ] && [ "$checked_adbd" = "$adbd_pid $ADB_TCP_PORT" ] && [ -d "/proc/$adbd_pid" ]; then
        return
    fi
    if [ "$(getprop persist.adb.tcp.port)" != "$ADB_TCP_PORT" ]; then
        setprop persist.adb.tcp.port "$ADB_TCP_PORT"
        setprop ctl.restart adbd
        return
    fi
    current_adbd_uid=$(adbd_uid)
    if [ -z "$current_adbd_uid" ] || [ "$current_adbd_uid" = 0 ]; then
        adbd_pid=$(pidof adbd)
        adbd_pid=${adbd_pid%% *}
        checked_adbd=${adbd_pid:+"$adbd_pid $ADB_TCP_PORT"}
        return
    fi
    adb_root_attempts=$((adb_root_attempts + 1))
    result=$({ "$KSUD" feature set adb_root 1 && "$KSUD" feature save; } 2>&1 | tr '\n' ' ')
    setprop ctl.restart adbd
    sleep 2
    log_message "adb root, tentativo $adb_root_attempts: adbd con uid $(adbd_uid), TCP ${ADB_TCP_PORT:-spento} $result"
}

# Spegne una volta per avvio le app dei moduli di sistema che la ROM non usa.
disable_background_packages() {
    if [ -n "$background_disabled" ]; then
        return
    fi
    background_disabled=1
    for package in $BACKGROUND_PACKAGES; do
        if pm list packages -e "$package" 2>/dev/null | grep -qx "package:$package"; then
            log_message "$(pm disable-user --user 0 "$package" 2>&1)"
        fi
    done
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
    now=$(uptime_seconds)
    if [ -n "$last_hotspot_attempt" ] && [ $((now - last_hotspot_attempt)) -lt "$HOTSPOT_RETRY_SECONDS" ]; then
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
    if [ "$MOBILE_DATA_ENABLED" != 1 ] || [ "$(cmd settings get global mobile_data)" = 1 ]; then
        return
    fi
    now=$(uptime_seconds)
    if [ -n "$last_data_attempt" ] && [ $((now - last_data_attempt)) -lt 60 ]; then
        return
    fi
    last_data_attempt=$now
    svc data enable
    log_message "dati mobili: svc data enable"
}

# Wakelock del kernel secondo KEEP_AWAKE: con charging vale finchè il cavo è collegato. Si legge la
# presenza del cavo e non lo stato di carica, perchè al limite di carica il driver può staccare
# l'ingresso USB: Android si vede a batteria e senza wakelock il telefono si sospenderebbe. Per lo
# stesso motivo si spegne Doze.
ensure_wakelock() {
    case "$KEEP_AWAKE" in
        always) wanted=1 ;;
        charging)
            read_file "$USB_PRESENT_NODE"
            wanted=$file_value
            ;;
        *) wanted=0 ;;
    esac
    if [ "$wanted" = "$wakelock_state" ]; then
        return
    fi
    if [ "$wanted" = 1 ]; then
        echo "$WAKELOCK_NAME" > /sys/power/wake_lock
        dumpsys deviceidle disable all >/dev/null 2>&1
        log_message "wakelock acquisito (KEEP_AWAKE=$KEEP_AWAKE)"
    else
        echo "$WAKELOCK_NAME" > /sys/power/wake_unlock 2>/dev/null
        dumpsys deviceidle enable all >/dev/null 2>&1
        log_message "wakelock rilasciato (KEEP_AWAKE=$KEEP_AWAKE)"
    fi
    wakelock_state=$wanted
}

# Porta nel limite nativo Sony quello scelto in Impostazioni, Batteria. Il limite Sony ferma solo la
# batteria e lascia il telefono alimentato dal cavo; quello di Android stacca l'USB, quindi qui si
# resta un punto sotto e Android non interviene mai. Si riprende a caricare cinque punti più in basso.
ensure_charge_limit() {
    now=$(uptime_seconds)
    if [ -n "$last_charge_check" ] && [ $((now - last_charge_check)) -lt "$CHARGE_LIMIT_INTERVAL_SECONDS" ]; then
        return
    fi
    last_charge_check=$now
    if [ ! -w "$BATTERY_DIR/lrc_enable" ]; then
        return
    fi
    charge_limit=0
    if [ "$(cmd settings get --lineage system charging_control_enabled)" = 1 ] \
        && [ "$(cmd settings get --lineage system charging_control_mode)" = 3 ]; then
        charge_limit=$(cmd settings get --lineage system charging_control_charging_limit)
    fi
    case "$charge_limit" in
        [1-9][0-9]) wanted_limit="1 $((charge_limit - 1)) $((charge_limit - 6))" ;;
        *) wanted_limit="0 0 0" ;;
    esac
    read_file "$BATTERY_DIR/lrc_enable"
    current_limit=$file_value
    read_file "$BATTERY_DIR/lrc_socmax"
    current_limit="$current_limit $file_value"
    read_file "$BATTERY_DIR/lrc_socmin"
    current_limit="$current_limit $file_value"
    if [ "$wanted_limit" = "$current_limit" ]; then
        return
    fi
    set -- $wanted_limit
    echo 0 > "$BATTERY_DIR/lrc_enable"
    echo "$2" > "$BATTERY_DIR/lrc_socmax"
    echo "$3" > "$BATTERY_DIR/lrc_socmin"
    echo "$1" > "$BATTERY_DIR/lrc_enable"
    log_message "limite di carica: attivo $1, stop a $2%, ripresa a $3% (prima: $current_limit)"
}

# Una volta per avvio monta come cartella Extra la coda della partizione system, che la ROM non usa.
# La formatta solo se non ha già la propria etichetta; un errore non ferma il resto del servizio.
ensure_extra_space() {
    if [ -n "$extra_space_checked" ] || [ "$EXTRA_SPACE" != 1 ]; then
        return
    fi
    extra_space_checked=1
    if grep -q " $EXTRA_SPACE_DIR " /proc/mounts; then
        return
    fi
    partition_size=$(blockdev --getsize64 "$SYSTEM_PARTITION" 2>/dev/null)
    if [ "$(echo "$partition_size $EXTRA_SPACE_OFFSET" | awk '{ print ($1 - $2 > 268435456) }')" != 1 ]; then
        log_message "spazio extra: partizione system troppo piccola (${partition_size:-assente})"
        return
    fi
    # Sul device è montata in sola lettura la ROM: il blocco in scrittura va tolto dal device, il
    # filesystem della ROM resta in sola lettura.
    blockdev --setrw "$SYSTEM_PARTITION"
    extra_device=$(losetup -f) && losetup -o "$EXTRA_SPACE_OFFSET" "$extra_device" "$SYSTEM_PARTITION" || {
        log_message "spazio extra: loop device non disponibile"
        return
    }
    if [ "$(blkid -s LABEL -o value "$extra_device" 2>/dev/null)" != "$EXTRA_SPACE_LABEL" ]; then
        log_message "spazio extra: primo uso, formattazione $(mke2fs -q -t ext4 -m 0 -L "$EXTRA_SPACE_LABEL" "$extra_device" 2>&1 | tail -n 1)"
    fi
    e2fsck -p "$extra_device" >/dev/null 2>&1
    mkdir -p "$EXTRA_SPACE_DIR"
    if mount -t ext4 -o noatime,nosuid,nodev,errors=remount-ro "$extra_device" "$EXTRA_SPACE_DIR"; then
        chown media_rw:media_rw "$EXTRA_SPACE_DIR"
        chmod 2770 "$EXTRA_SPACE_DIR"
        chcon "$(stat -c %C "${EXTRA_SPACE_DIR%/*}")" "$EXTRA_SPACE_DIR"
        log_message "spazio extra montato: $(df -h "$EXTRA_SPACE_DIR" | tail -n 1 | tr -s ' ')"
    else
        losetup -d "$extra_device"
        log_message "spazio extra: mount non riuscito"
    fi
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
archive_previous_boot
ensure_log_capture
adb_root_attempts=0
init_network_recovery
apply_system_settings

while true; do
    if load_config; then
        apply_system_settings
    fi
    ensure_wakelock
    ensure_log_capture
    ensure_provisioned
    ensure_ksu
    ensure_adb_root
    update_tethered_interface
    current_hotspot=$tethered_interface
    ensure_hotspot "$current_hotspot"
    ensure_adb_firewall "$current_hotspot"
    ensure_mobile_data
    ensure_connectivity
    ensure_charge_limit
    ensure_extra_space
    disable_background_packages
    record_state
    sleep "$LOOP_SECONDS"
done
