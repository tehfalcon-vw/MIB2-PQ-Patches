package mst2.legacycan;

import java.io.File;
import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/**
 * Standalone US Nav P0478T Mk5/Red MFD OSGi activator (Bundle 59).
 * Coexists alongside an already-installed mst2-cluster-nav / CameraActivator
 * (Bundle 58) without double-starting or modifying Bundle 58.
 *
 * Always stays on BOOTCLASSPATH while registered in bundles.properties; if
 * LegacyPQ is disabled (enable flag missing or SD emergency file present),
 * start() returns cleanly as a no-op so Bundle 58 is never disrupted.
 */
public final class LegacyCanStandaloneActivator implements BundleActivator {
    private LegacyCanBapBridge bridge;

    private static boolean isDisabled() {
        if (!new File("/tsd/var/legacy_can.enabled").exists()) {
            return true;
        }
        for (int i = 0; i < 4; i++) {
            String dir = "/media/mp00".concat(Integer.toString(i));
            if (new File(dir.concat("/mst2-cluster-nav-disable")).exists()
                || new File(dir.concat("/legacy-can-disable")).exists()) {
                return true;
            }
        }
        return false;
    }

    public void start(BundleContext ctx) throws Exception {
        if (isDisabled()) {
            LegacyCanBapBridge.logLine("STANDALONE_ACTIVATOR_DISABLED_NOOP");
            return;
        }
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
