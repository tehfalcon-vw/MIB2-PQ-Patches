package mst2.pqsport;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import org.osgi.framework.BundleContext;

/**
 * Enables the Vehicle (CAR) menu and Sport Monitor (CAR_SPORT_DISPLAY +
 * CAR_SPORT_CLOCKWATCH) on MIB2 Standard PQ without flash/JXE modification,
 * VCDS coding, or SWAP FEC 00060400.
 *
 * IBM J9 Foundation 1.1 compatible: no StringBuilder, no autoboxing, no enums.
 */
public final class PqSportBridge implements Runnable {
    private static final String LOG_PATH = "/tmp/pq_sport.log";
    private final BundleContext ctx;
    private volatile boolean stopped;
    private Thread worker;

    public PqSportBridge(BundleContext ctx) {
        this.ctx = ctx;
    }

    public void start() {
        worker = new Thread(this, "PqSportBridge");
        worker.setDaemon(true);
        worker.start();
    }

    public void stopBridge() {
        stopped = true;
    }

    private static void log(String msg) {
        String line = "[PqSport] ".concat(msg);
        System.out.println(line);
        try {
            FileOutputStream fos = new FileOutputStream(new File(LOG_PATH), true);
            try {
                fos.write(line.concat("\n").getBytes("ISO-8859-1"));
            } finally {
                fos.close();
            }
        } catch (Throwable ignored) {}
    }

    private static Field findField(Class cls, String name) throws NoSuchFieldException {
        Class c = cls;
        while (c != null) {
            try {
                Field f = c.getDeclaredField(name);
                f.setAccessible(true);
                return f;
            } catch (NoSuchFieldException e) {
                c = c.getSuperclass();
            }
        }
        throw new NoSuchFieldException(name);
    }

    private static Object getField(Class cls, Object obj, String name) throws Exception {
        return findField(cls, name).get(obj);
    }

    private static int getIntConst(String className, String fieldName) throws Exception {
        Class c = Class.forName(className);
        Field f = findField(c, fieldName);
        return ((Integer) f.get(null)).intValue();
    }

    private static Method findMethod(Class cls, String name, Class[] params) throws NoSuchMethodException {
        Class c = cls;
        while (c != null) {
            try {
                Method m = c.getDeclaredMethod(name, params);
                m.setAccessible(true);
                return m;
            } catch (NoSuchMethodException e) {
                c = c.getSuperclass();
            }
        }
        throw new NoSuchMethodException(name);
    }

    public void run() {
        try {
            log("Starting PqSportBridge (Bundle 57)");
            // Wait for ServiceManager.configManagerDiag and eventMain to initialize.
            Class sm = null;
            Object cfg = null;
            Object eventMain = null;
            for (int i = 0; i < 120 && !stopped; i++) {
                try {
                    sm = Class.forName("de.vw.mib.asl.framework.internal.framework.ServiceManager");
                    cfg = getField(sm, null, "configManagerDiag");
                    eventMain = getField(sm, null, "eventMain");
                    if (cfg != null && eventMain != null) break;
                } catch (Throwable ignored) {}
                Thread.sleep(500);
            }
            if (stopped || cfg == null || eventMain == null) {
                log("Timed out waiting for ServiceManager");
                return;
            }

            // 1. Enable Vehicle menu + Sport HMI feature flags in ConfigurationManagerDiag.
            enableFeatureFlag(cfg, "FEAT_IS_SYSTEM_CAR_CONTEXT");
            enableFeatureFlag(cfg, "FEAT_IS_CAR_SPORT");
            enableFeatureFlag(cfg, "FEAT_IS_CAR_OFFROAD_CONTEXT_SHOWN_IN_MAIN_MENU");

            // 2. Enable SportHMI flag in IPersistableEarlyData (AslTargetStartup).
            enableEarlyDataSport();

            // Wait for Car domain targets to register on the event dispatcher.
            for (int i = 0; i < 40 && !stopped; i++) {
                if (getTarget(eventMain, getIntConst("de.vw.mib.asl.api.car.ASLCarTargetIds", "ASL_CAR_SPORT_HMI_TARGET")) != null) {
                    break;
                }
                Thread.sleep(500);
            }
            if (stopped) return;

            // Wait a few seconds so AslTargetSWaP finishes its persisted SWaP check before we override.
            Thread.sleep(5000);
            if (stopped) return;

            // 3. Re-assert feature flags & early data after startup settles.
            enableFeatureFlag(cfg, "FEAT_IS_SYSTEM_CAR_CONTEXT");
            enableFeatureFlag(cfg, "FEAT_IS_CAR_SPORT");
            enableEarlyDataSport();

            // 4. Ensure Car_Function_Adaptations_Gen2 cache has DISPLAY_SPORTHMI + DISPLAY_BOARD_COMPUTER.
            patchMenuAdaptationCache();

            // 5. Ensure CAR_DOMAIN_AVAILABLE=1 and LAST_CAR_PQ_VIEW_PERSISTENCE is defined.
            ensureCarDatapoolDefaults();

            // 6. Unlock ASLTargetSportHmi via ASL_CAR_SPORT_SWAP_CODED=true (no SWAP FEC needed).
            triggerSportSwapCoded(eventMain);

            // 7. Publish Sport / Kombi / VehicleStates CarViewOptions so Sport Monitor tubes are enabled.
            publishSportViewOptions();

            // 8. Start watcher for Home Screen Vehicle tile (Fd/Fds + Sgm) AND Sport availability guard.
            inspectMainMenu(eventMain);

            // 9. Re-assert Sport SWaP + ViewOptions at 15s and 30s in case real-hardware
            //    AslTargetSWaP or bap.car finishes late and clears SPORT_EXISTENT.
            int[] reassertDelays = new int[]{10000, 15000};
            for (int ri = 0; ri < reassertDelays.length && !stopped; ri++) {
                Thread.sleep(reassertDelays[ri]);
                if (stopped) return;
                patchMenuAdaptationCache();
                triggerSportSwapCoded(eventMain);
                publishSportViewOptions();
            }

            log("PqSportBridge initialization complete");
        } catch (Throwable t) {
            log("Error: ".concat(String.valueOf(t)));
            t.printStackTrace();
        }
    }

    private void enableFeatureFlag(Object cfg, String flagName) {
        try {
            int flagId = -1;
            String[] flagClasses = {
                "de.vw.mib.configuration.ConfigurationManagerDiag",
                "de.vw.mib.configuration.ConfigurationManager",
                "de.vw.mib.configuration.internal.generated.ConfigurationManagerGenerated",
                "de.vw.mib.configuration.internal.generated.FeatureFlags",
                cfg.getClass().getName()
            };
            for (int i = 0; i < flagClasses.length && flagId < 0; i++) {
                try {
                    flagId = getIntConst(flagClasses[i], flagName);
                } catch (Throwable ignored) {}
            }
            if (flagId < 0) {
                // Also search implemented interfaces of cfg.
                Class[] ifaces = cfg.getClass().getInterfaces();
                for (int i = 0; i < ifaces.length && flagId < 0; i++) {
                    try {
                        flagId = getIntConst(ifaces[i].getName(), flagName);
                    } catch (Throwable ignored) {}
                }
            }
            if (flagId < 0) {
                log("Flag ".concat(flagName).concat(" constant not found"));
                return;
            }
            Method isSet = findMethod(cfg.getClass(), "isFeatureFlagSet", new Class[]{Integer.TYPE});
            boolean before = ((Boolean) isSet.invoke(cfg, new Object[]{new Integer(flagId)})).booleanValue();
            if (!before) {
                Method setFlag = findMethod(cfg.getClass(), "setFeatureFlagValue", new Class[]{Integer.TYPE, Boolean.TYPE});
                setFlag.invoke(cfg, new Object[]{new Integer(flagId), Boolean.TRUE});
                boolean mid = ((Boolean) isSet.invoke(cfg, new Object[]{new Integer(flagId)})).booleanValue();
                if (!mid) {
                    // Static (non-runtime) feature flag: flip bit directly in packedFeatureFlagValues in RAM.
                    try {
                        Object pff = getField(cfg.getClass(), cfg, "packedFeatureFlagValues");
                        if (pff instanceof byte[]) {
                            byte[] arr = (byte[]) pff;
                            int bi = flagId >> 3;
                            if (bi >= 0 && bi < arr.length) {
                                arr[bi] = (byte) (arr[bi] | (1 << (flagId & 7)));
                            }
                        } else if (pff instanceof int[]) {
                            int[] arr = (int[]) pff;
                            int ii = flagId >> 5;
                            if (ii >= 0 && ii < arr.length) {
                                arr[ii] = arr[ii] | (1 << (flagId & 31));
                            }
                        } else if (pff instanceof long[]) {
                            long[] arr = (long[]) pff;
                            int li = flagId >> 6;
                            if (li >= 0 && li < arr.length) {
                                arr[li] = arr[li] | (1L << (flagId & 63));
                            }
                        } else if (pff instanceof boolean[]) {
                            boolean[] arr = (boolean[]) pff;
                            if (flagId >= 0 && flagId < arr.length) {
                                arr[flagId] = true;
                            }
                        } else {
                            log("packedFeatureFlagValues type=".concat(pff != null ? pff.getClass().getName() : "null"));
                        }
                    } catch (Throwable pt) {
                        log("packedFeatureFlagValues err: ".concat(String.valueOf(pt)));
                    }
                }
            }
            boolean after = ((Boolean) isSet.invoke(cfg, new Object[]{new Integer(flagId)})).booleanValue();
            log("Flag ".concat(flagName).concat("(").concat(Integer.toString(flagId)).concat("): ")
                .concat(String.valueOf(before)).concat(" -> ").concat(String.valueOf(after)));
        } catch (Throwable t) {
            log("Flag ".concat(flagName).concat(" error: ").concat(String.valueOf(t)));
        }
    }

    private void enableEarlyDataSport() {
        try {
            Class startup = Class.forName("de.vw.mib.asl.framework.internal.startupv7r.AslTargetStartup");
            Object inst = getField(startup, null, "aslTargetStartupInstance");
            if (inst == null) {
                log("AslTargetStartup instance null");
                return;
            }
            // Try common earlyData field names on AslTargetStartup or PersistenceApi.
            Object early = null;
            String[] names = {"earlyData", "persistableEarlyData", "mEarlyData"};
            for (int i = 0; i < names.length && early == null; i++) {
                try { early = getField(inst.getClass(), inst, names[i]); } catch (Throwable ignored) {}
            }
            if (early == null) {
                try {
                    Class pf = Class.forName("de.vw.mib.asl.framework.api.persistence.ASLPersistenceFactory");
                    Object api = findMethod(pf, "getPersistenceApi", new Class[0]).invoke(null, new Object[0]);
                    early = findMethod(api.getClass(), "getPersistableEarlyData", new Class[0]).invoke(api, new Object[0]);
                } catch (Throwable ignored) {}
            }
            if (early != null) {
                Method getM = findMethod(early.getClass(), "getSportHMIEnabled", new Class[0]);
                Method setM = findMethod(early.getClass(), "setSportHMIEnabled", new Class[]{Boolean.TYPE});
                boolean before = ((Boolean) getM.invoke(early, new Object[0])).booleanValue();
                setM.invoke(early, new Object[]{Boolean.TRUE});
                boolean after = ((Boolean) getM.invoke(early, new Object[0])).booleanValue();
                log("EarlyData.sportHMIEnabled: ".concat(String.valueOf(before)).concat(" -> ").concat(String.valueOf(after)));
            } else {
                log("EarlyData not found");
            }
        } catch (Throwable t) {
            log("EarlyData error: ".concat(String.valueOf(t)));
        }
    }

    private Object getTarget(Object eventMain, int targetId) {
        try {
            Object disp = findMethod(eventMain.getClass(), "getEventDispatcher", new Class[0]).invoke(eventMain, new Object[0]);
            try {
                return findMethod(disp.getClass(), "getTarget", new Class[]{Integer.TYPE})
                    .invoke(disp, new Object[]{new Integer(targetId)});
            } catch (Throwable t) {
                Object entry = findMethod(disp.getClass(), "getTargetEntry", new Class[]{Integer.TYPE})
                    .invoke(disp, new Object[]{new Integer(targetId)});
                if (entry == null) return null;
                return getField(entry.getClass(), entry, "mTarget");
            }
        } catch (Throwable ignored) {
            return null;
        }
    }

    private void patchMenuAdaptationCache() {
        try {
            Class owner = Class.forName("de.vw.mib.asl.framework.internal.diagnosis.api.impl.DiagnosisServicesProvider");
            Class idType = Class.forName("de.vw.mib.asl.framework.internal.diagnosis.config.util.Identifier");
            Constructor ctor = idType.getDeclaredConstructor(new Class[]{Integer.TYPE, Long.TYPE});
            ctor.setAccessible(true);
            Object id = ctor.newInstance(new Object[]{new Integer(28442848), new Long(101L)});
            Object services = getField(owner, null, "services");
            Object api = getField(services.getClass(), services, "adaptionApi");
            Object provider = getField(api.getClass(), api, "diagnosisDataProvider");
            Object cache = getField(provider.getClass(), provider, "mapDiagnosisIdentifier2CachedData");
            Object record = findMethod(cache.getClass(), "get", new Class[]{Object.class}).invoke(cache, new Object[]{id});
            if (record != null) {
                byte[] mData = (byte[]) getField(record.getClass(), record, "mData");
                if (mData != null && mData.length >= 53) {
                    int before10 = mData[10] & 0xFF;
                    int before52 = mData[52] & 0xFF;
                    mData[10] = (byte) (before10 | 0x05); // DISPLAY_BOARD_COMPUTER + OVER_THRESHOLD_HIGH
                    mData[52] = (byte) (before52 | 0x05); // DISPLAY_SPORTHMI + OVER_THRESHOLD_HIGH
                    log("CarFuncAdap cache patched: b10=".concat(Integer.toHexString(before10))
                        .concat("->").concat(Integer.toHexString(mData[10] & 0xFF))
                        .concat(" b52=").concat(Integer.toHexString(before52))
                        .concat("->").concat(Integer.toHexString(mData[52] & 0xFF)));
                }
            } else {
                log("CarFuncAdap (28442848/101) not in cache yet");
            }
        } catch (Throwable t) {
            log("CarFuncAdap patch note: ".concat(String.valueOf(t)));
        }
    }

    private void ensureCarDatapoolDefaults() {
        try {
            Class target = Class.forName("de.vw.mib.asl.framework.internal.framework.AbstractASLTarget");
            Method writeInt = findMethod(target, "writeIntegerToDatapool", new Class[]{Integer.TYPE, Integer.TYPE});
            Method writeBool = findMethod(target, "writeBooleanToDatapool", new Class[]{Integer.TYPE, Boolean.TYPE});

            int carDomainProp = getIntConst("generated.de.vw.mib.asl.internal.system.ASLSystemPropertyManager", "CAR_DOMAIN_AVAILABLE");
            int carDomainAvail = getIntConst("generated.de.vw.mib.asl.internal.system.ASLSystemPropertyManager", "CAR_DOMAIN_AVAILABLE__C1_AVAILABLE");
            writeInt.invoke(null, new Object[]{new Integer(carDomainProp), new Integer(carDomainAvail)});

            int lastViewProp = getIntConst("generated.de.vw.mib.asl.internal.car.ASLCarPropertyManager", "LAST_CAR_PQ_VIEW_PERSISTENCE");
            int offroadVal = getIntConst("generated.de.vw.mib.asl.internal.car.ASLCarPropertyManager", "LAST_CAR_PQ_VIEW_PERSISTENCE__C2_OFFROAD");
            writeInt.invoke(null, new Object[]{new Integer(lastViewProp), new Integer(offroadVal)});

            int powerAvail = getIntConst("generated.de.vw.mib.asl.internal.car.sport.ASLCarSportPropertyManager", "POWER_INSTRUMENT_AVAILABLE");
            int turboEquip = getIntConst("generated.de.vw.mib.asl.internal.car.sport.ASLCarSportPropertyManager", "TURBO_CHARGER_EQUIPPED");
            writeBool.invoke(null, new Object[]{new Integer(powerAvail), Boolean.TRUE});
            writeBool.invoke(null, new Object[]{new Integer(turboEquip), Boolean.TRUE});

            // Also publish Car Main Menu visibility flags to ModelDatapool (for FlowListMenu Fd.jxe)!
            String[] cfgProps = new String[]{
                "CAR_OFFROAD_CONTEXT_SHOWN_IN_MAIN_MENU",
                "OFFROAD_CONTEXT_SHOWN_IN_MAIN_MENU"
            };
            for (int i = 0; i < cfgProps.length; i++) {
                try {
                    int pid = getIntConst("generated.de.vw.mib.asl.internal.configuration.ASLConfigurationPropertyManager", cfgProps[i]);
                    writeBool.invoke(null, new Object[]{new Integer(pid), Boolean.TRUE});
                    log("Published ASLConfigurationPropertyManager.".concat(cfgProps[i]).concat("(").concat(Integer.toString(pid)).concat(")=true"));
                } catch (Throwable ignored) {}
            }
            log("Datapool defaults published (CAR_DOMAIN_AVAILABLE=1, LAST_CAR_PQ_VIEW=OFFROAD, SPORT instruments=true)");
        } catch (Throwable t) {
            log("Datapool defaults error: ".concat(String.valueOf(t)));
        }
    }

    private void triggerSportSwapCoded(Object eventMain) {
        try {
            int sportTargetId = getIntConst("de.vw.mib.asl.api.car.ASLCarTargetIds", "ASL_CAR_SPORT_HMI_TARGET");
            int swapEventId = getIntConst("de.vw.mib.asl.api.car.ASLCarServiceIds", "ASL_CAR_SPORT_SWAP_CODED");
            Object sportTarget = getTarget(eventMain, sportTargetId);
            log("ASLTargetSportHmi(".concat(Integer.toString(sportTargetId)).concat(")=")
                .concat(sportTarget != null ? sportTarget.getClass().getName() : "null"));

            Object factory = findMethod(eventMain.getClass(), "getEventFactory", new Class[0]).invoke(eventMain, new Object[0]);
            Object ev = findMethod(factory.getClass(), "newEvent", new Class[]{Integer.TYPE})
                .invoke(factory, new Object[]{new Integer(swapEventId)});
            findMethod(ev.getClass(), "setBoolean", new Class[]{Integer.TYPE, Boolean.TYPE})
                .invoke(ev, new Object[]{new Integer(0), Boolean.TRUE});
            findMethod(ev.getClass(), "setReceiverTargetId", new Class[]{Integer.TYPE})
                .invoke(ev, new Object[]{new Integer(sportTargetId)});
            Object disp = findMethod(eventMain.getClass(), "getEventDispatcher", new Class[0]).invoke(eventMain, new Object[0]);
            findMethod(disp.getClass(), "sendSafe", new Class[]{Class.forName("de.vw.mib.genericevents.EventGeneric")})
                .invoke(disp, new Object[]{ev});
            log("Sent ASL_CAR_SPORT_SWAP_CODED(".concat(Integer.toString(swapEventId))
                .concat(")=true to ").concat(Integer.toString(sportTargetId)));
        } catch (Throwable t) {
            log("triggerSportSwapCoded error: ".concat(String.valueOf(t)));
        }
    }

    private void publishSportViewOptions() {
        try {
            Class lmCls = Class.forName("generated.de.vw.mib.asl.internal.ListManager");
            Method getList = findMethod(lmCls, "getGenericASLList", new Class[]{Integer.TYPE});

            // 1. Update List 10816 (Car.BordComputer.FunctionExistence_CarMain)
            //    & List 10817 (Car.BordComputer.FunctionAvailability_CarMain)
            //    These directly control the Vehicle -> Selection popup (Driving data, Offroad, Sport, etc.)!
            int[] mainLists = new int[]{10816, 10817};
            for (int li = 0; li < mainLists.length; li++) {
                int listId = mainLists[li];
                Object list = getList.invoke(null, new Object[]{new Integer(listId)});
                if (list == null) continue;
                int sz = ((Integer) findMethod(list.getClass(), "getSize", new Class[0]).invoke(list, new Object[0])).intValue();
                log("List ".concat(Integer.toString(listId)).concat(" size=").concat(Integer.toString(sz)));
                if (sz > 0) {
                    Object[] arr = new Object[sz];
                    for (int i = 0; i < sz; i++) {
                        Object row = findMethod(list.getClass(), "getRowItem", new Class[]{Integer.TYPE})
                            .invoke(list, new Object[]{new Integer(i)});
                        if (row != null) {
                            Field[] rfs = row.getClass().getDeclaredFields();
                            for (int f = 0; f < rfs.length; f++) {
                                rfs[f].setAccessible(true);
                                if (rfs[f].getType() == Boolean.TYPE) {
                                    rfs[f].setBoolean(row, true);
                                } else if (rfs[f].getType() == Integer.TYPE) {
                                    rfs[f].setInt(row, 0);
                                }
                            }
                            arr[i] = row;
                        }
                    }
                    findMethod(list.getClass(), "updateList", new Class[]{Object[].class})
                        .invoke(list, new Object[]{arr});
                    log("Updated List ".concat(Integer.toString(listId)).concat(" FunctionState rows -> true"));
                }
            }

            // 2. Set Sport existent in ASLCarContainer / ASLCarPropertyManager!
            Class fids = Class.forName("de.vw.mib.asl.internal.car.viewoption.FunctionIds");
            int[] existSport = (int[]) findField(fids, "EXISTENT_SPORT").get(null);
            int sportIdx = existSport[0];
            Class absTarget = Class.forName("de.vw.mib.asl.framework.internal.framework.AbstractASLTarget");
            Method writeBool = findMethod(absTarget, "writeBooleanToDatapool", new Class[]{Integer.TYPE, Boolean.TYPE});
            Class carPm = Class.forName("generated.de.vw.mib.asl.internal.car.ASLCarPropertyManager");
            // Enable SPORT_EXISTENT, OFFROAD_EXISTENT, and BORD_COMPUTER_EXISTENT in ASLCarPropertyManager.
            // Keep OFFROAD_PQ_ENABLED false so Vehicle opens with the Selection popup (Driving data + Sport + Offroad).
            String[] enableProps = new String[]{
                "SPORT_EXISTENT",
                "OFFROAD_EXISTENT",
                "BORD_COMPUTER_EXISTENT",
                "EXISTENT__BORD_COMPUTER_TRIP",
                "EXISTENT__BORD_COMPUTER_LONGTERM",
                "EXISTENT__BORD_COMPUTER_FUELCYCLE"
            };
            for (int i = 0; i < enableProps.length; i++) {
                try {
                    int pid = getIntConst("generated.de.vw.mib.asl.internal.car.ASLCarPropertyManager", enableProps[i]);
                    writeBool.invoke(null, new Object[]{new Integer(pid), Boolean.TRUE});
                } catch (Throwable ignored) {}
            }
            log("Enabled SPORT_EXISTENT + OFFROAD_EXISTENT + BORD_COMPUTER_EXISTENT in ASLCarPropertyManager");

            // 3. Also update List 10126 (Car.FunctionAvailable) for EXISTENT_SPORT and EXISTENT_OFFROAD (if present).
            Object list = getList.invoke(null, new Object[]{new Integer(10126)});
            if (list != null) {
                String[] fidNames = new String[]{"EXISTENT_SPORT", "EXISTENT_OFFROAD", "EXISTENT_OFFROAD_DISPLAY"};
                for (int fi = 0; fi < fidNames.length; fi++) {
                    try {
                        Object fv = findField(fids, fidNames[fi]).get(null);
                        int idx = (fv instanceof int[]) ? ((int[]) fv)[0] : ((Integer) fv).intValue();
                        Object item = findMethod(list.getClass(), "getRowItem", new Class[]{Integer.TYPE})
                            .invoke(list, new Object[]{new Integer(idx)});
                        if (item != null) {
                            findField(item.getClass(), "functionAvailable").setBoolean(item, true);
                            findField(item.getClass(), "functionReason").setInt(item, 0);
                            findMethod(list.getClass(), "updateListItem", new Class[]{Integer.TYPE, Object.class})
                                .invoke(list, new Object[]{new Integer(idx), item});
                            log("Updated List 10126[".concat(Integer.toString(idx)).concat("] (").concat(fidNames[fi]).concat(") -> available=true"));
                        }
                    } catch (Throwable ignored) {}
                }
            }
        } catch (Throwable t) {
            Throwable cause = t instanceof java.lang.reflect.InvocationTargetException
                ? ((java.lang.reflect.InvocationTargetException) t).getTargetException() : t;
            log("publishSportViewOptions note: ".concat(String.valueOf(cause)));
        }
    }

    private void inspectMainMenu(Object eventMain) {
        try {
            Class bc = Class.forName("org.osgi.framework.BundleContext");
            Object dref = bc.getMethod("getServiceReference", new Class[]{String.class})
                .invoke(ctx, new Object[]{"de.vw.mib.cio.CioDictionary"});
            Object fref = bc.getMethod("getServiceReference", new Class[]{String.class})
                .invoke(ctx, new Object[]{"de.vw.mib.cio.CioFactory"});
            if (dref == null || fref == null) {
                log("CioDictionary or CioFactory service missing");
                return;
            }
            Object dict = bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                .invoke(ctx, new Object[]{dref});
            Object factory = bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                .invoke(ctx, new Object[]{fref});
            Method getCios = findMethod(dict.getClass(), "getCioIntents", new Class[]{String.class});

            // 1. Find ShowContent [HMI_CAR] CIO.
            Object showCarCio = null;
            Object[] sc = (Object[]) getCios.invoke(dict, new Object[]{"ShowContent"});
            if (sc != null) {
                for (int i = 0; i < sc.length; i++) {
                    if (sc[i] == null) continue;
                    String usage = String.valueOf(findMethod(sc[i].getClass(), "getUsage", new Class[0]).invoke(sc[i], new Object[0]));
                    if ("HMI_CAR".equals(usage)) {
                        showCarCio = sc[i];
                        break;
                    }
                }
            }
            if (showCarCio == null) {
                log("ShowContent [HMI_CAR] CIO not found");
                return;
            }

            // 2. Check if CarButton is already in MenuAction.
            Object[] ma = (Object[]) getCios.invoke(dict, new Object[]{"MenuAction"});
            if (ma != null) {
                for (int i = 0; i < ma.length; i++) {
                    if (ma[i] == null) continue;
                    String iname = String.valueOf(findMethod(ma[i].getClass(), "getCioIntentName", new Class[0]).invoke(ma[i], new Object[0]));
                    if ("CarButton".equals(iname)) {
                        log("CarButton already registered in MenuAction");
                        return;
                    }
                }
            }

            // 3. Get native OEM Vehicle menu icon visualization ID from CarCioVisualizationService.
            Class visCls = Class.forName("generated.de.vw.mib.car.appui.internal.CarCioVisualizationService");
            Object visObj = findField(visCls, "V_MENU_ACTION__VISUALIZATION_CAR_MENU_BUTTON").get(null);
            long visId = (visObj instanceof Long) ? ((Long) visObj).longValue() : ((Integer) visObj).longValue();
            log("CarMenuButton visualizationId=".concat(Long.toString(visId)));

            // 4. Register native Vehicle Home Screen tile via CioFactory.createAndRegisterCio(CioIntentDefinition, CioExecutor)!
            final Object targetShowCar = showCarCio;
            final long carVisId = visId;
            Object dispRef = bc.getMethod("getServiceReference", new Class[]{String.class})
                .invoke(ctx, new Object[]{"de.vw.mib.cio.CioDispatcher"});
            final Object cioDispatcher = dispRef != null
                ? bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                    .invoke(ctx, new Object[]{dispRef})
                : null;

            Class defCls = Class.forName("de.vw.mib.cio.app.framework.CioIntentDefinition");
            Class execCls = Class.forName("de.vw.mib.cio.CioExecutor");
            Object execProxy = Proxy.newProxyInstance(execCls.getClassLoader(), new Class[]{execCls}, new InvocationHandler() {
                public Object invoke(Object p, Method m, Object[] a) throws Throwable {
                    String n = m.getName();
                    if ("onCioIntentRegistration".equals(n)) {
                        return Boolean.FALSE;
                    }
                    if ("execute".equals(n) && cioDispatcher != null) {
                        log("Vehicle Home tile tapped -> dispatching ShowContent [HMI_CAR]");
                        findMethod(cioDispatcher.getClass(), "dispatch", new Class[]{Class.forName("de.vw.mib.cio.CioIntent")})
                            .invoke(cioDispatcher, new Object[]{targetShowCar});
                        return null;
                    }
                    Class rt = m.getReturnType();
                    if (rt == Boolean.TYPE) return Boolean.TRUE;
                    if (rt == Integer.TYPE) return new Integer(0);
                    if (rt == Long.TYPE) return new Long(0L);
                    return null;
                }
            });
            // Register Vehicle tile for BOTH FlowListMenuAction (VW Home carousel Fd.jxe) and GridMenuAction!
            String[] usages = new String[]{"FlowListMenuAction", "GridMenuAction"};
            Method createAndReg = findMethod(factory.getClass(), "createAndRegisterCio",
                new Class[]{defCls, execCls});
            for (int ui = 0; ui < usages.length; ui++) {
                final String uName = usages[ui];
                Object defProxy = Proxy.newProxyInstance(defCls.getClassLoader(), new Class[]{defCls}, new InvocationHandler() {
                    public Object invoke(Object p, Method m, Object[] a) throws Throwable {
                        String n = m.getName();
                        if ("getAppName".equals(n) || "getAppInstanceName".equals(n)) return "Car";
                        if ("getCioName".equals(n) || "getCioIntentClassName".equals(n)) return "MenuAction";
                        if ("getIntentName".equals(n) || "getCioIntentName".equals(n)) return "CarButton";
                        if ("getUsage".equals(n)) return uName;
                        if ("getActionId".equals(n)) return new Integer(0);
                        if ("getRank".equals(n)) return new Integer(-1);
                        if ("getFeatureFlagId".equals(n)) return new Integer(374);
                        if ("getCioVisualizationNames".equals(n)) return new String[]{"VisualizationCarMenuButton"};
                        if ("isForwardingCioIntent".equals(n)) return Boolean.FALSE;
                        if ("getForwardedCioIntentClassName".equals(n) || "getForwardedUsageName".equals(n)) return null;
                        Class rt = m.getReturnType();
                        if (rt == Boolean.TYPE) return Boolean.FALSE;
                        if (rt == Integer.TYPE) return new Integer(0);
                        if (rt == Long.TYPE) return new Long(0L);
                        if (rt == String[].class) return new String[0];
                        if (rt == String.class) return "";
                        return null;
                    }
                });
                createAndReg.invoke(factory, new Object[]{defProxy, execProxy});
            }
            // Watch DesktopManagerImpl (DesktopDiag) for live FlowListMenu (Fd/Fds) and GridMenu (Sgm)!
            // Start watcher even if DesktopDiag is unavailable so telemetry + Sport re-assertion always run.
            Object desktop = null;
            Object deskRef = bc.getMethod("getServiceReference", new Class[]{String.class})
                .invoke(ctx, new Object[]{"de.vw.mib.viewmanager.DesktopDiag"});
            if (deskRef != null) {
                desktop = bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                    .invoke(ctx, new Object[]{deskRef});
            }
            startFlowListMenuWatcher(desktop, eventMain);
        } catch (Throwable t) {
            Throwable cause = t instanceof java.lang.reflect.InvocationTargetException
                ? ((java.lang.reflect.InvocationTargetException) t).getTargetException() : t;
            log("inspectMainMenu note: ".concat(String.valueOf(cause)));
            if (cause != null) cause.printStackTrace();
        }
    }

    private void startFlowListMenuWatcher(final Object desktop, final Object eventMain) {
        Thread wt = new Thread(new Runnable() {
            public void run() {
                Object[] lastItems = new Object[3];
                String[] suffixes = new String[]{".Fd", ".Sgm", ".Fds"};
                String[] fields = new String[]{
                    "transformContainerFlowListListItemCarCloneMaster",
                    "gridMenuPlateWidgetListCarCloneMaster",
                    "transformContainerFlowList2ListItemCarCloneMaster"
                };
                String[] tags = new String[]{"Fd", "Sgm", "Fds"};
                int sportCheckTick = 0;
                while (!stopped) {
                    try {
                        if (desktop != null) {
                            for (int i = 0; i < suffixes.length; i++) {
                                Object view = findViewInGraph(desktop, suffixes[i], new java.util.Vector(), 5);
                                if (view != null) {
                                    boolean needEnable = (lastItems[i] == null);
                                    if (!needEnable) {
                                        try {
                                            boolean vis = ((Boolean) findMethod(lastItems[i].getClass(), "is_visible", new Class[0])
                                                .invoke(lastItems[i], new Object[0])).booleanValue();
                                            if (!vis) needEnable = true;
                                        } catch (Throwable ignored) {
                                            needEnable = true;
                                        }
                                    }
                                    if (needEnable) {
                                        lastItems[i] = enableCarTileInView(view, fields[i], tags[i]);
                                    }
                                } else {
                                    lastItems[i] = null;
                                }
                            }
                        }
                        // Poll live PQ35 CAN telemetry bridged from J5 M30 (0x35B coolant, 0x555 oil, 0x3C3 steer).
                        pollJ5Telemetry(eventMain);
                        // Every ~2s, verify List 10126[140] (EXISTENT_SPORT) wasn't cleared by AslTargetSWaP / bap.car.
                        sportCheckTick++;
                        if ((sportCheckTick & 7) == 0) {
                            if (!isSportFunctionAvailable()) {
                                log("Sport availability was cleared by HMI/SWaP; re-asserting");
                                triggerSportSwapCoded(eventMain);
                                publishSportViewOptions();
                            }
                        }
                    } catch (Throwable t) {
                        log("MenuWatcher err: ".concat(String.valueOf(t)));
                    }
                    try { Thread.sleep(250); } catch (InterruptedException e) { break; }
                }
            }
        }, "PqSportMenuWatcher");
        wt.setDaemon(true);
        wt.start();
        log("Started Home Screen Vehicle tile + Sport availability watcher");
    }

    private boolean isSportFunctionAvailable() {
        try {
            // Check 1: List 10126[140] (EXISTENT_SPORT)
            Class lmCls = Class.forName("generated.de.vw.mib.asl.internal.ListManager");
            Object list = findMethod(lmCls, "getGenericASLList", new Class[]{Integer.TYPE})
                .invoke(null, new Object[]{new Integer(10126)});
            if (list != null) {
                Object item = findMethod(list.getClass(), "getRowItem", new Class[]{Integer.TYPE})
                    .invoke(list, new Object[]{new Integer(140)});
                if (item != null && !findField(item.getClass(), "functionAvailable").getBoolean(item)) {
                    return false;
                }
            }
            // Check 2: ASLCarPropertyManager.SPORT_EXISTENT (10115) in ModelDatapool
            Class bc = Class.forName("org.osgi.framework.BundleContext");
            Object dpRef = bc.getMethod("getServiceReference", new Class[]{String.class})
                .invoke(ctx, new Object[]{"de.vw.mib.datapool.ModelDatapool"});
            if (dpRef != null) {
                Object dp = bc.getMethod("getService", new Class[]{Class.forName("org.osgi.framework.ServiceReference")})
                    .invoke(ctx, new Object[]{dpRef});
                if (dp != null) {
                    int sportProp = getIntConst("generated.de.vw.mib.asl.internal.car.ASLCarPropertyManager", "SPORT_EXISTENT");
                    boolean ex = ((Boolean) findMethod(dp.getClass(), "getBoolean", new Class[]{Integer.TYPE})
                        .invoke(dp, new Object[]{new Integer(sportProp)})).booleanValue();
                    if (!ex) return false;
                }
            }
        } catch (Throwable ignored) {}
        return true;
    }

    private int lastTelemCoolant = Integer.MIN_VALUE;
    private int lastTelemOil = Integer.MIN_VALUE;
    private int lastTelemSteer = Integer.MIN_VALUE;
    private int lastTelemUnit = -1;
    private int telemTick = 0;
    private boolean telemLogged;
    private boolean telemErrLogged;

    private Object makeCarBCTemp(int tempVal, int unit) throws Exception {
        Class cls = Class.forName("org.dsi.ifc.global.CarBCTemperature");
        Object obj = cls.newInstance();
        findField(cls, "state").setInt(obj, 1);
        Field tv = findField(cls, "temperatureValue");
        if (tv.getType() == Float.TYPE) {
            tv.setFloat(obj, (float) tempVal);
        } else if (tv.getType() == Double.TYPE) {
            tv.setDouble(obj, (double) tempVal);
        } else {
            tv.setInt(obj, tempVal);
        }
        findField(cls, "temperatureUnit").setInt(obj, unit);
        return obj;
    }

    private void pollJ5Telemetry(Object eventMain) {
        try {
            File f = new File("/net/J5/tmp/pq_sport_telem");
            if (!f.exists()) return;
            byte[] buf = new byte[96];
            int n = 0;
            FileInputStream fis = new FileInputStream(f);
            try {
                n = fis.read(buf);
            } finally {
                fis.close();
            }
            if (n <= 0) return;
            String s = new String(buf, 0, n, "ISO-8859-1").trim();
            int[] vals = new int[6];
            int count = 0;
            int idx = 0;
            int len = s.length();
            while (idx < len && count < 6) {
                while (idx < len && s.charAt(idx) <= ' ') idx++;
                if (idx >= len) break;
                int start = idx;
                while (idx < len && s.charAt(idx) > ' ') idx++;
                vals[count++] = Integer.parseInt(s.substring(start, idx));
            }
            if (count < 6) return;

            int cvalid = vals[0];
            int coolantC = vals[1];
            int ovalid = vals[2];
            int oilC = vals[3];
            int svalid = vals[4];
            int steerDeg = vals[5];

            // Detect current system temperature unit (0=Celsius, 1=Fahrenheit) from SystemCommon persistence.
            int tempUnit = 0;
            try {
                Class pSvc = Class.forName("de.vw.mib.asl.systemcommon.persistence.SystemCommonPersistenceServiceImpl");
                Object inst = findMethod(pSvc, "getInstance", new Class[0]).invoke(null, new Object[0]);
                if (inst != null) {
                    Object sc = findMethod(inst.getClass(), "loadSystemCommon", new Class[0]).invoke(inst, new Object[0]);
                    if (sc != null) {
                        tempUnit = ((Integer) findMethod(sc.getClass(), "getTemperatureUnit", new Class[0])
                            .invoke(sc, new Object[0])).intValue();
                    }
                }
            } catch (Throwable ignored) {}

            telemTick++;
            boolean forceRefresh = ((telemTick & 7) == 1) || (tempUnit != lastTelemUnit);
            lastTelemUnit = tempUnit;

            Object bcTarget = null;
            try {
                int bcId = getIntConst("de.vw.mib.asl.api.car.ASLCarTargetIds", "ASL_CAR_BORDCOMPUTER");
                bcTarget = getTarget(eventMain, bcId);
            } catch (Throwable ignored) {}

            Class absTarget = Class.forName("de.vw.mib.asl.framework.internal.framework.AbstractASLTarget");
            Method writeBool = findMethod(absTarget, "writeBooleanToDatapool", new Class[]{Integer.TYPE, Boolean.TYPE});
            Method writeInt = findMethod(absTarget, "writeIntegerToDatapool", new Class[]{Integer.TYPE, Integer.TYPE});
            String bcPm = "generated.de.vw.mib.asl.internal.car.bordcomputer.ASLCarBordComputerPropertyManager";

            if (cvalid == 1) {
                int dispVal = (tempUnit == 1) ? ((coolantC * 9 + 2) / 5 + 32) : coolantC;
                if (dispVal != lastTelemCoolant || forceRefresh) {
                    lastTelemCoolant = dispVal;
                    boolean dsiOk = false;
                    if (bcTarget != null) {
                        try {
                            Object ct = makeCarBCTemp(dispVal, tempUnit);
                            findMethod(bcTarget.getClass(), "dsiCarKombiUpdateBCCoolantTemperature",
                                new Class[]{ct.getClass(), Integer.TYPE})
                                .invoke(bcTarget, new Object[]{ct, new Integer(1)});
                            dsiOk = true;
                        } catch (Throwable dt) {
                            if (!telemErrLogged) {
                                telemErrLogged = true;
                                log("dsiCarKombiUpdateBCCoolantTemperature err: ".concat(String.valueOf(dt)));
                            }
                        }
                    }
                    // Also publish datapool properties directly.
                    try {
                        writeBool.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_COOLANT_TEMPERATURE_EXISTENT")), Boolean.TRUE});
                        writeBool.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_COOLANT_TEMPERATURE_VALID")), Boolean.TRUE});
                        writeInt.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_COOLANT_TEMPERATURE_UNIT")), new Integer(tempUnit)});
                        writeInt.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_COOLANT_TEMPERATURE_VALUE")), new Integer(dispVal)});
                    } catch (Throwable ignored) {}
                    if (!telemLogged) {
                        telemLogged = true;
                        log("Live J5 CAN coolant temp published: ".concat(Integer.toString(dispVal))
                            .concat(tempUnit == 1 ? " F" : " C")
                            .concat(" dsi=").concat(String.valueOf(dsiOk)));
                    }
                }
            }
            if (ovalid == 1) {
                int dispVal = (tempUnit == 1) ? ((oilC * 9 + 2) / 5 + 32) : oilC;
                if (dispVal != lastTelemOil || forceRefresh) {
                    lastTelemOil = dispVal;
                    if (bcTarget != null) {
                        try {
                            Object ot = makeCarBCTemp(dispVal, tempUnit);
                            findMethod(bcTarget.getClass(), "dsiCarKombiUpdateBCOilTemperatureValue",
                                new Class[]{ot.getClass(), Integer.TYPE})
                                .invoke(bcTarget, new Object[]{ot, new Integer(1)});
                        } catch (Throwable ignored) {}
                    }
                    try {
                        writeBool.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BCL_OIL_TEMPERATURE_EXISTENT")), Boolean.TRUE});
                        writeBool.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "OIL_TEMPERATURE_VALID")), Boolean.TRUE});
                        writeInt.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_OIL_TEMPERATURE_UNIT")), new Integer(tempUnit)});
                        writeInt.invoke(null, new Object[]{new Integer(getIntConst(bcPm, "BC_OIL_TEMPERATURE_VALUE")), new Integer(dispVal)});
                    } catch (Throwable ignored) {}
                }
            }
            if (svalid == 1) {
                int wheelDeg = steerDeg / 16;
                if (wheelDeg > 45) wheelDeg = 45;
                if (wheelDeg < -45) wheelDeg = -45;
                if (wheelDeg != lastTelemSteer) {
                    lastTelemSteer = wheelDeg;
                    String offPm = "generated.de.vw.mib.asl.internal.car.offroad.ASLCarOffroadPropertyManager";
                    writeInt.invoke(null, new Object[]{new Integer(getIntConst(offPm, "STEERING_ANGLE")), new Integer(wheelDeg)});
                }
            }
        } catch (Throwable t) {
            if (!telemErrLogged) {
                telemErrLogged = true;
                log("pollJ5Telemetry err: ".concat(String.valueOf(t)));
            }
        }
    }

    private Object findViewInGraph(Object obj, String classSuffix, java.util.Vector visited, int depth) {
        if (obj == null || depth <= 0) return null;
        String cn = obj.getClass().getName();
        if (cn.endsWith(classSuffix)) return obj;
        for (int i = 0; i < visited.size(); i++) {
            if (visited.elementAt(i) == obj) return null;
        }
        if (visited.size() > 300) return null;
        visited.addElement(obj);

        if (obj instanceof Object[]) {
            Object[] arr = (Object[]) obj;
            for (int i = 0; i < arr.length; i++) {
                Object r = findViewInGraph(arr[i], classSuffix, visited, depth - 1);
                if (r != null) return r;
            }
            return null;
        }
        if (obj instanceof java.util.Collection) {
            java.util.Iterator it = ((java.util.Collection) obj).iterator();
            while (it.hasNext()) {
                Object r = findViewInGraph(it.next(), classSuffix, visited, depth - 1);
                if (r != null) return r;
            }
            return null;
        }
        if (obj instanceof java.util.Map) {
            java.util.Iterator it = ((java.util.Map) obj).values().iterator();
            while (it.hasNext()) {
                Object r = findViewInGraph(it.next(), classSuffix, visited, depth - 1);
                if (r != null) return r;
            }
            return null;
        }
        if (cn.startsWith("java.")) return null;
        Class c = obj.getClass();
        while (c != null && c != Object.class) {
            Field[] fs = c.getDeclaredFields();
            for (int i = 0; i < fs.length; i++) {
                try {
                    Class ft = fs[i].getType();
                    if (ft.isPrimitive() || ft == String.class || ft == Class.class) continue;
                    fs[i].setAccessible(true);
                    Object v = fs[i].get(obj);
                    if (v == null) continue;
                    String vcn = v.getClass().getName();
                    if (vcn.endsWith(classSuffix)) return v;
                    if (vcn.indexOf("desktop") >= 0 || vcn.indexOf("view") >= 0 || vcn.indexOf("View") >= 0
                        || vcn.indexOf("ScreenArea") >= 0 || vcn.indexOf("Cache") >= 0 || vcn.indexOf("Map") >= 0
                        || vcn.indexOf("List") >= 0 || v instanceof Object[] || v instanceof java.util.Map
                        || v instanceof java.util.Collection) {
                        Object r = findViewInGraph(v, classSuffix, visited, depth - 1);
                        if (r != null) return r;
                    }
                } catch (Throwable ignored) {}
            }
            c = c.getSuperclass();
        }
        return null;
    }

    private Object enableCarTileInView(Object view, String cloneFieldName, String tag) {
        try {
            Object carClone = getField(view.getClass(), view, cloneFieldName);
            if (carClone == null) {
                log(tag.concat(" found, but ").concat(cloneFieldName).concat(" is null"));
                return null;
            }
            // CloneData holds widgets[] where element [0] is the actual ListItemCar!
            Object listItemCar = null;
            Class cc = carClone.getClass();
            while (cc != null && cc != Object.class && listItemCar == null) {
                Field[] cfs = cc.getDeclaredFields();
                for (int i = 0; i < cfs.length; i++) {
                    cfs[i].setAccessible(true);
                    Object v = cfs[i].get(carClone);
                    if (v instanceof Object[]) {
                        Object[] arr = (Object[]) v;
                        for (int j = 0; j < arr.length; j++) {
                            if (arr[j] != null && arr[j].getClass().getName().indexOf("ListItem") >= 0) {
                                listItemCar = arr[j];
                                break;
                            }
                        }
                    } else if (v != null && v.getClass().getName().indexOf("ListItem") >= 0) {
                        listItemCar = v;
                    }
                    if (listItemCar != null) break;
                }
                cc = cc.getSuperclass();
            }
            if (listItemCar == null) {
                log(tag.concat(": could not unwrap ListItem from ").concat(carClone.getClass().getName()));
                return null;
            }

            findMethod(listItemCar.getClass(), "set_availableInVariant", new Class[]{Boolean.TYPE})
                .invoke(listItemCar, new Object[]{Boolean.TRUE});
            try {
                findMethod(listItemCar.getClass(), "set_visible", new Class[]{Boolean.TYPE})
                    .invoke(listItemCar, new Object[]{Boolean.TRUE});
            } catch (Throwable ignored) {}
            try {
                findMethod(listItemCar.getClass(), "set_enabled", new Class[]{Boolean.TYPE})
                    .invoke(listItemCar, new Object[]{Boolean.TRUE});
            } catch (Throwable ignored) {}

            // Notify parent FlowList / TemplateList so it recalculates layout & page dots!
            Object parent = null;
            try { parent = findMethod(listItemCar.getClass(), "getParent", new Class[0]).invoke(listItemCar, new Object[0]); } catch (Throwable ignored) {}
            if (parent != null) {
                try { findMethod(parent.getClass(), "validateList", new Class[0]).invoke(parent, new Object[0]); } catch (Throwable ignored) {}
                try { findMethod(parent.getClass(), "calculateLayout", new Class[0]).invoke(parent, new Object[0]); } catch (Throwable ignored) {}
                try { findMethod(parent.getClass(), "repaint", new Class[0]).invoke(parent, new Object[0]); } catch (Throwable ignored) {}
                log("Enabled Vehicle tile in live ".concat(tag).concat("! parent=").concat(parent.getClass().getName()));
            } else {
                log("Enabled Vehicle tile in live ".concat(tag).concat("! item=").concat(listItemCar.getClass().getName()));
            }
            return listItemCar;
        } catch (Throwable t) {
            Throwable cause = t instanceof java.lang.reflect.InvocationTargetException
                ? ((java.lang.reflect.InvocationTargetException) t).getTargetException() : t;
            log("enableCarTileInView ".concat(tag).concat(" error: ").concat(String.valueOf(cause)));
            return null;
        }
    }
}
