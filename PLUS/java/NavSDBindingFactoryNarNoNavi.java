// PQ Patches experimental PLUS. Keep the NAR compass and operation state.
// Use only on a cluster known to implement the PQ NavSD guidance functions.
package de.vw.mib.bap.mqbpq.navsd.functions;

import de.vw.mib.bap.datatypes.BAPEntity;
import de.vw.mib.bap.mqbpq.common.api.stages.BAPStage;
import de.vw.mib.bap.mqbpq.common.api.stages.BAPStageInitializer;
import de.vw.mib.bap.mqbpq.generated.navsd.NavSDBindingFactory;
import de.vw.mib.bap.mqbpq.generated.navsd.serializer.FunctionList_Status;

public final class NavSDBindingFactoryNarNoNavi implements NavSDBindingFactory {
    private static final class PhoneFunctions extends FunctionList {
        public BAPEntity init(BAPStageInitializer init) {
            FunctionList_Status f = (FunctionList_Status)super.init(init);
            f.fctIdCurrentPositionInfoSupported = false;
            f.fctIdRouteGuidance_StatusSupported = true;
            f.fctIdDistanceToNextManeuverSupported = true;
            f.fctIdManeuverDescriptorSupported = true;
            f.fctIdTurnToInfoSupported = true;
            f.fctIdDistanceTimeToDestinationSupported = true;
            return f;
        }
    }
    public BAPStage createNewFunctionListStage() { return new PhoneFunctions(); }
    public BAPStage createNewFSGOperationStateStage() { return new FSGOperationStateHandlingNarNoNavi(); }
    public BAPStage createNewCompassInfoStage() { return new CompassInfoNarNoNavi(); }
    public BAPStage createNewCurrentPositionInfoStage() { return null; }
    public BAPStage createNewRouteGuidanceStatusStage() { return new RouteGuidanceStatus(); }
    public BAPStage createNewDistanceToNextManeuverStage() { return new DistanceToNextManeuver(); }
    public BAPStage createNewTurnToInfoStage() { return new TurnToInfo(); }
    public BAPStage createNewDistanceTimeToDestinationStage() { return new DistanceTimeToDestination(); }
    public BAPStage createNewManeuverDescriptorStage() { return new ManeuverDescriptor(); }
}
