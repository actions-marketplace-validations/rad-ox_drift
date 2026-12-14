package drift.junit4;
import java.io.*;
import java.lang.annotation.*;
import java.util.*;
import org.junit.runner.*;
import org.junit.runner.notification.*;

@SuppressWarnings({"unchecked", "rawtypes"})
public final class DriftJUnit4 {
private DriftJUnit4() {}
public interface Replayer { Map<String, Object> execute(Map<String, Object> whenWitness) throws Exception; }
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD)
public @interface Case { String contract(); String[] value(); String level() default "unit"; }
private static final Set CAPABILITIES = csvSet(
 "allowed_keys,case_frames,counterexample_replay,forbid_keys,inventory_sidecar,junit4_runner,not_in,predicates,projections,relational_bounds");
private static final Set REL_KEYS = csvSet(
 "min,max,in,not_in,len,min_len,max_len,non_empty,prefix,suffix,contains,allowed_keys,forbid_keys,monotonic,"
 + "step_max_delta,sum_total,approx,abs_tol,rel_tol,balance_fields,le_field,ge_field,eq_field,sum_fields,eq");
private static final ThreadLocal<Map> VERIFIED = new InheritableThreadLocal<Map>() {
 @Override protected Map initialValue() { return new LinkedHashMap(); }
};
private static final Map<String, Map> CACHE = new HashMap(), PLANS = new HashMap();
private static Set csvSet(String csv) { return new TreeSet(Arrays.asList(csv.split(","))); }
private static Map<String, Object> mapOf(Object... kv) {
 Map m = new LinkedHashMap();
 for (int i = 0; i < kv.length; i += 2) m.put("" + kv[i], kv[i + 1]);
 return m;
}
private static void req(boolean ok, String m) { if (!ok) throw new AssertionError("DRIFT " + m); }
private static IllegalStateException err(String m) { return new IllegalStateException(m); }
public static void clearCache() { synchronized (CACHE) { CACHE.clear(); PLANS.clear(); } }
public static Map<String, Object> bridgeCapabilities() {
 return mapOf("bridge", "drift-junit4-legacy", "capabilities", new ArrayList(CAPABILITIES),
  "runtime_baseline", "java-8-legacy", "schema", "drift.bridge-capabilities/1", "version", "0.16.2");
}
public static void requireCapabilities(Collection<String> r) {
 if (r == null) throw err("bridge.capability_unsupported:null");
 for (String c : r) { String k = c == null ? "" : c.trim(); if (k.isEmpty() || !CAPABILITIES.contains(k)) throw err("bridge.capability_unsupported:" + k); }
}
public static int replayCounterexamples(String cid, String caseId, File cex, Replayer rep, Map<String, Map<String, Object>> frames) throws Exception {
 File[] raw = cex == null ? null : (cex.isDirectory() ? cex.listFiles() : new File[] { cex });
 if (raw == null) return 0;
 Arrays.sort(raw); int n = 0;
 for (File f : raw) {
  if (!f.isFile() || !f.getName().endsWith(".cex.json")) continue;
  Map d = rJ(f); if (d == null || !cid.equals(d.get("contract"))) continue;
  Object tc = d.get("case"); if (tc instanceof String && !((String) tc).isEmpty() && !caseId.equals(tc)) continue;
  Map w = sM(sM(d, "witness"), "when"); if (w == null) throw err("DRIFT: missing witness.when in " + f);
  verify(cid, caseId, rep.execute(w), frames); n++;
 }
 return n;
}
public static void verify(String cid, String caseId, Map<String, Object> obs) { verify(cid, caseId, obs, null); }
public static void verify(String cid, String caseId, Map<String, Object> obs, Map<String, Map<String, Object>> frames) {
 req(obs != null, cid);
 Map v = loadView(cid), pc = sM(sM(loadPlan(cid, v), "cases"), caseId);
 req(pc != null && !Boolean.TRUE.equals(pc.get("exempt")), caseId);
 Map pt = sM(pc, "then_pointers"), when = sM(pc, "when");
 List cls = sL(pc, "clauses");
 if (cls != null) for (Object co : cls) {
  Map cl = aM(co); if (cl == null) continue;
  String k = "" + cl.get("pred"), ptr = cl.get("pointer") instanceof String ? (String) cl.get("pointer") : "/" + k;
  Map rel = sM(cl, "rel"); req(rel != null, k);
  chkPred(cid + "." + caseId + "." + k, k, ptr, rel, obs, pt, sM(cl, "peer_pointers"), sM(cl, "when_peers"), when);
 }
 List sw = sL(sM(v, "scope"), "writes"), cw = sL(pc, "permitted_writes"), allow = cw != null ? cw : Collections.emptyList();
 boolean ok = true;
 if (Boolean.TRUE.equals(pc.get("enforces_frame")) && sw != null) for (Object o : sw) {
  String res = "" + o, b = bR(res);
  if (wOk(res, allow)) continue;
  Map fo = frames == null ? null : (frames.containsKey(res) ? frames.get(res) : frames.get(b));
  if (fo == null || !cF(fo, res)) ok = false;
 }
 if (frames != null) for (String k : frames.keySet()) if (!wOk(k, allow) && frames.get(k) != null) cF(frames.get(k), k);
 if (ok) {
  Object oe = "0.3".equals(v.get("drift")) ? buildObs(pc, obs, frames, Boolean.TRUE.equals(pc.get("enforces_frame"))) : null;
  VERIFIED.get().put(cid + ":" + caseId, oe != null ? oe : Boolean.TRUE);
 }
}
private static final Object BAD = new Object();
private static Object san(Object v, int d) {
 if (d > 6) return BAD;
 if (v == null || v instanceof Boolean) return v;
 if (v instanceof Number) return Double.isFinite(((Number) v).doubleValue()) ? v : BAD;
 if (v instanceof String) return ((String) v).codePointCount(0, ((String) v).length()) <= 1024 ? v : BAD;
 if (v instanceof List) { List o = new ArrayList(); for (Object x : (List) v) { Object y = san(x, d + 1); if (y == BAD) return BAD; o.add(y); } return o; }
 if (!(v instanceof Map)) return BAD;
 Map o = new TreeMap();
 for (Object k0 : ((Map) v).keySet()) {
  String k = "" + k0; if (d == 0 && ("_frame".equals(k) || "_when_env".equals(k))) continue;
  Object y = san(((Map) v).get(k0), d + 1); if (y == BAD) return BAD; o.put(k.startsWith("$") ? "$" + k : k, y);
 }
 return o;
}
private static Map buildObs(Map pc, Map obs, Map fr, boolean ef) {
 Set ks = new HashSet(); List cs = sL(pc, "clauses");
 if (cs != null) for (Object o : cs) {
  Map c = aM(o); if (c == null) continue;
  List ps = new ArrayList(Arrays.asList(c.get("pred"), c.get("pointer")));
  Map pp = sM(c, "peer_pointers"); if (pp != null) ps.addAll(pp.values());
  for (Object q : ps) if (q instanceof String) {
   String p = (String) q; int i = p.indexOf(":/"); p = i >= 0 ? p.substring(i + 1) : p;
   p = p.startsWith("/") ? p.substring(1) : p; i = p.indexOf('/');
   p = (i < 0 ? p : p.substring(0, i)).replace("~1", "/").replace("~0", "~"); if (!p.isEmpty()) ks.add(p);
  }
 }
 Map sub = new LinkedHashMap(); for (Object k : obs.keySet()) if (ks.contains("" + k)) sub.put(k, obs.get(k));
 Object pay = san(sub, 0); if (pay == BAD) return null;
 Map e = mapOf("outcome", "returned", "payload", pay, "schema", "drift.observation/1");
 if (ef) {
  List w = new ArrayList();
  if (fr != null) for (Object k : new TreeSet(fr.keySet())) {
   Map m = aM(fr.get(k));
   if (m != null && ((m.containsKey("writes") && tL(m.get("writes")) > 0L) || (m.containsKey("before") && m.containsKey("after") && !eqV(m.get("before"), m.get("after"))))) w.add("" + k);
  }
  e.put("frame", mapOf("writes", w));
 }
 try { return toJson(pay).getBytes("UTF-8").length <= 4096 ? e : null; } catch (Exception x) { return null; }
}
private static String bR(String r) { int h = r.indexOf('#'); return h < 0 ? r : r.substring(0, h); }
private static boolean wOk(String res, List al) {
 String b = bR(res); boolean u = res.indexOf('#') < 0;
 for (Object o : al) { String w = "" + o; if (w.equals(res) || w.equals(b) || (u && bR(w).equals(res))) return true; }
 return false;
}
private static boolean cF(Map f, String t) {
 boolean c = false;
 if (f.containsKey("writes")) { c = true; req(tL(f.get("writes")) == 0L, t); }
 if (f.containsKey("before") && f.containsKey("after")) { c = true; req(eqV(f.get("before"), f.get("after")), t); }
 return !Boolean.FALSE.equals(f.get("observed")) && c;
}
private static boolean frameMeta(Object val) {
 Map frame = aM(val); if (frame == null) return false;
 for (Object v : frame.values()) {
  double n = v instanceof Number ? ((Number) v).doubleValue() : -1;
  if (n >= 0 && n <= 9007199254740991.0 && n == Math.rint(n)) continue;
  Map m = aM(v);
  if (m == null || !Arrays.asList("writes", "operations", "events", "before", "after", "observed").containsAll(m.keySet())) return false;
 }
 return true;
}
private static boolean hasKey(Object val, String fk, boolean root, int d) {
 req(d <= 64, "observation.incomplete: max_depth_exceeded (> 64)");
 if (val instanceof List) { for (Object x : (List) val) if (hasKey(x, fk, false, d + 1)) return true; return false; }
 Map m = aM(val); if (m == null) return false;
 req(!Arrays.asList(m.get("_truncated"), m.get("__truncated__")).contains(true), "observation.incomplete: truncated_capture");
 for (Object ko : m.keySet()) {
  String k = "" + ko; Object v = m.get(ko);
  if (fk.equals(k) || (!(root && "_frame".equals(k) && frameMeta(v)) && hasKey(v, fk, false, d + 1))) return true;
 }
 return false;
}
private static boolean hasEq(Collection items, Object target) {
 if (items != null) for (Object x : items) if (eqV(x, target)) return true;
 return false;
}
private static double pS(List rs, Map o, Map pt, Map pp, Map wp, Map wh) {
 double t = 0; if (rs != null) for (Object r : rs) t += num(pV(o, pt, pp, wp, wh, r)); return t;
}
private static void chkPred(String l, String k, String ptr, Map r, Map o, Map pt, Map pp, Map wp, Map wh) {
 Object a = obsVal(k, ptr, o, pt, l, r), v;
 List fb = sL(r, "forbid_keys"), al = sL(r, "allowed_keys");
 if (fb != null) { for (Object f : fb) req(!hasKey(a, "" + f, a == o, 0), k); }
 else if (r.get("forbid_keys") instanceof String) req(hasKey(a, (String) r.get("forbid_keys"), a == o, 0), k);
 if (al != null) {
  req(a instanceof Map, k);
  for (Object q : ((Map) a).keySet()) { String ok = "" + q; if (!(a == o && "_frame".equals(ok) && o.get(ok) instanceof Map)) req(hasEq(al, ok), ok); }
 }
 req(!r.isEmpty() && REL_KEYS.containsAll(r.keySet()), l);
 for (Object rk : r.keySet()) if (!"eq".equals(rk)) req(r.get(rk) != null, l);
 if (r.containsKey("eq")) req(eqV(a, r.get("eq")), l);
 boolean ser = r.containsKey("monotonic") || r.containsKey("sum_total") || r.containsKey("step_max_delta");
 double t = nO(r, "abs_tol", 1e-9);
 if ((v = r.get("approx")) != null) { double ap = num(v); req(Math.abs(num(a) - ap) <= nO(r, "abs_tol", 0) + nO(r, "rel_tol", 0) * Math.abs(ap), l); }
 if (!ser) chkIv(a, r, t, l);
 for (String fk : "le_field,ge_field,eq_field".split(",")) if ((v = r.get(fk)) != null) {
  Object p = pV(o, pt, pp, wp, wh, v);
  req("eq_field".equals(fk) ? eqV(a, p) : ("le_field".equals(fk) ? num(a) - t <= num(p) : num(a) + t >= num(p)), l);
 }
 if ((v = r.get("sum_fields")) != null) { List rs = aL(v); req(rs != null && rs.size() >= 2 && Math.abs(num(a) - pS(rs, o, pt, pp, wp, wh)) <= t, l); }
 if ((v = r.get("balance_fields")) != null) { Map b = aM(v); req(b != null && Math.abs(num(a) - pS(sL(b, "add"), o, pt, pp, wp, wh) + pS(sL(b, "sub"), o, pt, pp, wp, wh)) <= t, l); }
 if (ser) {
  List vs = aL(a);
  if (vs == null && a instanceof Map && !r.containsKey("monotonic") && !r.containsKey("step_max_delta")) vs = new ArrayList(((Map) a).values());
  req(vs != null && !vs.isEmpty(), l);
  double tot = 0, prev = 0;
  for (int i = 0; i < vs.size(); i++) {
   double cur = num(vs.get(i)), d = cur - prev; tot += cur; chkIv(vs.get(i), r, t, l);
   if (i > 0) {
    if ((v = r.get("step_max_delta")) != null) { double md = num(v); req(md > 0 && Math.abs(d) <= md + t, l); }
    if ((v = r.get("monotonic")) != null) { String m = "" + v; req("non_decreasing".equals(m) ? d >= -t : "non_increasing".equals(m) ? d <= t : "strictly_increasing".equals(m) ? d > t : "strictly_decreasing".equals(m) && d < -t, l); }
   }
   prev = cur;
  }
  if ((v = r.get("sum_total")) != null) { Map b = aM(v); req(b == null ? Math.abs(tot - num(v)) <= t : (!b.containsKey("eq") || Math.abs(tot - num(b.get("eq"))) <= t), l); if (b != null) chkIv(tot, b, t, l); }
 }
 if ((v = r.get("in")) != null) req(hasEq(aL(v), a), l);
 if ((v = r.get("not_in")) != null) { List ex = aL(v); req(a != null && (ex == null || !hasEq(ex, a)), l); }
 if ((v = r.get("len")) != null) req(vL(a) == tL(v), l);
 if ((v = r.get("min_len")) != null) req(vL(a) >= tL(v), l);
 if ((v = r.get("max_len")) != null) req(vL(a) <= tL(v), l);
 if ((v = r.get("non_empty")) != null) req((vL(a) > 0) == Boolean.TRUE.equals(v), l);
 if ((v = r.get("prefix")) != null) req(a instanceof String && ((String) a).startsWith("" + v), l);
 if ((v = r.get("suffix")) != null) req(a instanceof String && ((String) a).endsWith("" + v), l);
 if ((v = r.get("contains")) != null) {
  req(a instanceof String || a instanceof List, l);
  for (Object q : (v instanceof List ? (List) v : Collections.singletonList(v)))
   req(a instanceof String ? (q instanceof String && ((String) a).contains((String) q)) : hasEq((List) a, q), l);
 }
}
private static void chkIv(Object a, Map r, double t, String l) {
 if (r.containsKey("min")) req(num(a) + t >= num(r.get("min")), l);
 if (r.containsKey("max")) req(num(a) - t <= num(r.get("max")), l);
}
private static Object pV(Map o, Map pt, Map pp, Map wp, Map wh, Object raw) {
 req(raw instanceof String, "peer"); String r = (String) raw;
 if (wp != null && wp.containsKey(r)) return wp.get(r);
 if (r.startsWith("when.")) {
  String k = r.substring(5); Map i = sM(o, o.get("when") != null ? "when" : "before");
  if (o.containsKey(r)) return o.get(r);
  if (i != null && i.containsKey(k)) return i.get(k);
  req(wh != null && wh.containsKey(k), r); return wh.get(k);
 }
 if (pp != null && pp.containsKey(r)) return ptrVal(o, "" + pp.get(r));
 if (r.startsWith("then.")) r = r.substring(5);
 return r.startsWith("/") ? ptrVal(o, r) : obsVal(r, "/" + r, o, pt, "peer", null);
}
private static Object obsVal(String k, String p, Map o, Map pt, String l, Map r) {
 String d = "/" + k.replace("~", "~0").replace("/", "~1");
 if (r != null && (r.containsKey("forbid_keys") || r.containsKey("allowed_keys")) && d.equals(p)) return o.containsKey(k) ? o.get(k) : o;
 if (o.containsKey(k)) return o.get(k);
 String q = p != null && !p.isEmpty() ? p : (pt != null && pt.containsKey(k) ? "" + pt.get(k) : "");
 req(!q.isEmpty(), l); return ptrVal(o, q);
}
private static Object ptrVal(Object c, String raw) {
 int i = raw.indexOf(":/"); String p = i >= 0 ? raw.substring(i + 1) : raw;
 if (p.isEmpty()) return c; req(p.startsWith("/"), raw);
 for (String s : p.substring(1).split("/", -1)) {
  String g = s.replace("~1", "/").replace("~0", "~");
  if (c instanceof Map && ((Map) c).containsKey(g)) c = ((Map) c).get(g);
  else if (c instanceof List) { int x = -1; try { x = Integer.parseInt(g); } catch (NumberFormatException e) {} List l = (List) c; req(x >= 0 && String.valueOf(x).equals(g) && x < l.size(), raw); c = l.get(x); }
  else req(false, raw);
 }
 return c;
}
private static String cfg(String k) {
 for (String v : new String[] { System.getProperty("drift." + k), System.getenv("DRIFT_" + k.toUpperCase(Locale.ROOT)), sessionField(k) }) if (v != null && !v.trim().isEmpty()) return v.trim();
 return null;
}
public static final class Listener extends RunListener {
 private final File ef;
 private final Set cls = new TreeSet(), tst = new TreeSet();
 private final List<String> evs = new ArrayList();
 private final Map<String, String> outMap = new HashMap();
 public Listener(File ef) { this.ef = ef; }
 public Listener() { String p = cfg("events"); this.ef = p != null ? new File(p) : null; }
 private static String kOf(Description d) { return d == null ? "" : d.getClassName() + "#" + d.getMethodName(); }
 private void rec(Description d) { if (d != null && d.getClassName() != null && d.getMethodName() != null) { cls.add(d.getClassName()); tst.add(kOf(d)); } }
 private void inv(Description d) { if (d != null) { if (d.isTest()) rec(d); if (d.getChildren() != null) for (Description c : d.getChildren()) inv(c); } }
 @Override public void testRunStarted(Description d) { inv(d); }
 @Override public void testStarted(Description d) { outMap.put(kOf(d), "passed"); VERIFIED.get().clear(); rec(d); }
 @Override public void testFailure(Failure f) { outMap.put(kOf(f.getDescription()), "failed"); }
 @Override public void testAssumptionFailure(Failure f) { String k = kOf(f.getDescription()); if (!"failed".equals(outMap.get(k))) outMap.put(k, "skipped"); }
 @Override public void testIgnored(Description d) { rec(d); emit(d, "disabled", null); }
 @Override public void testFinished(Description d) { String o = outMap.remove(kOf(d)); try { emit(d, o != null ? o : "passed", VERIFIED.get()); } finally { VERIFIED.get().clear(); } }
 private synchronized void emit(Description d, String out, Map ver) {
  Case a = d.getAnnotation(Case.class);
  if (a == null) try { a = Class.forName(d.getClassName()).getDeclaredMethod(d.getMethodName()).getAnnotation(Case.class); } catch (Exception ignored) {}
  if (a == null || a.value() == null || a.value().length == 0) return;
  String cid = a.contract(); Map v = loadView(cid), om = new TreeMap(); List rl = new ArrayList();
  if ("passed".equals(out) && ver != null) for (String c : a.value()) {
   Object r = ver.get(cid + ":" + c); if (r != null) { rl.add(c); if (r instanceof Map) om.put(c, r); }
  }
  Map ev = new TreeMap(mapOf("cases", Arrays.asList(a.value()), "contract", cid, "digest", "" + v.get("digest"), "level", a.level(), "outcome", out, "test", kOf(d)));
  if ("0.3".equals(v.get("drift"))) { ev.put("capabilities", Arrays.asList("rel-keys-guard/1", "rel-series/1", "rel-tol/1")); ev.put("schema", "0.3"); if (!om.isEmpty()) ev.put("observations", om); }
  if (!rl.isEmpty()) ev.put("read", rl);
  evs.add(toJson(ev));
 }
 @Override public synchronized void testRunFinished(Result r) throws Exception {
  if (ef == null) return;
  StringBuilder ev = new StringBuilder(); for (String l : evs) ev.append(l).append('\n'); wU(ef, ev.toString());
  String n = ef.getName(), b = n.endsWith(".jsonl") ? n.substring(0, n.length() - 6) : n;
  wU(new File(ef.getParentFile(), b + ".meta.json"), toJson(mapOf("classes", cls, "tests", tst, "version", 1)) + "\n");
 }
}
private static String toJson(Object v) {
 if (v == null || v instanceof Number || v instanceof Boolean) return "" + v;
 if (v instanceof String) {
  String s = (String) v; StringBuilder b = new StringBuilder(s.length() + 4).append('"');
  for (int i = 0; i < s.length(); i++) {
   char c = s.charAt(i); int k = "\n\r\t\"\\".indexOf(c);
   if (k >= 0) b.append('\\').append("nrt\"\\".charAt(k)); else if (c < 0x20) b.append(String.format("\\u%04x", (int) c)); else b.append(c);
  }
  return b.append('"').toString();
 }
 StringBuilder b = new StringBuilder();
 if (v instanceof Collection) { b.append('['); for (Object x : (Collection) v) { if (b.length() > 1) b.append(','); b.append(toJson(x)); } return b.append(']').toString(); }
 Map m = (Map) v; b.append('{');
 for (Object k : m.keySet()) { if (b.length() > 1) b.append(','); b.append(toJson("" + k)).append(':').append(toJson(m.get(k))); }
 return b.append('}').toString();
}
private static void wF(File f, byte[] b) throws IOException { OutputStream o = new FileOutputStream(f); try { o.write(b); } finally { o.close(); } }
private static void wU(File t, String c) throws IOException {
 File p = t.getParentFile(), tmp = new File(p, t.getName() + ".tmp"); if (p != null) p.mkdirs();
 byte[] b = c.getBytes("UTF-8"); wF(tmp, b); t.delete(); if (!tmp.renameTo(t)) { wF(t, b); tmp.delete(); }
}
private static boolean isLive(Map m) {
 String n = System.getProperty("drift.nonce", "");
 if (!n.isEmpty() && n.equals(m.get("nonce"))) return true;
 long wp = m.get("maven_pid") instanceof Number ? ((Number) m.get("maven_pid")).longValue() : -1L;
 if (wp > 0) try {
  Class ph = Class.forName("java.lang.ProcessHandle");
  for (Object c = ph.getMethod("current").invoke(null); c != null; c = ((Optional) ph.getMethod("parent").invoke(c)).orElse(null))
   if ((Long) ph.getMethod("pid").invoke(c) == wp) return true;
 } catch (Exception ignored) {}
 return false;
}
private static String sessionField(String k) {
 File sf = new File(System.getProperty("drift.session", "target/drift/session.json"));
 if (!sf.isFile()) return null;
 try { Map m = rJ(sf); Object v = m != null && "drift.jvm-session/1".equals(m.get("schema")) && isLive(m) ? m.get(k) : null; return v instanceof String ? (String) v : null; }
 catch (RuntimeException e) { return null; }
}
private static Map loadView(String cid) {
 synchronized (CACHE) {
  Map m = CACHE.get(cid); if (m != null) return m;
  String d = cfg("resolved"); if (d == null) throw err("DRIFT_RESOLVED");
  if ((m = rJ(new File(d, cid + ".json"))) == null) throw err("JSON");
  CACHE.put(cid, m); return m;
 }
}
private static Map loadPlan(String cid, Map v) {
 synchronized (CACHE) {
  Map pm = PLANS.get(cid); if (pm != null) return pm;
  String d = cfg("resolved"); if (d == null) throw err("DRIFT_RESOLVED");
  File pf = new File(new File(d, ".plans"), cid + ".plan.json"); req(pf.isFile(), cid + ".plan.json");
  pm = rJ(pf); Object dg = pm == null ? null : pm.get("digest");
  req(pm != null && "drift.bridge-plan/2".equals(pm.get("schema")) && dg != null && (dg.equals(v.get("digest")) || dg.equals(v.get("ref"))), cid + ".plan.json");
  PLANS.put(cid, pm); return pm;
 }
}
private static Map rJ(File f) { return aM(new MiniJson(rU(f)).parse()); }
private static String rU(File f) {
 try { byte[] b = new byte[(int) f.length()]; DataInputStream i = new DataInputStream(new FileInputStream(f)); try { i.readFully(b); return new String(b, "UTF-8"); } finally { i.close(); } }
 catch (IOException e) { throw err(e.getMessage()); }
}
private static Map aM(Object o) { return o instanceof Map ? (Map) o : null; }
private static List aL(Object o) { return o instanceof List ? (List) o : null; }
private static Map sM(Map m, String k) { return m == null ? null : aM(m.get(k)); }
private static List sL(Map m, String k) { return m == null ? null : aL(m.get(k)); }
private static double nO(Map m, String k, double d) { return m.containsKey(k) ? num(m.get(k)) : d; }
private static double num(Object o) { if (o instanceof Number) { double d = ((Number) o).doubleValue(); if (Double.isFinite(d)) return d; } req(false, ": number " + o); return 0; }
private static long tL(Object o) { double d = num(o); req(d >= 0 && d == Math.rint(d), ": int " + o); return ((Number) o).longValue(); }
private static long vL(Object o) { if (o instanceof String) return ((String) o).codePointCount(0, ((String) o).length()); if (o instanceof Collection) return ((Collection) o).size(); if (o instanceof Map) return ((Map) o).size(); req(false, ": len " + o); return 0; }
private static boolean eqV(Object a, Object b) {
 if (a == b) return true; if (a == null || b == null) return false;
 if (a instanceof Number && b instanceof Number)
  return (a instanceof Long || a instanceof Integer) && (b instanceof Long || b instanceof Integer) ? ((Number) a).longValue() == ((Number) b).longValue() : Math.abs(((Number) a).doubleValue() - ((Number) b).doubleValue()) <= 1e-9;
 if (a instanceof List && b instanceof List) { List x = (List) a, y = (List) b; if (x.size() != y.size()) return false; for (int i = 0; i < x.size(); i++) if (!eqV(x.get(i), y.get(i))) return false; return true; }
 if (a instanceof Map && b instanceof Map) { Map x = (Map) a, y = (Map) b; if (x.size() != y.size()) return false; for (Object k : x.keySet()) if (!y.containsKey(k) || !eqV(x.get(k), y.get(k))) return false; return true; }
 return a.equals(b);
}
private static final class MiniJson {
 private final String s; private int p; MiniJson(String s) { this.s = s; }
 Object parse() { return val(); }
 private void ws() { while (p < s.length() && " \t\n\r".indexOf(s.charAt(p)) >= 0) p++; }
 private Object val() {
  ws(); char c = s.charAt(p);
  if (c == '{' || c == '[') {
   boolean o = c == '{'; char e = o ? '}' : ']'; p++; ws();
   Object r = o ? mapOf() : new ArrayList(); if (s.charAt(p) == e) { p++; return r; }
   for (;;) {
    if (o) { ws(); String k = str(); ws(); if (s.charAt(p++) != ':') throw err(":"); ((Map) r).put(k, val()); }
    else ((List) r).add(val());
    ws(); char x = s.charAt(p++); if (x == e) return r; if (x != ',') throw err(",");
   }
  }
  if (c == '"') return str();
  if (s.startsWith("true", p)) { p += 4; return true; }
  if (s.startsWith("false", p)) { p += 5; return false; }
  if (s.startsWith("null", p)) { p += 4; return null; }
  int st = p; boolean fl = false;
  while (p < s.length()) { char x = s.charAt(p); if ((x >= '0' && x <= '9') || x == '-' || x == '+') p++; else if (x == '.' || x == 'e' || x == 'E') { fl = true; p++; } else break; }
  String n = s.substring(st, p); return fl ? (Object) Double.parseDouble(n) : Long.parseLong(n);
 }
 private String str() {
  p++; StringBuilder b = new StringBuilder();
  for (char c; (c = s.charAt(p++)) != '"'; ) {
   if (c != '\\') b.append(c);
   else { char e = s.charAt(p++); int k = "nrtbf".indexOf(e); if (e == 'u') { b.append((char) Integer.parseInt(s.substring(p, p + 4), 16)); p += 4; } else b.append(k >= 0 ? "\n\r\t\b\f".charAt(k) : e); }
  }
  return b.toString();
 }
}
}
