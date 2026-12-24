#!/system/bin/sh
# Avvio del gateway, lanciato da init come root nel dominio di KernelSU (imou-gw.rc). Prepara la cartella
# dei dati e la configurazione e passa al ciclo del gateway; se /data/adb/imou-gw contiene una
# versione aggiornata di gateway.sh usa quella.

SYSTEM_DIR=/system/etc/imou-gw
DATA_DIR=/data/adb/imou-gw

mkdir -p "$DATA_DIR/log"
chmod 700 "$DATA_DIR"

# Gli esempi si ricopiano a ogni avvio, così restano allineati alla ROM; gateway.env nasce dal
# modello solo se manca, mentre go2rtc.yaml lo scrive l'utente perchè contiene credenziali.
for example in gateway.env.example go2rtc.yaml.example; do
    cp -f "$SYSTEM_DIR/$example" "$DATA_DIR/$example"
done
if [ ! -f "$DATA_DIR/gateway.env" ]; then
    cp "$SYSTEM_DIR/gateway.env.example" "$DATA_DIR/gateway.env"
fi
chmod 600 "$DATA_DIR"/*.example "$DATA_DIR/gateway.env"

gateway_script="$SYSTEM_DIR/gateway.sh"
if [ -f "$DATA_DIR/gateway.sh" ]; then
    gateway_script="$DATA_DIR/gateway.sh"
fi

# Il ciclo resta in primo piano: se termina, init riavvia il servizio e con lui go2rtc.
exec /system/bin/sh "$gateway_script"
