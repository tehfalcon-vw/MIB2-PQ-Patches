    // Observe registrations without consuming events or changing listener lists.
    private Object originalBap;
    private void traceBap(Object context) {
        try {
            try { traceDispatcher(); } catch (Exception error) { error.printStackTrace(); }
            Class api = Class.forName("org.dsi.ifc.bap.DSIBAP");
            Object impl = service(context, api);
            if (impl == null) {
                System.out.println("LAB-BAP no service");
                return;
            }
            System.out.println("LAB-BAP service ".concat(impl.getClass().getName()));
            List list = (List)field(impl.getClass().getSuperclass(),impl,"allDSIServiceListeners");
            Object[] snapshot = list.toArray();
            System.out.println(new StringBuffer("LAB-BAP listeners ").append(snapshot.length).toString());
            for (int i=0;i<snapshot.length;i++) {
                Class type = snapshot[i].getClass();
                System.out.println("LAB-BAP listener ".concat(type.getName()));
                Field[] fields = type.getDeclaredFields();
                for (int j=0;j<fields.length;j++)
                    System.out.println("LAB-BAP field ".concat(fields[j].toString()));
            }
        } catch (Exception e) {
            System.out.println("LAB-BAP observation failed");
            e.printStackTrace();
        }
    }

    private void traceDispatcher() throws Exception {
        Class ids = Class.forName("de.vw.mib.bap.internal.dispatcher.BAPEventConstants");
        Class manager = Class.forName("de.vw.mib.asl.framework.internal.framework.ServiceManager");
        Object main = field(manager,null,"eventMain");
        Class ge = Class.forName("de.vw.mib.genericevents.GenericEvents");
        Object dispatcher = ge.getMethod("getEventDispatcher",new Class[0]).invoke(main,new Object[0]);
        Class impl = Class.forName("de.vw.mib.genericevents.impl.EventDispatcherImpl");
        Method get = impl.getDeclaredMethod("getTargetEntry",new Class[]{Integer.TYPE});
        get.setAccessible(true);
        Field[] constants = ids.getDeclaredFields();
        for (int i=0;i<constants.length;i++) {
            Field key = constants[i];
            if (key.getType()!=Integer.TYPE || !java.lang.reflect.Modifier.isStatic(key.getModifiers())) continue;
            if (!key.getName().startsWith("ASL_BAP_")) continue;
            key.setAccessible(true);
            System.out.println(new StringBuffer("LAB-BAP id ").append(key.getName()).append(" ").append(key.get(null)).toString());
            Object entry = get.invoke(dispatcher,new Object[]{key.get(null)});
            if (entry==null) continue;
            Object target = field(entry.getClass(),entry,"mTarget");
            Class type = target.getClass();
            System.out.println("LAB-BAP target ".concat(type.getName()));
            if (!type.getName().endsWith("BAPDispatcherTarget")) continue;
            String[] names = {"dsiServiceAvailable","dsibap","registeredBAPControlUnits"};
            for (int n=0;n<names.length;n++) {
                Object value = field(type,target,names[n]);
                StringBuffer row = new StringBuffer("LAB-BAP ").append(names[n]).append(" ");
                if (value==null || value instanceof Boolean) row.append(value);
                else {
                    row.append(value.getClass().getName());
                    if (value instanceof java.util.Map)
                        row.append(" keys=").append(((java.util.Map)value).keySet());
                }
                System.out.println(row.toString());
                if (value!=null && names[n].equals("registeredBAPControlUnits")) {
                    Method lookup = value.getClass().getMethod("get",new Class[]{Integer.TYPE});
                    lookup.setAccessible(true);
                    for (int lsg=0;lsg<64;lsg++) {
                        Object control = lookup.invoke(value,new Object[]{new Integer(lsg)});
                        if (control!=null) System.out.println(new StringBuffer("LAB-BAP unit ").append(lsg).append(" ").append(control.getClass().getName()).toString());
                        if (control!=null && (lsg==49 || lsg==50)) {
                            for (Class c=control.getClass();c!=null;c=c.getSuperclass()) {
                                try {
                                    Field endpoint=c.getDeclaredField("_service");
                                    endpoint.setAccessible(true);
                                    if (originalBap!=null && endpoint.get(control)==originalBap) {
                                        endpoint.set(control,bapObserver);
                                        System.out.println(new StringBuffer("LAB-BAP observe unit ").append(lsg).toString());
                                    }
                                    break;
                                } catch (NoSuchFieldException absent) { }
                            }
                            if (lsg==49) inspectUnit(control,0);
                        }
                    }
                }
                if (value!=null && names[n].equals("dsibap") && originalBap==null) {
                    Class api = Class.forName("org.dsi.ifc.bap.DSIBAP");
                    Object observer = Proxy.newProxyInstance(api.getClassLoader(),new Class[]{api},this);
                    Field service = type.getDeclaredField("dsibap");
                    service.setAccessible(true);
                    originalBap=value;
                    bapObserver=observer;
                    service.set(target,observer);
                }
            }
            if (PEER_ENABLED && bapObserver!=null) queuePeer(target);
        }
    }

    private volatile Object bapObserver, bapTarget, bapJob;
    private volatile int peerStep;

    private static Object apiCall(Object receiver,String name) throws Exception {
        Method method=receiver.getClass().getMethod(name,new Class[0]);
        method.setAccessible(true);
        return method.invoke(receiver,new Object[0]);
    }

    private void queuePeer(Object target) throws Exception {
        if (bapJob!=null) return;
        Class factory=Class.forName("de.vw.mib.asl.framework.api.framework.ASLFrameworkFactory");
        Object api=factory.getMethod("getASLFrameworkAPI",new Class[0]).invoke(null,new Object[0]);
        Object queue=apiCall(apiCall(api,"getServices"),"getASLThreadSwitch");
        Method enqueue=queue.getClass().getMethod("enqueue",new Class[]{Runnable.class});
        enqueue.setAccessible(true);
        bapTarget=target;
        bapJob=Proxy.newProxyInstance(getClass().getClassLoader(),new Class[]{Runnable.class},this);
        try { enqueue.invoke(queue,new Object[]{bapJob}); }
        catch (Exception error) { bapJob=null; throw error; }
    }

    private void runPeer() {
        try {
            Class api=Class.forName("org.dsi.ifc.bap.DSIBAP");
            Class listener=Class.forName("org.dsi.ifc.bap.DSIBAPListener");
            if (PEER_SERVICE) drainPeer();
            if (peerStep==0) {
                Method[] callbacks=listener.getDeclaredMethods();
                for (int i=0;i<callbacks.length;i++) System.out.println("LAB-PEER method ".concat(callbacks[i].toString()));
                Method state=api.getMethod("getBAPState",new Class[]{Integer.TYPE});
                for (int id=49;id<=50;id++) state.invoke(bapObserver,new Object[]{new Integer(id)});
            } else if (PEER_READY && peerStep==1) {
                {
                    Object ready=constant(api,"BAPSTACKSTATE_READY");
                    Method stateEvent=listener.getMethod("bapStateStatus",new Class[]{Integer.TYPE,Integer.TYPE});
                    System.out.println(new StringBuffer("LAB-PEER synthetic ready ").append(ready).toString());
                    for (int id=49;id<=50;id++)
                        stateEvent.invoke(bapTarget,new Object[]{new Integer(id),ready});
                }
            } else if (peerStep!=1 || !PEER_SERVICE) {
                Object get=constant(api,"BAPINDICATIONTYPE_DATAGET_IND");
                Method request=listener.getMethod("indicationVoid",new Class[]{Integer.TYPE,Integer.TYPE,Integer.TYPE});
                System.out.println(new StringBuffer("LAB-PEER GET step ").append(peerStep).toString());
                request.invoke(bapTarget,new Object[]{new Integer(49),new Integer(21),get});
                request.invoke(bapTarget,new Object[]{new Integer(50),new Integer(17),get});
            }
            if (PEER_SERVICE) drainPeer();
        } catch (Exception e) { System.out.println("LAB-PEER failed"); e.printStackTrace(); }
        finally { ++peerStep; bapJob=null; }
    }

    // Inspect only lifecycle and registration fields, never media/user data.
    private static void inspectUnit(Object unit,int depth) throws Exception {
        for (Class c=unit.getClass(); c!=null && c!=Object.class; c=c.getSuperclass()) {
            Field[] fields=c.getDeclaredFields();
            for (int i=0;i<fields.length;i++) {
                Field f=fields[i];
                if (java.lang.reflect.Modifier.isStatic(f.getModifiers())) continue;
                String key=f.getName().toLowerCase();
                boolean lifecycle=key.indexOf("state")>=0 || key.indexOf("hsm")>=0 ||
                        key.indexOf("init")>=0 || key.indexOf("ready")>=0 ||
                        key.indexOf("valid")>=0 || key.indexOf("context")>=0 ||
                        key.indexOf("persist")>=0 || key.indexOf("available")>=0;
                if (depth>0 && !lifecycle) continue;
                f.setAccessible(true);
                Object value=f.get(unit);
                StringBuffer row=new StringBuffer("LAB-STATE ").append(depth).append(" ").append(f.getName()).append(" ");
                if (value==null || (lifecycle && f.getType().isPrimitive())) row.append(value);
                else row.append(value.getClass().getName());
                System.out.println(row.toString());
                if (depth<2 && lifecycle && value!=null && value!=unit && value.getClass().getName().startsWith("de.vw.mib."))
                    inspectUnit(value,depth+1);
            }
        }
    }

    // Explicit in-memory BAP service for the two cluster units only.
    // Process ACKs on the ASL thread after the originating call returns.
    private final java.util.Vector peerEvents = new java.util.Vector();
    private boolean emulateRequest(Method m,Object[] args) throws Exception {
        if (args==null || args.length==0 || !(args[0] instanceof Integer)) return false;
        int id=((Integer)args[0]).intValue();
        if (id!=49 && id!=50) return false;
        String name=m.getName();
        if (m.getReturnType()!=Void.TYPE) return false;
        Class api=Class.forName("org.dsi.ifc.bap.DSIBAP");
        Object[] event;
        if ("getBAPState".equals(name)) {
            event=new Object[]{args[0],constant(api,"BAPSTACKSTATE_READY")};
        } else if ("setHMIState".equals(name)) {
            event=new Object[]{args[0],new Integer(0),constant(api,"ACKNOWLEDGETYPE_SET_HMI_STATE")};
        } else if ("requestByteSequence".equals(name) || "request".equals(name) || "requestVoid".equals(name)) {
            event=new Object[]{args[0],args[1],constant(api,"ACKNOWLEDGETYPE_PROPERTY_DATA")};
        } else return false;
        if (peerEvents.size()>=128) throw new IllegalStateException("BAP peer queue full");
        peerEvents.addElement(event);
        return true;
    }
    private void drainPeer() throws Exception {
        Class listener=Class.forName("org.dsi.ifc.bap.DSIBAPListener");
        Method state=listener.getMethod("bapStateStatus",new Class[]{Integer.TYPE,Integer.TYPE});
        Method ack=listener.getMethod("acknowledge",new Class[]{Integer.TYPE,Integer.TYPE,Integer.TYPE});
        for(int i=0;i<128 && !peerEvents.isEmpty();i++) {
            Object[] e=(Object[])peerEvents.elementAt(0);
            peerEvents.removeElementAt(0);
            (e.length==2 ? state : ack).invoke(bapTarget,e);
        }
        if (!peerEvents.isEmpty()) throw new IllegalStateException("BAP peer loop");
    }
