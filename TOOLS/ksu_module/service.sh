#!/system/bin/sh
# Modulo KernelSU: eseguito in late_start service (dopo l'avvio).
# Disabilita le animazioni e forza lo stato provisioned (SetupWizard rimosso).

# attende il completamento del boot (servizio settings pronto)
until [ "$(getprop sys.boot_completed)" = "1" ]; do
    sleep 3
done
# piccolo margine per la disponibilita' del provider settings
sleep 5

# --- animazioni disattivate ---
settings put global window_animation_scale 0.0
settings put global transition_animation_scale 0.0
settings put global animator_duration_scale 0.0

# --- provisioning completo: niente wizard, shade sbloccata ---
settings put global device_provisioned 1
settings put secure user_setup_complete 1
