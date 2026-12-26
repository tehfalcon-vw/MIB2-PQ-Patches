// PQ Patches experimental PLUS. No factory map database or ASL route state required.
package mst2.clusternav;

import de.vw.mib.asl.framework.api.framework.ASLFrameworkFactory;
import de.vw.mib.bap.mqbab2.navsd.functions.NavState;
import de.vw.mib.bap.mqbpq.navsd.functions.*;

public final class Datapool {
    private static volatile Guidance car;
    public static boolean active() { return NavState.ACTIVE || car != null; }
    public static int mainElement() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.mainElement : g.mainElement; }
    public static int direction() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.direction : g.direction; }
    public static int zLevelGuidance() { return NavState.ACTIVE ? NavState.zLevelGuidance : 0; }
    public static String street() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.street : g.street; }
    public static String sideStreets() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.sideStreets : g.sideStreets; }
    public static int distanceMeters() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.distanceMeters : Math.max(0,g.distanceToManeuver); }
    public static int destinationMeters() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.destinationMeters : Math.max(0,g.distanceToDestination); }
    public static int destinationSeconds() { Guidance g = car; return NavState.ACTIVE || g == null ? NavState.destinationSeconds : (g.remainingSeconds > 0 && g.remainingSeconds < Integer.MAX_VALUE ? (int)g.remainingSeconds : 0); }

    static void publish(final Guidance g) {
        try {
            ASLFrameworkFactory.getASLFrameworkAPI().getServices().getASLThreadSwitch().enqueue(new Runnable() {
                public void run() {
                    boolean active = g.active && !PhoneLink.switchedOff();
                    if (!active && car == null) return;
                    car = active ? g : null;
                    if (NavState.ACTIVE) return;
                    RouteGuidanceStatus.poke();
                    ManeuverDescriptor.poke();
                    DistanceToNextManeuver.poke();
                    TurnToInfo.poke();
                    DistanceTimeToDestination.poke();
                }
            });
        } catch (Throwable t) {
            car = null;
            Activator.log("PLUS guidance queue unavailable");
        }
    }
}
