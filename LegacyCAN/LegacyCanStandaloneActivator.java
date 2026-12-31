package mst2.legacycan;

import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/**
 * Standalone US Nav P0478T Mk5/Red MFD OSGi activator (Bundle 59).
 * Coexists alongside an already-installed mst2-cluster-nav / CameraActivator
 * (Bundle 58) without double-starting or modifying Bundle 58.
 */
public final class LegacyCanStandaloneActivator implements BundleActivator {
    private LegacyCanBapBridge bridge;

    public void start(BundleContext ctx) throws Exception {
        LegacyCanBapBridge.logLine("STANDALONE_ACTIVATOR_START");
        bridge = new LegacyCanBapBridge();
        bridge.start();
    }

    public void stop(BundleContext ctx) throws Exception {
        if (bridge != null) {
            bridge.stop();
            bridge = null;
        }
    }
}
