package mst2.clusternav;

import java.lang.reflect.*;
import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/** Regional PQ aftermarket camera observer. Never use with parking sensors. */
public final class CameraActivator implements BundleActivator, InvocationHandler, Runnable {
    private static final String VEHICLE = "org.dsi.ifc.generalvehiclestates.DSIGeneralVehicleStates";
    private static final String PARK = "org.dsi.ifc.carparkingsystem.";
    private static final String BASE = "org.dsi.ifc.base.DSIListener";
    private Activator cluster;
    private Object context, reference, service, observer, valid, attribute;
    private boolean stopped, armed;
    private static final boolean AFTERMARKET = false;
    private Object mutedTarget;
    private Field notification;

    public void start(BundleContext ctx) throws Exception {
        cluster = new Activator();
        cluster.start(ctx);
        watch(ctx);
    }

    public synchronized void watch(Object ctx) {
        if (context != null || stopped) return;
        context = ctx;
        Thread worker = new Thread(this, "CameraExit");
        worker.setDaemon(true);
        worker.start();
    }

    private static Object read(Object obj, Class type, String name) throws Exception {
        while (type != null) {
            try {
                Field f = type.getDeclaredField(name);
                f.setAccessible(true);
                return f.get(obj);
            } catch (NoSuchFieldException missing) {
                type = type.getSuperclass();
            }
        }
        throw new NoSuchFieldException(name);
    }

    private void subscribe(String operation) throws Exception {
        Class.forName(VEHICLE).getMethod(operation, new Class[]{Integer.TYPE, Class.forName(BASE)})
            .invoke(service, new Object[]{attribute, observer});
    }

    public void run() {
        try {
            Class api = Class.forName(VEHICLE);
            Class listener = Class.forName(VEHICLE.concat("Listener"));
            Class bc = BundleContext.class;
            for (int i=0; i<90; i++) {
                synchronized (this) {
                    if (stopped) return;
                    reference = bc.getMethod("getServiceReference", new Class[]{String.class})
                        .invoke(context, new Object[]{VEHICLE});
                    if (reference != null) {
                        service = bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                            .invoke(context, new Object[]{reference});
                        if (service != null) {
                            valid = Class.forName(BASE).getField("ATTRVALIDFLAG_VALID").get(null);
                            attribute = api.getField("ATTR_REVERSEGEAR").get(null);
                            observer = Proxy.newProxyInstance(listener.getClassLoader(), new Class[]{listener}, this);
                            subscribe("setNotification");
                            System.out.println("CAM-READY");
                            return;
                        }
                    }
                }
                Thread.sleep(1000);
            }
        } catch (Throwable e) {
            System.out.println("CAM-INACTIVE");
            e.printStackTrace();
        }
    }

    public void stop(BundleContext ctx) throws Exception {
        synchronized (this) {
            stopped = true;
            armed = false;
            if (mutedTarget != null) {
                try {
                    notification.setBoolean(mutedTarget, false);
                } catch (Exception e) {
                    System.out.println("CAM-RESTORE-ERROR");
                }
                mutedTarget = null;
            }
        }
        try {
            if (observer != null) subscribe("clearNotification");
        } finally {
            try {
                if (service != null) BundleContext.class.getMethod("ungetService",
                    new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                    .invoke(ctx, new Object[]{reference});
            } finally {
                if (cluster != null) cluster.stop(ctx);
            }
        }
    }

    public synchronized Object invoke(Object proxy, Method method, Object[] args) {
        String name = method.getName();
        if ("hashCode".equals(name)) return new Integer(System.identityHashCode(proxy));
        if ("equals".equals(name)) return proxy == args[0] ? Boolean.TRUE : Boolean.FALSE;
        if ("toString".equals(name)) return "CameraExit";
        if (stopped || !"updateReverseGear".equals(name)) return null;
        boolean previous = armed;
        armed = false;
        if (!valid.equals(args[1])) return null;
        armed = Boolean.TRUE.equals(args[0]);
        if ((AFTERMARKET && armed && !previous) || (previous && !armed)) {
            try {
                camera(armed);
            } catch (Throwable e) {
                System.out.println("CAM-SKIP");
                e.printStackTrace();
            }
        }
        return null;
    }

    private void camera(boolean entering) throws Exception {
        Class manager = Class.forName("de.vw.mib.asl.framework.internal.framework.ServiceManager");
        Object main = read(null, manager, "eventMain");
        Object dispatcher = Class.forName("de.vw.mib.genericevents.GenericEvents")
            .getMethod("getEventDispatcher", new Class[0]).invoke(main, new Object[0]);
        Method get = dispatcher.getClass().getDeclaredMethod("getTargetEntry", new Class[]{Integer.TYPE});
        get.setAccessible(true);
        Object entry = get.invoke(dispatcher, new Object[]{new Integer(1200000)});
        if (entry == null) return;
        Object target = read(entry, entry.getClass(), "mTarget");
        Class type = target.getClass();
        if (!type.getName().equals("de.vw.mib.asl.internal.car.parkassistence.opsvps.OpsVpsHsmTarget")
            || !Boolean.TRUE.equals(read(target, type, "isRvcLowCoded"))) return;
        if (AFTERMARKET && entering) {
            // Only the once-per-ignition HMI notification. Leave the DSI
            // callback, failure states and diagnostic services untouched.
            Field flag = type.getDeclaredField("pdcFailureNotificationDone");
            flag.setAccessible(true);
            if (flag.getType() != Boolean.TYPE || Modifier.isStatic(flag.getModifiers())
                    || Modifier.isFinal(flag.getModifiers())) return;
            if (!flag.getBoolean(target)) {
                flag.setBoolean(target, true);
                mutedTarget = target;
                notification = flag;
                System.out.println("CAM-AFTERMARKET");
            }
            return;
        }
        Object hsm = read(target, type, "hsm");
        Object current = hsm.getClass().getMethod("getState", new Class[0]).invoke(hsm, new Object[0]);
        System.out.println("CAM-STATE ".concat(String.valueOf(current)));
        if (current != read(target, type, "statePopupOnVps")) return;
        Class content = Class.forName(PARK.concat("DisplayContent"));
        Object none = content.newInstance();
        content.getField("popup").set(none, Class.forName(PARK.concat("DSICarParkingSystem"))
            .getField("POPUP_NONE").get(null));
        Object receiver = read(target, type, "dsiOpsVpsListener");
        Class.forName(PARK.concat("DSICarParkingSystemListener"))
            .getMethod("requestParkingPopup", new Class[]{content}).invoke(receiver, new Object[]{none});
        System.out.println("CAM-REQUEST");
    }
}
