#!/system/bin/sh
# Recupero della rete mobile quando risulta attiva ma non passa traffico; incluso da appliance.sh.
# Se la connessione cade davvero lo segnala il modem e Android riaggancia subito da solo: qui si
# copre il caso in cui nessuno se ne accorge. Tempi contati dall'ultimo segno di vita:
#   20 s    senza ricevere byte, e due ping falliti: dati mobili spenti e riaccesi
#   60 s    nuova registrazione alla rete (modalità aereo solo per il modem, l'hotspot resta acceso)
#   10 min  riavvio, al massimo uno ogni 6 ore perchè un guasto dell'operatore non crei un ciclo

PROBE_IDLE_SECONDS=20
RADIO_CYCLE_SECONDS=60
REBOOT_SECONDS=600
REBOOT_INTERVAL_SECONDS=21600
RADIO_CYCLE_FILE="$DATA_DIR/radio-cycle"
REBOOT_REQUEST_FILE="$DATA_DIR/network-reboot-request"
REBOOT_BOOT_FILE="$DATA_DIR/network-reboot-boot"

# Vero se il primo numero è maggiore del secondo. Confronto come testo: più cifre, o stesse cifre e
# ordine alfabetico successivo.
number_greater() {
    [ ${#1} -gt ${#2} ] || { [ ${#1} -eq ${#2} ] && [[ $1 > $2 ]]; }
}

# Vero se un'interfaccia dati già presente ha ricevuto byte dall'ultima chiamata.
mobile_data_received() {
    rx_now=" "
    rx_grown=
    for counter in /sys/class/net/rmnet_data*/statistics/rx_bytes; do
        read_file "$counter"
        if [ -z "$file_value" ]; then
            continue
        fi
        rx_now="$rx_now$counter=$file_value "
        case "$rx_before" in
            *" $counter="*)
                previous=${rx_before#*" $counter="}
                if number_greater "$file_value" "${previous%% *}"; then
                    rx_grown=1
                fi
                ;;
        esac
    done
    rx_before=$rx_now
    [ -n "$rx_grown" ]
}

# Vero se la rete mobile dovrebbe funzionare: dati voluti, SIM pronta, modalità aereo spenta.
mobile_network_expected() {
    [ "$MOBILE_DATA_ENABLED" = 1 ] || return 1
    case "$(getprop gsm.sim.state)" in
        *LOADED*) ;;
        *) return 1 ;;
    esac
    [ "$(settings get global airplane_mode_on)" != 1 ]
}

# Vero durante una telefonata: spegnere il modem la interromperebbe.
call_in_progress() {
    dumpsys telephony.registry 2>/dev/null | grep -qE 'mCallState=[12]'
}

# Chiude la modalità aereo aperta da radio_cycle e rimette l'elenco delle radio com'era. Serve anche
# all'avvio del servizio, se si era interrotto a metà.
finish_radio_cycle() {
    if [ ! -f "$RADIO_CYCLE_FILE" ]; then
        return
    fi
    previous_radios=$(cat "$RADIO_CYCLE_FILE")
    cmd connectivity airplane-mode disable
    if [ -z "$previous_radios" ] || [ "$previous_radios" = null ]; then
        settings delete global airplane_mode_radios >/dev/null
    else
        settings put global airplane_mode_radios "$previous_radios"
    fi
    rm -f "$RADIO_CYCLE_FILE"
}

# Spegne e riaccende il solo modem, per rifare la registrazione alla rete come dopo un riavvio.
radio_cycle() {
    settings get global airplane_mode_radios > "$RADIO_CYCLE_FILE"
    settings put global airplane_mode_radios cell
    cmd connectivity airplane-mode enable
    sleep 5
    finish_radio_cycle
}

# Segna se questo avvio è stato chiesto da network_reboot, per rispettare l'intervallo minimo.
init_network_recovery() {
    finish_radio_cycle
    if [ -f "$REBOOT_REQUEST_FILE" ]; then
        echo "$boot_id" > "$REBOOT_BOOT_FILE"
        rm -f "$REBOOT_REQUEST_FILE"
    fi
    last_alive=$(uptime_seconds)
    recovery_step=0
    mobile_data_received
}

# Vero se il riavvio è ammesso: dopo un avvio chiesto da qui devono passare REBOOT_INTERVAL_SECONDS.
network_reboot_allowed() {
    [ "$(cat "$REBOOT_BOOT_FILE" 2>/dev/null)" != "$boot_id" ] || [ "$1" -ge "$REBOOT_INTERVAL_SECONDS" ]
}

ensure_connectivity() {
    if [ "$NETWORK_RECOVERY" != 1 ]; then
        return
    fi
    now=$(uptime_seconds)
    # Durante il recupero vale solo un ping riuscito: i messaggi del modem fanno crescere i contatori
    # anche quando internet non risponde.
    if mobile_data_received && [ "$recovery_step" = 0 ]; then
        last_alive=$now
        return
    fi
    if [ $((now - last_alive)) -lt "$PROBE_IDLE_SECONDS" ]; then
        return
    fi
    if ! mobile_network_expected; then
        last_alive=$now
        recovery_step=0
        return
    fi
    if internet_reachable; then
        if [ "$recovery_step" != 0 ]; then
            log_message "rete: internet di nuovo raggiungibile dopo $((now - last_alive)) s"
        fi
        last_alive=$now
        recovery_step=0
        return
    fi
    offline_seconds=$(($(uptime_seconds) - last_alive))
    if [ "$recovery_step" = 0 ]; then
        log_message "rete: nessun traffico da $offline_seconds s, riaggancio dei dati mobili"
        record_event "rete ferma, prima del riaggancio"
        svc data disable
        sleep 2
        svc data enable
        recovery_step=1
        return
    fi
    if call_in_progress; then
        return
    fi
    if [ "$recovery_step" = 1 ] && [ "$offline_seconds" -ge "$RADIO_CYCLE_SECONDS" ]; then
        log_message "rete: ferma da $offline_seconds s, nuova registrazione del modem"
        radio_cycle
        recovery_step=2
    elif [ "$recovery_step" = 2 ] && [ "$offline_seconds" -ge "$REBOOT_SECONDS" ]; then
        record_event "rete ferma da $offline_seconds s dopo i tentativi di recupero"
        if network_reboot_allowed "$now"; then
            log_message "rete: ferma da $offline_seconds s, riavvio del telefono"
            : > "$REBOOT_REQUEST_FILE"
            sync
            setprop sys.powerctl reboot,appliance-network
            sleep 60
        else
            log_message "rete: riavvio già tentato da meno di $((REBOOT_INTERVAL_SECONDS / 3600)) ore, si riparte dal riaggancio"
            last_alive=$(uptime_seconds)
            recovery_step=0
        fi
    fi
}
