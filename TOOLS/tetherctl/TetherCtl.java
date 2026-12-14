import java.lang.reflect.Constructor;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;

/**
 * Helper di tethering della ROM appliance, eseguito da root con app_process. Su Android 16 il modulo
 * Tethering attiva DHCP e NAT solo per l'hotspot avviato attraverso di lui, quindi qui si chiama
 * TetheringManager invece di `cmd wifi start-softap`; tutto via reflection, senza dipendenze di
 * compilazione da Android. Lo standard output è l'interfaccia verso appliance.sh, che lo registra.
 */
public final class TetherCtl {

    private static final int TETHERING_WIFI = 0;
    private static final long CALLBACK_TIMEOUT_SECONDS = 20;

    private TetherCtl() {
    }

    /** Esegue il comando richiesto ed esce con 0 se riuscito, 2 per uso errato, 1 per errore. */
    public static void main(String[] args) {
        String command = args.length > 0 ? args[0] : "status";
        int exitCode;
        try {
            if ("start".equals(command)) {
                exitCode = args.length > 1 && "--connector".equals(args[1]) ? startConnectorOnly() : start();
            } else if ("stop".equals(command)) {
                exitCode = stop();
            } else if ("configure".equals(command)) {
                exitCode = configure(args);
            } else if ("status".equals(command)) {
                exitCode = status();
            } else {
                System.out.println("uso: TetherCtl start [--connector]|stop|status|configure [--band 2|5|any] [--no-autoshutdown]");
                exitCode = 2;
            }
        } catch (Throwable error) {
            System.out.println("errore: " + rootCause(error));
            exitCode = 1;
        }
        System.exit(exitCode);
    }

    /** Avvia il tethering Wi-Fi con la configurazione salvata: prima TetheringManager, poi il connettore. */
    private static int start() throws Exception {
        Object request = buildWifiRequest();
        try {
            int result = startWithManager(request);
            System.out.println("start A (TetheringManager): " + describeResult(result));
            return result == 0 ? 0 : 1;
        } catch (Throwable error) {
            System.out.println("start A non disponibile: " + rootCause(error));
        }
        startWithConnector(request);
        System.out.println("start B (ITetheringConnector): richiesta inviata");
        return 0;
    }

    /** Solo la strategia B, per diagnosi: l'esito si verifica con dumpsys tethering. */
    private static int startConnectorOnly() throws Exception {
        startWithConnector(buildWifiRequest());
        System.out.println("start B (ITetheringConnector): richiesta inviata");
        return 0;
    }

    /** Ferma il tethering Wi-Fi con la stessa precedenza di start. */
    private static int stop() throws Exception {
        try {
            Object manager = tetheringManager();
            manager.getClass().getMethod("stopTethering", int.class).invoke(manager, TETHERING_WIFI);
            System.out.println("stop A (TetheringManager): richiesta inviata");
            return 0;
        } catch (Throwable error) {
            System.out.println("stop A non disponibile: " + rootCause(error));
        }
        Object connector = tetheringConnector();
        Class<?> listenerType = Class.forName("android.net.IIntResultListener");
        connector.getClass().getMethod("stopTethering", int.class, String.class, String.class, listenerType)
                .invoke(connector, TETHERING_WIFI, "root", null, resultListener(listenerType));
        System.out.println("stop B (ITetheringConnector): richiesta inviata");
        return 0;
    }

    /** Elenca le interfacce in tethering secondo TetheringManager. */
    private static int status() throws Exception {
        Object manager = tetheringManager();
        Object interfaces = manager.getClass().getMethod("getTetheredIfaces").invoke(manager);
        System.out.println("in tethering: " + java.util.Arrays.toString((String[]) interfaces));
        return 0;
    }

    /**
     * Riscrive la configurazione salvata dell'hotspot cambiando solo banda e spegnimento automatico:
     * SSID e password restano quelli impostati dall'utente.
     */
    private static int configure(String[] args) throws Exception {
        Integer band = null;
        boolean disableAutoShutdown = false;
        for (int i = 1; i < args.length; i++) {
            if ("--band".equals(args[i]) && i + 1 < args.length) {
                band = parseBand(args[++i]);
            } else if ("--no-autoshutdown".equals(args[i])) {
                disableAutoShutdown = true;
            }
        }
        Object context = systemContext();
        Object wifiManager = context.getClass().getMethod("getSystemService", String.class).invoke(context, "wifi");
        Object current = wifiManager.getClass().getMethod("getSoftApConfiguration").invoke(wifiManager);
        Class<?> configType = Class.forName("android.net.wifi.SoftApConfiguration");
        Class<?> builderType = Class.forName("android.net.wifi.SoftApConfiguration$Builder");
        Object builder = builderType.getConstructor(configType).newInstance(current);
        if (band != null) {
            builderType.getMethod("setBand", int.class).invoke(builder, band);
        }
        if (disableAutoShutdown) {
            builderType.getMethod("setAutoShutdownEnabled", boolean.class).invoke(builder, false);
        }
        Object updated = builderType.getMethod("build").invoke(builder);
        if (updated.equals(current)) {
            System.out.println("configurazione già conforme");
            return 0;
        }
        Object saved = wifiManager.getClass().getMethod("setSoftApConfiguration", configType)
                .invoke(wifiManager, updated);
        System.out.println("configurazione aggiornata: " + saved);
        return Boolean.TRUE.equals(saved) ? 0 : 1;
    }

    /** Banda di SoftApConfiguration: 2 = 2,4 GHz, 5 = 5 GHz, any = 2,4 e 5 GHz. */
    private static int parseBand(String value) {
        if ("2".equals(value)) {
            return 1;
        }
        if ("5".equals(value)) {
            return 2;
        }
        if ("any".equals(value)) {
            return 3;
        }
        throw new IllegalArgumentException("banda non valida: " + value);
    }

    /** Richiesta di tethering Wi-Fi esente dal controllo dell'operatore, senza configurazione propria. */
    private static Object buildWifiRequest() throws Exception {
        Class<?> builderType = Class.forName("android.net.TetheringManager$TetheringRequest$Builder");
        Object builder = builderType.getConstructor(int.class).newInstance(TETHERING_WIFI);
        builderType.getMethod("setExemptFromEntitlementCheck", boolean.class).invoke(builder, true);
        return builderType.getMethod("build").invoke(builder);
    }

    /** Strategia A: API di sistema TetheringManager con callback; ritorna 0 o il codice d'errore. */
    private static int startWithManager(Object request) throws Exception {
        Object manager = tetheringManager();
        Class<?> callbackType = Class.forName("android.net.TetheringManager$StartTetheringCallback");
        final CountDownLatch done = new CountDownLatch(1);
        final int[] result = {-1};
        Object callback = Proxy.newProxyInstance(callbackType.getClassLoader(), new Class<?>[] {callbackType},
                new InvocationHandler() {
                    @Override
                    public Object invoke(Object proxy, Method method, Object[] arguments) {
                        if ("onTetheringStarted".equals(method.getName())) {
                            result[0] = 0;
                            done.countDown();
                        } else if ("onTetheringFailed".equals(method.getName())) {
                            result[0] = (Integer) arguments[0];
                            done.countDown();
                        }
                        return objectMethodResult(proxy, method, arguments);
                    }
                });
        Executor direct = new Executor() {
            @Override
            public void execute(Runnable command) {
                command.run();
            }
        };
        manager.getClass().getMethod("startTethering", request.getClass(), Executor.class, callbackType)
                .invoke(manager, request, direct, callback);
        if (!done.await(CALLBACK_TIMEOUT_SECONDS, TimeUnit.SECONDS)) {
            throw new IllegalStateException("nessuna risposta da Tethering in " + CALLBACK_TIMEOUT_SECONDS + " s");
        }
        return result[0];
    }

    /**
     * Strategia B: connettore AIDL del servizio "tethering" senza contesto Android. Il listener è un
     * Binder vuoto perchè onResult è oneway: l'esito lo verifica appliance.sh con dumpsys tethering.
     */
    private static void startWithConnector(Object request) throws Exception {
        Object connector = tetheringConnector();
        Object parcel = request.getClass().getMethod("getParcel").invoke(request);
        Class<?> listenerType = Class.forName("android.net.IIntResultListener");
        connector.getClass().getMethod("startTethering", parcel.getClass(), String.class, String.class, listenerType)
                .invoke(connector, parcel, "root", null, resultListener(listenerType));
    }

    /** IIntResultListener che risponde a asBinder con un Binder locale e ignora l'esito. */
    private static Object resultListener(Class<?> listenerType) throws Exception {
        final Object localBinder = Class.forName("android.os.Binder").getConstructor().newInstance();
        return Proxy.newProxyInstance(listenerType.getClassLoader(), new Class<?>[] {listenerType},
                new InvocationHandler() {
                    @Override
                    public Object invoke(Object proxy, Method method, Object[] arguments) {
                        if ("asBinder".equals(method.getName())) {
                            return localBinder;
                        }
                        return objectMethodResult(proxy, method, arguments);
                    }
                });
    }

    /** Risposte dei metodi di Object per i proxy; null per i metodi void delle interfacce Android. */
    private static Object objectMethodResult(Object proxy, Method method, Object[] arguments) {
        if ("hashCode".equals(method.getName())) {
            return System.identityHashCode(proxy);
        }
        if ("equals".equals(method.getName())) {
            return proxy == arguments[0];
        }
        if ("toString".equals(method.getName())) {
            return "TetherCtl$Proxy";
        }
        return null;
    }

    /** TetheringManager dal contesto di sistema, con ripiego sul costruttore e il binder del servizio. */
    private static Object tetheringManager() throws Exception {
        Object context = systemContext();
        Object manager = context.getClass().getMethod("getSystemService", String.class).invoke(context, "tethering");
        if (manager != null) {
            return manager;
        }
        Class<?> managerType = Class.forName("android.net.TetheringManager");
        Constructor<?> constructor = managerType.getConstructor(Class.forName("android.content.Context"),
                java.util.function.Supplier.class);
        final Object binder = serviceBinder("tethering");
        Object supplier = Proxy.newProxyInstance(TetherCtl.class.getClassLoader(),
                new Class<?>[] {java.util.function.Supplier.class}, new InvocationHandler() {
                    @Override
                    public Object invoke(Object proxy, Method method, Object[] arguments) {
                        if ("get".equals(method.getName())) {
                            return binder;
                        }
                        return objectMethodResult(proxy, method, arguments);
                    }
                });
        return constructor.newInstance(context, supplier);
    }

    /** Connettore AIDL del servizio "tethering" ottenuto da ServiceManager. */
    private static Object tetheringConnector() throws Exception {
        Object binder = serviceBinder("tethering");
        if (binder == null) {
            throw new IllegalStateException("servizio tethering non registrato");
        }
        Class<?> stubType = Class.forName("android.net.ITetheringConnector$Stub");
        return stubType.getMethod("asInterface", Class.forName("android.os.IBinder")).invoke(null, binder);
    }

    private static Object serviceBinder(String name) throws Exception {
        return Class.forName("android.os.ServiceManager").getMethod("getService", String.class).invoke(null, name);
    }

    /**
     * Contesto di sistema come lo ottengono gli strumenti root basati su app_process: ActivityThread
     * richiede un Looper principale già preparato.
     */
    private static Object systemContext() throws Exception {
        Class<?> looperType = Class.forName("android.os.Looper");
        if (looperType.getMethod("getMainLooper").invoke(null) == null) {
            looperType.getMethod("prepareMainLooper").invoke(null);
        }
        Class<?> threadType = Class.forName("android.app.ActivityThread");
        Object thread = threadType.getMethod("currentActivityThread").invoke(null);
        if (thread == null) {
            thread = threadType.getMethod("systemMain").invoke(null);
        }
        return threadType.getMethod("getSystemContext").invoke(thread);
    }

    private static String describeResult(int result) {
        return result == 0 ? "avviato" : "fallito, codice TETHER_ERROR " + result;
    }

    private static String rootCause(Throwable error) {
        Throwable cause = error;
        while (cause.getCause() != null) {
            cause = cause.getCause();
        }
        return cause.getClass().getSimpleName() + ": " + cause.getMessage();
    }
}
