---
name: reference-hotspot-tethering-a16
description: Hotspot su Android 16 da root: cmd wifi start-softap non attiva DHCP e NAT, si usa TetheringManager.startTethering con l'helper TetherCtl via app_process; configurazione salvata, permessi, formato di dumpsys tethering e battery
metadata:
  type: reference
---

Come la ROM accende e mantiene l'hotspot all'avvio. Toolchain in [[reference-toolchain-debloat]].

## Perchè la ROM non usa `cmd wifi start-softap`
- Nel sorgente AOSP android16-release `Tethering.handleWifiApAction` ignora l'AP in modalità TETHERED quando `isTetheringWithSoftApConfigEnabled()` (`SdkLevel.isAtLeastB()`): un hotspot avviato da `cmd wifi start-softap` (`startTetheredHotspot` senza richiesta) resterebbe senza DHCP nè NAT. Sull'emulatore Google Android 16 QPR2 (`android-36.1` google_apis r4) invece `start-softap` porta comunque `wlan0` in `TetheredState`: il comportamento dipende dalla build del modulo Tethering.
- `TetheringManager.startTethering(TETHERING_WIFI)` funziona in entrambi i casi: Tethering chiama Wi-Fi con la propria richiesta e attiva il servizio IP.
- Nessun comando shell espone il tethering: né Tethering, né `cmd connectivity`, né `cmd wifi`.

## Helper TetherCtl
- Dex in `/system/etc/appliance/tetherctl.dex`, lanciato da root con `CLASSPATH=… app_process /system/bin TetherCtl start [--connector]|stop|status|configure`; solo reflection e `Proxy`, compilato senza android.jar.
- Verificato sull'emulatore Android 16 QPR2 da un servizio init nel dominio su: `configure` riscrive la configurazione, `start` con la strategia A porta `wlan0` in `TetheredState` con indirizzo e upstream, `start --connector` (solo strategia B) anche, `stop` e `status` rispondono.
- Strategia A: contesto di sistema da `ActivityThread.systemMain()` (prima `Looper.prepareMainLooper`), `TetheringManager` e `StartTetheringCallback` (interfaccia, quindi `Proxy`). Strategia B: `ITetheringConnector` da `ServiceManager.getService("tethering")`, richiesta da `TetheringRequest.Builder(...).getParcel()`, pacchetto chiamante `root`, listener `Proxy` con `asBinder()` a un `Binder` vuoto (il listener non può essere nullo: `TetheringService` lo richiama senza controllo; `service call` non può passare un binder).
- Permessi: AppOps non controlla il pacchetto per uid 0, `TETHER_PRIVILEGED` e `NETWORK_STACK` sono concessi a root; `setExemptFromEntitlementCheck(true)`; `net.tethering.noprovisioning=true` è già nel `build.prop` di product.
- `configure`: copia la configurazione salvata con `SoftApConfiguration.Builder(config)`, cambia solo banda (`setBand`, 1 = 2,4 GHz) e `setAutoShutdownEnabled(false)`, la salva con `setSoftApConfiguration`. SSID e password restano quelli di Impostazioni.
- Con `softApConfig` nullo nella richiesta `SoftApManager` usa `WifiApConfigStore.getApConfiguration()`, la configurazione salvata.
- `WifiConfigStoreSoftAp.xml` (`/data/misc/apexdata/com.android.wifi/`) è cifrato solo in modalità NIAP: altrimenti SSID e passphrase sono in chiaro, leggibili da root.

## Formati usati dagli script
- `dumpsys tethering`, sezione "Tether state": righe `<iface> - TetheredState`.
- `dumpsys battery`: `AC powered:`, `USB powered:`, `Wireless powered:`, `Dock powered:` con `true`/`false`.
