package drift;

import static drift.DriftViewChecks.*;
import static drift.Json.*;

import java.io.*;
import java.lang.annotation.Annotation;
import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;
import java.util.function.*;

/** Closure-based JVM suites and reflective value verification without external deps. */
final class DriftVerify {
    private static final ThreadLocal<String> STANDALONE_TEST_ID = new ThreadLocal<>();
    private static final ThreadLocal<String> STANDALONE_LEVEL = new ThreadLocal<>();
    private static final ThreadLocal<Boolean> IN_ADVERSE = new ThreadLocal<>();

    private DriftVerify() {}

    record DynamicDriftCase(String contract, String[] cases, String level, boolean strictWhen, boolean allowUnreadWhen) implements DriftCase {
        @Override public Class<? extends Annotation> annotationType() { return DriftCase.class; }
    }

    static boolean isDynamicTag(DriftCase tag) { return tag instanceof DynamicDriftCase && !tag.contract().isEmpty(); }
    static DriftCase closureSlot() { return new DynamicDriftCase("", new String[0], "", false, false); }

    static void preCheckExpect(boolean inTest, DriftCase existing, String contract, String caseId, String level) {
        if (!inTest) return;
        if (existing == null) {
            if (level == null || level.isBlank()) throw badState("the running test has no @DriftCase and cannot read " + contract + "." + caseId);
            return;
        }
        if (!(existing instanceof DynamicDriftCase)) {
            if (!existing.contract().equals(contract) || (existing.cases().length > 0 && !List.of(existing.cases()).contains(caseId))) {
                throw badState("the running test is tagged " + existing.contract() + " " + List.of(existing.cases())
                        + " and cannot read " + contract + "." + caseId);
            }
        } else if (!existing.contract().isEmpty() && (!existing.contract().equals(contract)
                || (level != null && !level.isBlank() && !existing.level().equals(level.trim())))) {
            throw badState("bound to " + existing.contract() + " (" + existing.level() + "), cannot rebind " + contract + "." + caseId);
        }
    }

    static String inferLevel(String explicitLevel, DriftCase currentTag, Map<String, Object> caseMap) {
        if (explicitLevel != null && !explicitLevel.isBlank()) return explicitLevel.trim();
        if (currentTag != null && currentTag.level() != null && !currentTag.level().isBlank()) return currentTag.level();
        if (caseMap.get("at") instanceof List<?> at && !at.isEmpty() && at.get(0) instanceof String first && !first.isBlank()) return first;
        return "unit";
    }

    static void bindExpect(boolean inTest, ThreadLocal<DriftCase> tagLocal, String contract, String caseId,
            String level, Map<String, Object> caseMap) {
        DriftCase ex = tagLocal.get();
        if (inTest && ex != null && !(ex instanceof DynamicDriftCase) && ex.cases().length > 0) return;
        if (!inTest) {
            if (STANDALONE_TEST_ID.get() != null) Drift.resetStandalone();
            String eff = inferLevel(level, null, caseMap);
            tagLocal.set(new DynamicDriftCase(contract, new String[] {caseId}, eff, false, false));
            STANDALONE_LEVEL.set(eff);
            STANDALONE_TEST_ID.set(resolveCallerTestId(caseId));
            return;
        }
        String eff = inferLevel(level, ex, caseMap);
        boolean strict = ex != null && ex.strictWhen(), optOut = ex != null && ex.allowUnreadWhen();
        String[] cases;
        if (ex instanceof DynamicDriftCase dyn && dyn.contract().equals(contract)) {
            Set<String> m = new LinkedHashSet<>(Arrays.asList(dyn.cases()));
            m.add(caseId);
            cases = m.toArray(String[]::new);
        } else cases = new String[] {caseId};
        tagLocal.set(new DynamicDriftCase(contract, cases, eff, strict, optOut));
        STANDALONE_LEVEL.set(eff);
    }

    static void clearStandalone() { STANDALONE_TEST_ID.remove(); STANDALONE_LEVEL.remove(); }

    private static String resolveCallerTestId(String fallback) {
        return StackWalker.getInstance(StackWalker.Option.RETAIN_CLASS_REFERENCE).walk(frames -> frames
                .filter(f -> !f.getClassName().startsWith("drift.") && !f.getClassName().startsWith("java.")
                        && !f.getClassName().startsWith("jdk.") && !f.getClassName().startsWith("org.junit."))
                .findFirst().map(f -> {
                    String cls = f.getClassName();
                    if (cls.endsWith("$")) cls = cls.substring(0, cls.length() - 1);
                    String m = f.getMethodName();
                    if (m == null || m.isEmpty() || "<init>".equals(m) || m.contains("$anonfun") || m.contains("lambda$")) m = fallback;
                    else if (!m.endsWith("]")) m += "[" + fallback + "]";
                    return cls + "#" + m;
                }).orElse("ScalaSuite#" + fallback));
    }

    static void verify(Drift.Case c, Object... entries) {
        Map<String, Object> rawThen = c.thenRaw();
        Map<String, String> thenProj = c.projectionMap("then");
        boolean st = isStandalone();
        String testId = st ? activeStandaloneId(c.id()) : null;
        try {
            Map<String, Object> payload = toPayloadMap(entries);
            for (var e : rawThen.entrySet()) {
                String k = e.getKey();
                Drift.mark(c.contract(), c.id(), k);
                boolean useP = (thenProj.containsKey(k) && readJsonPointer(payload, thenProj.get(k)).found()) || !payload.containsKey(k);
                DriftViewChecks.checkProjectedLeaf(c, k, e.getValue(), payload, useP ? thenProj : Map.of(), useP, "no check or projection for");
            }
            DriftObservations.recordPayload(c, payload, rawThen, thenProj);
            if (st && !DriftWhen.inRunCase()) { DriftWhen.checkStandalone(c); emitStandalone(testId, c, true, false); }
        } catch (Throwable err) {
            DriftObservations.clearCase(c.contract(), c.id());
            if (st && !DriftWhen.inRunCase()) emitStandalone(testId, c, false, false);
            throw err;
        }
    }

    static boolean isStandalone() { return !Boolean.TRUE.equals(Drift.inTest()) && !Drift.mutationRun(); }
    static boolean inAdverse() { return Boolean.TRUE.equals(IN_ADVERSE.get()); }
    static String activeStandaloneId(String id) { String s = STANDALONE_TEST_ID.get(); return s != null ? s : resolveCallerTestId(id); }

    static void emitStandalone(String testId, Drift.Case c, boolean passed, boolean requireRead) {
        String level = STANDALONE_LEVEL.get() != null ? STANDALONE_LEVEL.get() : "unit";
        if (!passed) { DriftListener.recordStandaloneEvent(testId, c.contract(), List.of(c.id()), level, "failed", List.of()); Drift.resetStandalone(); return; }
        boolean isRead = Drift.read(c.contract(), c.id());
        if (requireRead && !isRead) return;
        DriftListener.recordStandaloneEvent(testId, c.contract(), List.of(c.id()), level, "passed", isRead ? List.of(c.id()) : List.of());
        if (isRead) Drift.resetStandalone();
    }

    static void emitStandaloneIfActive(Drift.Case c, boolean passed) {
        if (isStandalone() && !DriftWhen.inRunCase() && !inAdverse() && STANDALONE_TEST_ID.get() != null) emitStandalone(STANDALONE_TEST_ID.get(), c, passed, false);
    }

    static void recordStandaloneFrameOutcome(Drift.Case c, boolean passed) {
        if (isStandalone() && !DriftWhen.inRunCase()) { if (passed) DriftWhen.checkStandalone(c); emitStandalone(activeStandaloneId(c.id()), c, passed, true); }
    }

    static Map<String, Object> toPayloadMap(Object... entries) {
        if (entries == null || entries.length == 0) return Map.of();
        if (entries.length == 1 && !isPairLike(entries[0])) {
            if (normalizeValue(entries[0]) instanceof Map<?, ?> m) {
                Map<String, Object> out = new LinkedHashMap<>();
                m.forEach((k, v) -> out.put(String.valueOf(k), v));
                return out;
            }
            throw badArg("verify expects key-value pairs, a Map, or a Product/Record");
        }
        boolean allPairs = Arrays.stream(entries).allMatch(DriftVerify::isPairLike);
        if (allPairs) {
            Map<String, Object> out = new LinkedHashMap<>();
            for (Object item : entries) { Object[] kv = extractPair(item); out.put(String.valueOf(kv[0]), normalizeValue(kv[1])); }
            return out;
        }
        if (entries.length % 2 == 0) {
            Map<String, Object> out = new LinkedHashMap<>();
            for (int i = 0; i < entries.length; i += 2) out.put(String.valueOf(entries[i]), normalizeValue(entries[i + 1]));
            return out;
        }
        throw badArg("verify expects (key -> value) tuples, a Map/Product, or even key/value arguments");
    }

    private static boolean isPairLike(Object obj) {
        if (obj == null) return false;
        if (obj instanceof Map.Entry<?, ?>) return true;
        Class<?> cls = obj.getClass();
        try {
            cls.getMethod("_1"); cls.getMethod("_2");
            try { return "Tuple2".equals(cls.getMethod("productPrefix").invoke(obj)); }
            catch (NoSuchMethodException e) { return true; }
        } catch (ReflectiveOperationException e) { return false; }
    }

    private static boolean isScalaMap(Class<?> c) {
        for (Class<?> cur = c; cur != null; cur = cur.getSuperclass()) {
            String n = cur.getName();
            if ("scala.collection.Map".equals(n) || "scala.collection.MapOps".equals(n)) return true;
            for (Class<?> iface : cur.getInterfaces()) if (isScalaMap(iface)) return true;
        }
        return false;
    }

    private static Object[] extractPair(Object obj) {
        if (obj instanceof Map.Entry<?, ?> e) return new Object[] {e.getKey(), e.getValue()};
        try {
            Class<?> cls = obj.getClass();
            return new Object[] {cls.getMethod("_1").invoke(obj), cls.getMethod("_2").invoke(obj)};
        } catch (ReflectiveOperationException e) { throw badArg("cannot read tuple (_1, _2) from " + obj, e); }
    }

    static Object normalizeValue(Object val) {
        if (val == null || val instanceof String || val instanceof Number || val instanceof Boolean) return val;
        if (val instanceof Map<?, ?> m) {
            Map<String, Object> out = new LinkedHashMap<>();
            m.forEach((k, v) -> out.put(String.valueOf(k), normalizeValue(v)));
            return out;
        }
        if (val instanceof Iterable<?> it) return normalizeIterator(it.iterator(), isScalaMap(val.getClass()));
        Class<?> cls = val.getClass();
        if (cls.isRecord()) {
            Map<String, Object> out = new LinkedHashMap<>();
            try {
                for (RecordComponent rc : cls.getRecordComponents()) out.put(rc.getName(), normalizeValue(rc.getAccessor().invoke(val)));
                return out;
            } catch (ReflectiveOperationException e) { throw badArg("cannot inspect record " + cls.getName(), e); }
        }
        boolean asMap = isScalaMap(cls);
        try {
            Object iterObj = cls.getMethod("iterator").invoke(val);
            if (iterObj instanceof Iterator<?> it) return normalizeIterator(it, asMap);
            if (iterObj != null) {
                Method hasNext = iterObj.getClass().getMethod("hasNext"), next = iterObj.getClass().getMethod("next");
                List<Object> items = new ArrayList<>();
                while (Boolean.TRUE.equals(hasNext.invoke(iterObj))) items.add(next.invoke(iterObj));
                return normalizeItems(items, asMap);
            }
        } catch (ReflectiveOperationException ignored) {}
        if (!isPairLike(val)) {
            try {
                int n = (int) cls.getMethod("productArity").invoke(val);
                Method nameM = cls.getMethod("productElementName", int.class), elemM = cls.getMethod("productElement", int.class);
                Map<String, Object> out = new LinkedHashMap<>();
                for (int i = 0; i < n; i++) out.put(String.valueOf(nameM.invoke(val, i)), normalizeValue(elemM.invoke(val, i)));
                return out;
            } catch (ReflectiveOperationException ignored) {}
        }
        return val;
    }

    private static Object normalizeIterator(Iterator<?> it, boolean asMap) {
        List<Object> items = new ArrayList<>();
        it.forEachRemaining(items::add);
        return normalizeItems(items, asMap);
    }

    private static Object normalizeItems(List<Object> items, boolean asMap) {
        if (items.isEmpty()) return asMap ? Map.of() : List.of();
        if (asMap || items.stream().allMatch(DriftVerify::isPairLike)) {
            Map<String, Object> map = new LinkedHashMap<>();
            for (Object item : items) { Object[] kv = extractPair(item); map.put(String.valueOf(kv[0]), normalizeValue(kv[1])); }
            return map;
        }
        return items.stream().map(DriftVerify::normalizeValue).toList();
    }

    static Map<String, String> projectionMap(String contract, String side) {
        Map<String, Object> view = Drift.view(contract);
        return view.get("projections") instanceof Map<?, ?> ? DriftStubs.extractProjectionMap(view, side) : Map.of();
    }

    static Map<String, String> planWhenPointers(Drift.Case c, Map<String, Object> effThen) {
        if (Drift.mutationRun() || !matchesStoredCase(c, effThen)) return null;
        Map<String, Object> p = DriftInternal.loadPlan(c.contract());
        if (p == null || !(p.get("cases") instanceof Map<?, ?> cs) || !(cs.get(c.id()) instanceof Map<?, ?> pc)
                || !(pc.get("when_pointers") instanceof Map<?, ?> wp) || wp.isEmpty()) return null;
        Map<String, String> out = new LinkedHashMap<>();
        wp.forEach((k, v) -> { if (k instanceof String ks && v instanceof String vs) out.put(ks, vs); });
        return out;
    }

    static boolean matchesStoredCase(Drift.Case c, Map<String, Object> effThen) {
        try {
            Map<String, Object> v = Drift.view(c.contract());
            if (!(v.get("cases") instanceof Map<?, ?> cs) || !(cs.get(c.id()) instanceof Map<?, ?> cm)) return false;
            Object st = cm.containsKey("then") ? cm.get("then") : Map.of(), sw = cm.containsKey("when") ? cm.get("when") : Map.of();
            return Objects.equals(effThen, st) && Objects.equals(c.whenRaw(), sw);
        } catch (RuntimeException ex) { return false; }
    }

    static Map<String, Object> buildOutput(Drift.Case c, Map<String, Object> base) {
        Drift.recordSelfStub(c.contract());
        if (!Drift.mutationRun() && matchesStoredCase(c, c.thenRaw()))
            return DriftStubs.buildStubForView(Drift.view(c.contract()), c.contract(), c.id(), base);
        Map<String, String> wp = c.projectionMap("when"), tp = c.projectionMap("then");
        return DriftStubs.synthesizeMap(c.thenRaw(), ExecutionContext.buildPeerIndex(c.whenRaw(), c.thenRaw(), wp, tp), wp, tp, base, true);
    }

    static <V> void checkAdverse(Drift.Case c, List<V> variants, Function<V, Object> execute, Map<String, ? extends Consumer<Object>> checks) {
        String pfx = c.contract() + "." + c.id();
        if (variants == null || variants.isEmpty() || execute == null) {
            throw badArg("checkAdverse for " + pfx + " requires non-empty variants and an execute callback");
        }
        Map<String, String> pwp = planWhenPointers(c, c.thenRaw()), wp = pwp != null ? pwp : c.projectionMap("when");
        IN_ADVERSE.set(Boolean.TRUE);
        try {
            for (V v : variants) {
                DriftProbes.checkBolaVariantPair(pfx, v);
                if (v instanceof Map<?, ?>) {
                    for (var we : c.whenRaw().entrySet()) {
                        String wk = we.getKey(), ptr = wp.getOrDefault(wk, "/" + wk.replace("~", "~0").replace("/", "~1"));
                        PointerLookup rd = readJsonPointer(v, ptr, pwp != null);
                        if (rd.found() && !valuesEqual(rd.value(), we.getValue()))
                            throw fail(pfx + ".when." + wk + " fixture mismatch: expected " + we.getValue() + ", got " + rd.value());
                    }
                }
                c.checkProjection(execute.apply(v), checks);
            }
        } finally { IN_ADVERSE.remove(); }
    }

    static boolean allFramesRead(Map<String, Object> view, String caseId, Set<String> seen) {
        return DriftUiChecks.forbiddenWritesOf(view, caseId).stream().allMatch(fr -> seen.contains("@frame:" + fr));
    }

    static boolean checkObjectKeysAndNotIn(String pfx, String key, Map<?, ?> exp, Object actual) {
        String tk = "then." + key;
        if (exp.containsKey("allowed_keys") || exp.containsKey("forbid_keys")) {
            if (!(actual instanceof Map<?, ?> m)) throw fail(pfx + ": expected object for " + tk + ", got " + actual);
            if (exp.containsKey("allowed_keys")) {
                if (!(exp.get("allowed_keys") instanceof List<?> al)) throw fail(pfx + ": invalid allowed_keys on " + tk);
                Set<String> allowed = new LinkedHashSet<>();
                for (Object item : al) allowed.add(String.valueOf(item));
                for (Object k : m.keySet()) {
                    String ak = String.valueOf(k);
                    if ("_frame".equals(ak) && m.get(k) instanceof Map<?, ?>) continue;
                    if (!allowed.contains(ak)) throw fail(pfx + ": unexpected key \"" + k + "\" outside allowed_keys " + al);
                }
            }
            if (exp.containsKey("forbid_keys")) {
                Object fo = exp.get("forbid_keys");
                if (fo instanceof List<?> fl) {
                    for (Object fk : fl) if (DriftProbes.hasKeyRecursive(m, String.valueOf(fk), true))
                        throw fail(pfx + ": forbidden key \"" + fk + "\" present on " + tk);
                } else if (fo instanceof String fs) {
                    if (!DriftProbes.hasKeyRecursive(m, fs, true))
                        throw fail(pfx + ": drop-forbid-key mutant on " + tk + ".forbid_keys killed");
                } else throw fail(pfx + ": invalid forbid_keys on " + tk);
            }
        }
        if (exp.containsKey("not_in")) {
            if (actual == null) throw fail(pfx + ": expected non-null value for " + tk + ".not_in");
            Object ni = exp.get("not_in");
            if (ni instanceof List<?> fl ? fl.stream().anyMatch(x -> valuesEqual(actual, x)) : !valuesEqual(actual, ni))
                throw fail(pfx + ": forbidden value " + actual + " in " + tk + ".not_in");
        }
        return false;
    }

    public static final Set<String> CAPABILITIES = Set.of(
            "allowed_keys", "case_frames", "counterexample_replay", "forbid_keys", "inventory_sidecar",
            "mutants", "not_in", "predicates", "projections", "relational_bounds", "stubs");

    public static Map<String, Object> bridgeCapabilities() {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("bridge", "drift-junit");
        out.put("capabilities", new ArrayList<>(new TreeSet<>(CAPABILITIES)));
        out.put("runtime_baseline", "java-25-lts");
        out.put("schema", "drift.bridge-capabilities/1");
        out.put("version", "0.16.2");
        return out;
    }

    public static void requireCapabilities(Collection<String> required) {
        if (required == null) throw badState("bridge.capability_unsupported:null");
        for (String cap : required) {
            if (cap == null || cap.isBlank() || !CAPABILITIES.contains(cap.trim()))
                throw badState("bridge.capability_unsupported:" + (cap == null ? "" : cap.trim()));
        }
    }

    @SuppressWarnings("unchecked")
    public static int replayCounterexamples(Drift.Case c, Path cex, Function<Map<String, Object>, Object> sut) {
        if (cex == null || !Files.exists(cex)) return 0;
        List<Path> fs = new ArrayList<>();
        if (Files.isDirectory(cex)) {
            try (var s = Files.list(cex)) { s.filter(p -> p.getFileName().toString().endsWith(".cex.json")).sorted().forEach(fs::add); }
            catch (IOException e) { throw badState("cannot list counterexample dir " + cex, e); }
        } else if (cex.getFileName().toString().endsWith(".cex.json")) fs.add(cex);
        int n = 0;
        for (Path f : fs) {
            Object raw;
            try { raw = Json.read(f); }
            catch (IOException e) { throw new UncheckedIOException("cannot read counterexample " + f, e); }
            if (!(raw instanceof Map<?, ?> r)) throw badState("invalid counterexample " + f);
            Map<String, Object> doc = (Map<String, Object>) r;
            if (!c.contract().equals(doc.get("contract"))) continue;
            String tc = doc.get("case") instanceof String s ? s : "";
            if (!tc.isEmpty() && !c.id().equals(tc)) continue;
            if (!(doc.get("witness") instanceof Map<?, ?> wm) || !(wm.get("when") instanceof Map<?, ?> wr))
                throw badState("counterexample " + f + " missing witness.when");
            Drift.recordInput(f);
            c.checkProjection(sut.apply((Map<String, Object>) wr));
            n++;
        }
        return n;
    }
}
