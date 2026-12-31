package mst2.legacycan;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.Vector;

/**
 * J9 Foundation 1.1 compatible i.MX6 DSIBAP adapter for US Nav P0478T.
 *
 * Keeps AudioSD (LSG 49) and NavSD (LSG 50) in RunningState without a BAP
 * cluster on the CAN bus, and streams live BAP property updates from Factory
 * Radio/Media/Nav as well as PQ Patches CarPlay and Android Auto cluster
 * stages (mst2-cluster-nav.jar) to J5 A8 over Qnet (/net/J5/tmp/legacy_can.bap).
 *
 * Record format: [0xBA, unit (49/50), port, len (1..72), data[len]]
 */
public final class LegacyCanBapBridge implements InvocationHandler, Runnable {
    private static final String DEFAULT_BAP_PATH = "/net/J5/tmp/legacy_can.bap";
    private static final String JAVA_LOG_PATH = "/tmp/legacy_can_java.log";
    private static final long MAX_FILE_BYTES = 65536L;
    private int emitCount;

    private final String bapPath;
    private volatile boolean stopped;
    private volatile Object originalBap;
    private volatile Object bapProxy;
    private volatile Object bapTarget;
    private volatile Object unit49;
    private volatile Object unit50;
    private volatile boolean attached49;
    private volatile boolean attached50;
    private volatile Object drainJob;
    private final Vector pendingEvents = new Vector();
    private final Object fileLock = new Object();

    public LegacyCanBapBridge() {
        this(DEFAULT_BAP_PATH);
    }

    public LegacyCanBapBridge(String path) {
        this.bapPath = (path != null && path.length() > 0) ? path : DEFAULT_BAP_PATH;
    }

    public void start() {
        Thread worker = new Thread(this, "LegacyCanBapBridge");
        worker.setDaemon(true);
        worker.start();
    }

    public void stop() {
        stopped = true;
        try {
            if (bapTarget != null && originalBap != null) {
                findField(bapTarget.getClass(), "dsibap").set(bapTarget, originalBap);
            }
            if (unit49 != null && originalBap != null) {
                findField(unit49.getClass(), "_service").set(unit49, originalBap);
            }
            if (unit50 != null && originalBap != null) {
                findField(unit50.getClass(), "_service").set(unit50, originalBap);
            }
        } catch (Throwable ignored) {
        }
    }

    public static void logLine(String msg) {
        FileOutputStream fos = null;
        try {
            File f = new File(JAVA_LOG_PATH);
            boolean append = f.exists() && f.length() < 8192L;
            fos = new FileOutputStream(f, append);
            fos.write(msg.concat("\n").getBytes());
            fos.flush();
        } catch (Throwable ignored) {
        } finally {
            if (fos != null) {
                try { fos.close(); } catch (Throwable ignored) {}
            }
        }
    }

    public void run() {
        logLine("BRIDGE_THREAD_START path=".concat(bapPath));
        for (int attempt = 0; !stopped && attempt < 180; attempt++) {
            try {
                if (attachDispatcher()) {
                    System.out.println("LEGACY-BAP-ATTACHED ".concat(bapPath));
                    logLine("ATTACHED both 49+50 attempt=".concat(String.valueOf(attempt)));
                    return;
                }
            } catch (Throwable t) {
                t.printStackTrace();
                if (attempt == 0 || attempt == 10 || attempt == 30) {
                    logLine("ATTACH_ERR attempt=".concat(String.valueOf(attempt)).concat(" ").concat(String.valueOf(t)));
                }
            }
            if (attempt == 5 || attempt == 30) {
                logLine("POLL attempt=".concat(String.valueOf(attempt))
                        .concat(" a49=").concat(String.valueOf(attached49))
                        .concat(" a50=").concat(String.valueOf(attached50)));
            }
            try {
                Thread.sleep(1000L);
            } catch (InterruptedException ie) {
                return;
            }
        }
        logLine("ATTACH_TIMEOUT a49=".concat(String.valueOf(attached49)).concat(" a50=").concat(String.valueOf(attached50)));
    }

    private static Field findField(Class type, String name) throws NoSuchFieldException {
        for (Class c = type; c != null; c = c.getSuperclass()) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException ignored) {
            }
        }
        throw new NoSuchFieldException(name);
    }

    private static Object getField(Object obj, Class type, String name) throws Exception {
        return findField(type, name).get(obj);
    }

    private static Object constant(Class type, String name) throws Exception {
        Field f = findField(type, name);
        return f.get(null);
    }

    private boolean attachDispatcher() throws Exception {
        Class ids = Class.forName("de.vw.mib.bap.internal.dispatcher.BAPEventConstants");
        Class manager = Class.forName("de.vw.mib.asl.framework.internal.framework.ServiceManager");
        Object main = getField(null, manager, "eventMain");
        if (main == null) return false;

        Class ge = Class.forName("de.vw.mib.genericevents.GenericEvents");
        Method getDisp = ge.getMethod("getEventDispatcher", new Class[0]);
        getDisp.setAccessible(true);
        Object dispatcher = getDisp.invoke(main, new Object[0]);
        if (dispatcher == null) return false;

        Class impl = Class.forName("de.vw.mib.genericevents.impl.EventDispatcherImpl");
        Method getEntry = impl.getDeclaredMethod("getTargetEntry", new Class[]{Integer.TYPE});
        getEntry.setAccessible(true);

        Object dispId = findField(ids, "ASL_BAP_DISPATCHER").get(null);
        Object entry = getEntry.invoke(dispatcher, new Object[]{dispId});
        if (entry == null) return false;

        Object target = getField(entry, entry.getClass(), "mTarget");
        if (target == null || !target.getClass().getName().endsWith("BAPDispatcherTarget")) return false;

        Object dsibap = getField(target, target.getClass(), "dsibap");
        Object units = getField(target, target.getClass(), "registeredBAPControlUnits");
        if (dsibap == null || units == null) return false;

        Class api = Class.forName("org.dsi.ifc.bap.DSIBAP");
        if (originalBap == null) {
            originalBap = dsibap;
            bapProxy = Proxy.newProxyInstance(api.getClassLoader(), new Class[]{api}, this);
            bapTarget = target;
            findField(target.getClass(), "dsibap").set(target, bapProxy);
        }

        Method lookup = units.getClass().getMethod("get", new Class[]{Integer.TYPE});
        lookup.setAccessible(true);
        Object ready = constant(api, "BAPSTACKSTATE_READY");
        for (int lsg = 49; lsg <= 50; lsg++) {
            if (lsg == 49 && attached49) continue;
            if (lsg == 50 && attached50) continue;
            Object control = lookup.invoke(units, new Object[]{new Integer(lsg)});
            if (control == null) continue;
            try {
                Field ep = findField(control.getClass(), "_service");
                if (ep.get(control) == originalBap) {
                    ep.set(control, bapProxy);
                }
            } catch (NoSuchFieldException ignored) {
            }
            if (lsg == 49) {
                unit49 = control;
                attached49 = true;
            } else {
                unit50 = control;
                attached50 = true;
            }
            enqueueEvent(new Object[]{new Integer(lsg), ready});
            scheduleDrain();
        }
        return attached49 && attached50;
    }

    private void enqueueEvent(Object[] event) {
        synchronized (pendingEvents) {
            if (pendingEvents.size() < 128) {
                pendingEvents.addElement(event);
            }
        }
    }

    private void scheduleDrain() {
        if (drainJob != null || bapTarget == null) return;
        try {
            Class factory = Class.forName("de.vw.mib.asl.framework.api.framework.ASLFrameworkFactory");
            Method mApi = factory.getMethod("getASLFrameworkAPI", new Class[0]);
            mApi.setAccessible(true);
            Object api = mApi.invoke(null, new Object[0]);
            Method mSvc = api.getClass().getMethod("getServices", new Class[0]);
            mSvc.setAccessible(true);
            Object services = mSvc.invoke(api, new Object[0]);
            Method mSw = services.getClass().getMethod("getASLThreadSwitch", new Class[0]);
            mSw.setAccessible(true);
            Object switcher = mSw.invoke(services, new Object[0]);
            Method enqueue = switcher.getClass().getMethod("enqueue", new Class[]{Runnable.class});
            enqueue.setAccessible(true);
            drainJob = Proxy.newProxyInstance(getClass().getClassLoader(), new Class[]{Runnable.class}, this);
            enqueue.invoke(switcher, new Object[]{drainJob});
        } catch (Throwable t) {
            drainJob = null;
        }
    }

    private void drainEvents() {
        try {
            Class listener = Class.forName("org.dsi.ifc.bap.DSIBAPListener");
            Method state = listener.getMethod("bapStateStatus", new Class[]{Integer.TYPE, Integer.TYPE});
            state.setAccessible(true);
            Method ack = listener.getMethod("acknowledge", new Class[]{Integer.TYPE, Integer.TYPE, Integer.TYPE});
            ack.setAccessible(true);
            for (int i = 0; i < 128; i++) {
                Object[] ev;
                synchronized (pendingEvents) {
                    if (pendingEvents.isEmpty()) break;
                    ev = (Object[]) pendingEvents.elementAt(0);
                    pendingEvents.removeElementAt(0);
                }
                (ev.length == 2 ? state : ack).invoke(bapTarget, ev);
            }
        } catch (Throwable t) {
            t.printStackTrace();
        } finally {
            drainJob = null;
            synchronized (pendingEvents) {
                if (!pendingEvents.isEmpty()) scheduleDrain();
            }
        }
    }

    private void emitProperty(int unit, int port, byte[] data) {
        if (data == null || data.length == 0 || data.length > 240) return;
        synchronized (fileLock) {
            FileOutputStream fos = null;
            try {
                File f = new File(bapPath);
                boolean append = f.exists() && f.length() < MAX_FILE_BYTES;
                fos = new FileOutputStream(f, append);
                byte[] hdr = new byte[]{
                    (byte) 0xBA,
                    (byte) (unit & 0xFF),
                    (byte) (port & 0xFF),
                    (byte) (data.length & 0xFF)
                };
                fos.write(hdr);
                fos.write(data);
                fos.flush();
                emitCount++;
                if (emitCount <= 12 || (emitCount % 50) == 0 || unit == 50 || (unit == 49 && port == 21 && data.length > 20)) {
                    StringBuffer hx = new StringBuffer();
                    int lim = data.length < 12 ? data.length : 12;
                    for (int i = 0; i < lim; i++) {
                        int b = data[i] & 0xFF;
                        if (b < 16) hx.append('0');
                        hx.append(Integer.toHexString(b));
                    }
                    logLine("EMIT #".concat(String.valueOf(emitCount))
                            .concat(" u=").concat(String.valueOf(unit))
                            .concat(" p=").concat(String.valueOf(port))
                            .concat(" len=").concat(String.valueOf(data.length))
                            .concat(" ").concat(hx.toString()));
                }
            } catch (Throwable t) {
                if (emitCount == 0) {
                    logLine("EMIT_ERR ".concat(String.valueOf(t)));
                }
            } finally {
                if (fos != null) {
                    try { fos.close(); } catch (Throwable ignored) {}
                }
            }
        }
    }

    private boolean isForwardedProperty(int unit, int port) {
        if (unit == 49) return port == 21;
        if (unit == 50) {
            return port == 16 || port == 17 || port == 18 ||
                   port == 19 || port == 20 || port == 21 || port == 23;
        }
        return false;
    }

    public Object invoke(Object proxy, Method method, Object[] args) throws Throwable {
        String name = method.getName();
        if (proxy == drainJob && "run".equals(name)) {
            drainEvents();
            return null;
        }
        if ("hashCode".equals(name)) return new Integer(System.identityHashCode(proxy));
        if ("equals".equals(name)) return proxy == args[0] ? Boolean.TRUE : Boolean.FALSE;
        if ("toString".equals(name)) return "LegacyCanBapBridge";

        if (!stopped && args != null && args.length > 0 && args[0] instanceof Integer && method.getReturnType() == Void.TYPE) {
            int lsg = ((Integer) args[0]).intValue();
            if (lsg == 49 || lsg == 50) {
                Class api = Class.forName("org.dsi.ifc.bap.DSIBAP");
                if ("getBAPState".equals(name)) {
                    enqueueEvent(new Object[]{args[0], constant(api, "BAPSTACKSTATE_READY")});
                    scheduleDrain();
                    return null;
                }
                if ("setHMIState".equals(name)) {
                    enqueueEvent(new Object[]{args[0], new Integer(0), constant(api, "ACKNOWLEDGETYPE_SET_HMI_STATE")});
                    scheduleDrain();
                    return null;
                }
                if ("requestByteSequence".equals(name) && args.length >= 4 && args[1] instanceof Integer && args[3] instanceof byte[]) {
                    int fct = ((Integer) args[1]).intValue();
                    int reqType = (args[2] instanceof Integer) ? ((Integer) args[2]).intValue() : -1;
                    if (isForwardedProperty(lsg, fct)) {
                        emitProperty(lsg, fct, (byte[]) args[3]);
                    }
                    Object ackType = null;
                    if (reqType == 10) {
                        String[] arrNames = new String[]{"ACKNOWLEDGETYPE_ARRAY_CHANGED", "ACKNOWLEDGETYPE_BAPARRAY_CHANGED"};
                        for (int i = 0; i < arrNames.length && ackType == null; i++) {
                            try { ackType = constant(api, arrNames[i]); } catch (NoSuchFieldException ignored) {}
                        }
                    } else {
                        ackType = constant(api, "ACKNOWLEDGETYPE_PROPERTY_DATA");
                    }
                    if (ackType != null) {
                        enqueueEvent(new Object[]{args[0], args[1], ackType});
                        scheduleDrain();
                    }
                    return null;
                }
                if ("request".equals(name) && args.length >= 5 && args[1] instanceof Integer && args[4] instanceof Integer) {
                    int fct = ((Integer) args[1]).intValue();
                    int val = ((Integer) args[4]).intValue();
                    if (isForwardedProperty(lsg, fct)) {
                        emitProperty(lsg, fct, new byte[]{(byte) (val & 0xFF)});
                    }
                    enqueueEvent(new Object[]{args[0], args[1], constant(api, "ACKNOWLEDGETYPE_PROPERTY_DATA")});
                    scheduleDrain();
                    return null;
                }
                if ("requestVoid".equals(name) && args.length >= 2) {
                    enqueueEvent(new Object[]{args[0], args[1], constant(api, "ACKNOWLEDGETYPE_PROPERTY_DATA")});
                    scheduleDrain();
                    return null;
                }
            }
        }

        if (originalBap != null) {
            try {
                return method.invoke(originalBap, args);
            } catch (InvocationTargetException e) {
                throw e.getTargetException();
            }
        }
        return null;
    }
}
