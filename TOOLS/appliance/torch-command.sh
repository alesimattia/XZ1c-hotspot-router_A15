#!/system/bin/sh
# Torcia da adb o da SSH: scrive la stessa impostazione del riquadro, che torch.sh porta sul LED.
case "$1" in
    on) cmd settings put secure flashlight_enabled 1 ;;
    off) cmd settings put secure flashlight_enabled 0 ;;
    status) cat /sys/class/leds/led:switch_0/brightness ;;
    *) echo "uso: torch on|off|status" >&2; exit 1 ;;
esac
