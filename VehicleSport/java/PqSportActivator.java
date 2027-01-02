package mst2.pqsport;

import java.io.File;
import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/**
 * Independent OSGi Bundle (Bundle 57) for enabling the PQ Vehicle (CAR) menu
 * and Sport Monitor (Performance Monitor + Lap Timer + Offroad) on MIB2 Standard PQ.
 * Coexists with Bundle 58 (mst2-cluster-nav / Camera) and Bundle 59 (LegacyPQ).
 *
 * Always stays on BOOTCLASSPATH while registered in bundles.properties; if
 * disabled (enable flag missing or SD pq_sport_disable.txt present), start()
 * returns cleanly as a no-op so Bundles 58 and 59 are never disrupted.
 */
public final class PqSportActivator implements BundleActivator {
    private PqSportBridge bridge;

    private static boolean isDisabled() {
        if (!new File("/tsd/var/pq_sport.enabled").exists()) {
            return true;
        }
        for (int i = 0; i < 4; i++) {
            String dir = "/media/mp00".concat(Integer.toString(i));
            if (new File(dir.concat("/pq_sport_disable.txt")).exists()
                || new File(dir.concat("/mst2-cluster-nav-disable")).exists()) {
                return true;
            }
        }
        return false;
    }

    public void start(BundleContext ctx) throws Exception {
        if (isDisabled()) {
            return;
        }
        bridge = new PqSportBridge(ctx);
        bridge.start();
    }

    public void stop(BundleContext ctx) throws Exception {
        if (bridge != null) {
            bridge.stopBridge();
            bridge = null;
        }
    }
}
