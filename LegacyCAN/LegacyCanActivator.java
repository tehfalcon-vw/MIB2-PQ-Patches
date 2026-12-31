package mst2.legacycan;

import java.lang.reflect.Method;
import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/**
 * Optional US Nav P0478T Mk5/Red MFD OSGi activator.
 * Must REPLACE (never be registered alongside) CameraActivator/Activator in
 * bundles.properties; chains into whichever PQ Patches activator is present
 * and starts LegacyCanBapBridge for Factory + CarPlay + Android Auto Audio/Nav.
 */
public final class LegacyCanActivator implements BundleActivator {
    private Object delegate;
    private LegacyCanBapBridge bridge;

    public void start(BundleContext ctx) throws Exception {
        String[] candidates = new String[]{
            "mst2.clusternav.CameraActivator",
            "mst2.clusternav.Activator"
        };
        for (int i = 0; i < candidates.length; i++) {
            try {
                Class c = Class.forName(candidates[i]);
                delegate = c.newInstance();
                Method m = c.getMethod("start", new Class[]{BundleContext.class});
                m.invoke(delegate, new Object[]{ctx});
                break;
            } catch (ClassNotFoundException ignored) {
            } catch (Throwable t) {
                t.printStackTrace();
                delegate = null;
                break;
            }
        }
        bridge = new LegacyCanBapBridge();
        bridge.start();
    }

    public void stop(BundleContext ctx) throws Exception {
        try {
            if (bridge != null) {
                bridge.stop();
                bridge = null;
            }
        } finally {
            if (delegate != null) {
                try {
                    Method m = delegate.getClass().getMethod("stop", new Class[]{BundleContext.class});
                    m.invoke(delegate, new Object[]{ctx});
                } finally {
                    delegate = null;
                }
            }
        }
    }
}
