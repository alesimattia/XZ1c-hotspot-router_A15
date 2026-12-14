#!/system/bin/sh
# CLI di Tailscale collegata al demone della ROM; serve root, perchè il socket sta in /data/adb.
exec /system/etc/tailscale/bin/tailscale --socket=/data/adb/tailscale/tailscaled.sock "$@"
