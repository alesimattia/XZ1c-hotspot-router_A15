#!/system/bin/sh
# Torcia indipendente dalla fotocamera, lanciata da init (appliance.rc). Il riquadro Torcia di SystemUI,
# modificato da image_patches.py, e il comando torch scrivono lo stato voluto in flashlight_enabled:
# qui si attende la modifica senza consumare CPU e si comanda il LED tramite il suo driver nel kernel.

SYSTEM_DIR=/system/etc/appliance
DATA_DIR=/data/adb/appliance
LOG_FILE="$DATA_DIR/appliance.log"
CONFIG_FILE="$DATA_DIR/appliance.env"
SETTINGS_DIR=/data/system/users/0
SETTINGS_FILE=settings_secure.xml
LED_DIR=/sys/class/leds
# Corrente per LED: il massimo ammesso dal device tree per la torcia
TORCH_CURRENT_MA=200

. "$SYSTEM_DIR/common.sh"

# Accende (1) o spegne (0) i due LED: prima la corrente di ognuno, poi l'interruttore comune.
set_led() {
    current_ma=0
    if [ "$1" = 1 ]; then
        current_ma=$TORCH_CURRENT_MA
    else
        echo 0 > "$LED_DIR/led:switch_0/brightness"
    fi
    echo "$current_ma" > "$LED_DIR/led:torch_0/brightness"
    echo "$current_ma" > "$LED_DIR/led:torch_1/brightness"
    if [ "$1" = 1 ]; then
        echo 1 > "$LED_DIR/led:switch_0/brightness"
    fi
}

# Porta il LED allo stato voluto e, se è acceso, programma lo spegnimento: una torcia dimenticata
# scalda il telefono fino a fermare l'hotspot.
apply_torch() {
    wanted=$(cmd settings get secure flashlight_enabled)
    if [ "$wanted" != 1 ]; then
        wanted=0
    fi
    if [ "$wanted" = "$torch_state" ]; then
        return
    fi
    torch_state=$wanted
    if [ -n "$timer_pid" ]; then
        kill "$timer_pid" 2>/dev/null
        timer_pid=
    fi
    set_led "$wanted"
    if [ "$wanted" = 1 ]; then
        TORCH_OFF_SECONDS=900
        if [ -f "$CONFIG_FILE" ]; then
            . "$CONFIG_FILE"
        fi
        if [ "$TORCH_OFF_SECONDS" -gt 0 ]; then
            {
                sleep "$TORCH_OFF_SECONDS"
                set_led 0
                log_to "$LOG_FILE" "torcia spenta da sola dopo $TORCH_OFF_SECONDS s"
                cmd settings put secure flashlight_enabled 0
            } &
            timer_pid=$!
        fi
    fi
    log_to "$LOG_FILE" "torcia: $wanted"
}

# Le impostazioni si salvano in un file nuovo rinominato al posto del vecchio, quindi si osserva la
# cartella: y segnala il file che entra (l'aiuto di toybox lo scambia con m), w una scrittura diretta. Se
# inotifyd termina finisce anche lo script, e init lo riavvia.
inotifyd - "$SETTINGS_DIR:wy" | {
    apply_torch
    while read -r _ _ changed_file; do
        if [ "$changed_file" = "$SETTINGS_FILE" ]; then
            apply_torch
        fi
    done
}
