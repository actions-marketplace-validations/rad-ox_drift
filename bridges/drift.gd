# Zero-dependency GDScript 4.3+ forward verification bridge for DRIFT (Godot Engine).
# Conforms to drift.bridge-capabilities/1.
class_name DriftBridge
extends RefCounted

const VERSION: String = "drift.gdscript@0.16.2"
const BRIDGE_RUNTIME_BASELINE: String = "gdscript-4.3"
const CAPABILITIES: Array[String] = [
	"predicates",
	"forbid_keys",
	"not_in",
	"tuning_invariants",
	"case_frames",
	"counterexample_replay",
	"sim_receipt",
]

static func bridge_capabilities() -> Dictionary:
	return {
		"schema": "drift.bridge-capabilities/1",
		"bridge": "drift.gdscript",
		"version": VERSION,
		"runtime_baseline": BRIDGE_RUNTIME_BASELINE,
		"capabilities": CAPABILITIES,
	}

static func require_capabilities(required: Array) -> void:
	for cap in required:
		if not CAPABILITIES.has(str(cap)):
			push_error("bridge.capability_unsupported:" + str(cap))

static func is_frame_metadata_envelope(val: Variant) -> bool:
	if not val is Dictionary: return false
	for e in val.values():
		if (e is int and e >= 0) or (e is float and is_finite(e) and e >= 0 and e == floor(e)): continue
		if not e is Dictionary or e.keys().any(func(k): return k not in ["writes", "operations", "events", "before", "after", "observed"]): return false
	return true

static func has_key_recursive(val: Variant, fk: String, is_root: bool = true) -> bool:
	return scan_key(val, fk, is_root, 0) != 0

static func scan_key(val: Variant, fk: String, is_root: bool, depth: int) -> int:
	if depth > 64: return -1
	if val is Array:
		for item in val:
			var r := scan_key(item, fk, false, depth + 1)
			if r != 0: return r
		return 0
	if not val is Dictionary: return 0 if typeof(val) in [TYPE_NIL, TYPE_BOOL, TYPE_INT, TYPE_FLOAT, TYPE_STRING] else -1
	if val.get("_truncated") == true or val.get("__truncated__") == true: return -1
	if val.has(fk): return 1
	for k in val:
		if is_root and str(k) == "_frame" and is_frame_metadata_envelope(val[k]): continue
		var r := scan_key(val[k], fk, false, depth + 1)
		if r != 0: return r
	return 0

static func _is_num(v: Variant) -> bool:
	return v is int or (v is float and is_finite(v))

static func check_bounds(actual: float, bounds: Dictionary, scale: float = 1.0) -> bool:
	return (not bounds.has("min") or actual + 1e-9 >= float(bounds["min"]) * scale) and (not bounds.has("max") or actual - 1e-9 <= float(bounds["max"]) * scale)

const KNOWN_REL: Array[String] = ["eq", "min", "max", "len", "min_len", "max_len", "non_empty", "prefix", "suffix", "contains", "in", "not_in", "forbid_keys", "allowed_keys", "monotonic", "step_max_delta", "sum_total", "approx", "abs_tol", "rel_tol", "balance_fields", "unit", "unit_conversion"]

static func check_value(key: String, actual: Variant, expected: Variant) -> bool:
	if not expected is Dictionary:
		return actual == expected
	var exp: Dictionary = expected
	if exp.is_empty() or exp.keys().any(func(k): return not KNOWN_REL.has(str(k))):
		return false
	if exp.has("eq"):
		var ev: Variant = exp["eq"]
		if (absf(float(actual) - float(ev)) > 1e-9 if (ev is float or ev is int) else actual != ev):
			return false
	if exp.has("approx"):
		var ap := float(exp["approx"])
		var at := float(exp.get("abs_tol", 0.0))
		var rt := float(exp.get("rel_tol", 0.0))
		if (not exp.has("abs_tol") and not exp.has("rel_tol")) or at < 0.0 or rt < 0.0 or absf(float(actual) - ap) > at + rt * absf(ap):
			return false
	var ord := exp.has("monotonic"); var bstep := exp.has("step_max_delta"); var has_mm := exp.has("min") or exp.has("max")
	if has_mm and not (ord or bstep or exp.has("sum_total")) and (not _is_num(actual) or not check_bounds(float(actual), exp)):
		return false
	var al := actual.length() if actual is String else (actual.size() if (actual is Array or actual is Dictionary) else -1)
	if (exp.has("len") and (al < 0 or al != int(exp["len"]))) or (exp.has("min_len") and (al < 0 or al < int(exp["min_len"]))) or (exp.has("max_len") and (al < 0 or al > int(exp["max_len"]))) or (exp.has("non_empty") and (al < 0 or (al <= 0 if bool(exp["non_empty"]) else al != 0))): return false
	if exp.has("in") and (not exp["in"] is Array or not exp["in"].has(actual)): return false
	if exp.has("allowed_keys"):
		if not actual is Dictionary or not exp["allowed_keys"] is Array: return false
		var ak: Array = exp["allowed_keys"]
		for k in actual:
			if not (str(k) == "_frame" and is_frame_metadata_envelope(actual[k])) and not ak.has(str(k)): return false
	if exp.has("prefix") and (not actual is String or not actual.begins_with(str(exp["prefix"]))): return false
	if exp.has("suffix") and (not actual is String or not actual.ends_with(str(exp["suffix"]))): return false
	if exp.has("contains"):
		var nd = exp["contains"]
		if not (actual.contains(str(nd)) if actual is String else (actual.has(nd) if actual is Array else false)): return false
	if exp.has("not_in") and (actual == null or exp["not_in"].has(actual)): return false
	if exp.has("forbid_keys"):
		if not actual is Dictionary: return false
		var fk: Variant = exp["forbid_keys"]
		if fk is String:
			if scan_key(actual, fk, true, 0) != 1: return false
		elif (fk as Array).any(func(k): return has_key_recursive(actual, str(k), true)):
			return false
	var bad_num := func(x): return not _is_num(x) or (has_mm and not check_bounds(float(x), exp))
	if ord or bstep:
		if not actual is Array or actual.is_empty() or actual.any(bad_num): return false
		var mode := str(exp.get("monotonic", "")); var delta := float(exp.get("step_max_delta", 0.0))
		if bstep and delta <= 0.0: return false
		for i in range(1, actual.size()):
			var p := float(actual[i - 1]); var c := float(actual[i])
			if (bstep and absf(c - p) > delta + 1e-9) or (ord and not (p - 1e-9 <= c if mode == "non_decreasing" else p + 1e-9 < c if mode == "strictly_increasing" else p + 1e-9 >= c if mode == "non_increasing" else p - 1e-9 > c if mode == "strictly_decreasing" else false)): return false
	if exp.has("sum_total"):
		if actual is Dictionary and not actual.is_empty() and actual.keys().all(func(k): return KNOWN_REL.has(str(k))): return false
		var vals: Array = actual if actual is Array else (actual.values() if actual is Dictionary else [])
		if vals.is_empty() or vals.any(bad_num): return false
		var total := 0.0
		for x in vals: total += float(x)
		var st = exp["sum_total"]
		if st is Dictionary:
			if (st.has("eq") and absf(total - float(st["eq"])) > 1e-9) or not check_bounds(total, st): return false
		elif absf(total - float(st)) > 1e-9: return false
	return true

static func check_frame(scope_writes: Array, allowed_writes: Array, frames: Dictionary, read_keys: Array) -> bool:
	for r in frames:
		var f = frames[r]
		if not f is Dictionary: return false
		if not f.has("writes") and f.get("observed", true) == false: continue
		var w = f.get("writes")
		if not w is int or w < 0 or (w != 0 and not allowed_writes.has(r)): return false
	for r in scope_writes:
		if allowed_writes.has(r) or (frames.has(r) and frames[r].get("observed", true) != false): read_keys.append("@frame:" + str(r))
	return true

static func _ptr_get(doc: Variant, ptr: String) -> Array:
	var cur: Variant = doc
	for seg in ptr.trim_prefix("/").split("/", false):
		var k := seg.replace("~1", "/").replace("~0", "~")
		if not cur is Dictionary or not cur.has(k): return [false, null]
		cur = cur[k]
	return [true, cur]

static func check_plan_case(plan_case: Dictionary, observed: Dictionary, frames: Dictionary = {}) -> bool:
	for cl in plan_case.get("clauses", []):
		if not cl is Dictionary: continue
		var pred := str(cl.get("pred", ""))
		var got := _ptr_get(observed, str(cl.get("pointer", "/" + pred)))
		if not got[0]: return false
		var cur: Variant = got[1]
		if not (cl.get("rel") is Dictionary): return false
		var rel: Dictionary = cl["rel"]
		if not rel.is_empty() and not check_value(pred, cur, rel): return false
		if rel.get("balance_fields") is Dictionary:
			var bm: Dictionary = rel["balance_fields"]
			var pp: Dictionary = cl.get("peer_pointers", {})
			var tot := 0.0
			var mag := 0.0
			for side in ["add", "sub"]:
				var sgn := 1.0 if side == "add" else -1.0
				for r in bm.get(side, []):
					var pg := _ptr_get(observed, str(pp.get(str(r), "/" + str(r))))
					if not pg[0] or pg[1] == null: return false
					tot += sgn * float(pg[1])
					mag += absf(float(pg[1]))
			var ptol := (float(rel.get("abs_tol", 0.0)) + float(rel.get("rel_tol", 0.0)) * mag) if (rel.has("abs_tol") or rel.has("rel_tol")) else 1e-9
			if absf(float(cur) - tot) > ptol: return false
	return not bool(plan_case.get("enforces_frame", false)) or check_frame(frames.keys(), plan_case.get("permitted_writes", []), frames, [])

static func replay_counterexamples(contract_id: String, case_id: String, fixtures: Array, runner: Callable) -> int:
	var n := 0
	for fx in fixtures:
		if str(fx.get("contract", "")) == contract_id and str(fx.get("case", "")) == case_id:
			runner.call(fx.get("witness", {}).get("when", {}))
			n += 1
	return n
