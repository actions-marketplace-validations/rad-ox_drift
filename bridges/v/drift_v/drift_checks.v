module drift_v

import math
import x.json2 { Any }

const rel_keys = ['min', 'max', 'min_len', 'max_len', 'non_empty', 'le_field', 'ge_field', 'eq_field',
	'in', 'not_in', 'contains', 'prefix', 'suffix', 'sum_fields', 'allowed_keys', 'forbid_keys',
	'monotonic', 'sum_total', 'step_max_delta', 'approx', 'abs_tol', 'rel_tol', 'balance_fields',
	'unit', 'unit_conversion', 'eq', 'len', 'keys', 'peer', 'series', 'tol', 'convert_from']!

const no_obj = map[string]Any{}
const write_metrics = ['writes', 'operations', 'events']!

fn j_map(v json2.Any) ?map[string]json2.Any {
	return if v is map[string]json2.Any { v } else { none }
}

fn j_arr(v json2.Any) ?[]json2.Any {
	return if v is []json2.Any { v } else { none }
}

fn j_str(v Any) ?string {
	return if v is string { v } else { none }
}

fn j_bool(v Any) ?bool {
	return if v is bool { v } else { none }
}

fn at(m map[string]Any, k string) Any {
	return m[k] or { json2.Null{} }
}

fn map_field(m map[string]Any, k string) map[string]Any {
	return j_map(at(m, k)) or { no_obj }
}

fn arr_field(m map[string]Any, k string) []Any {
	return j_arr(at(m, k)) or { []Any{} }
}

fn str_field(m map[string]Any, k string) string {
	return (m[k] or { Any('') }).str()
}

fn bool_field(m map[string]Any, k string, def bool) bool {
	return j_bool(at(m, k)) or { def }
}

fn any_of(m map[string]Any, a string, b string) Any {
	return m[a] or { at(m, b) }
}

fn require_number(v Any, pred string, op string) !f64 {
	return as_finite_f64(v) or { error('${pred}: expected finite number for ${op}') }
}

fn desugar_03_rel(raw map[string]Any) map[string]Any {
	mut out := map[string]Any{}
	for k, v in raw {
		match k {
			'tol', 'len', 'keys' {
				ps := match k {
					'tol' { [['abs', 'abs_tol']!, ['rel', 'rel_tol']!]! }
					'len' { [['min', 'min_len']!, ['max', 'max_len']!]! }
					else { [['allow', 'allowed_keys']!, ['forbid', 'forbid_keys']!]! }
				}
				m := j_map(v) or { continue }
				for p in ps {
					if val := m[p[0]] {
						out[p[1]] = val
					}
				}
			}
			'peer' {
				m := j_map(v) or { continue }
				for pk in ['le', 'ge', 'eq'] {
					if ps := j_str(at(m, pk)) {
						out['${pk}_field'] = ps.trim_space()
					}
				}
				if sf := j_arr(at(m, 'sum')) {
					out['sum_fields'] = sf.map(Any(it.str().trim_space()))
				}
				if bm := j_map(at(m, 'balance')) {
					mut nb := map[string]Any{}
					for side in ['add', 'sub'] {
						if arr := j_arr(at(bm, side)) {
							nb[side] = arr.map(Any(it.str().trim_space()))
						}
					}
					out['balance_fields'] = nb
				}
			}
			'series' {
				for sk, sv in (j_map(v) or { continue }) {
					out[sk] = if sk == 'monotonic' && sv.str() in ['increasing', 'decreasing'] {
						Any('strictly_${sv.str()}')
					} else {
						sv
					}
				}
			}
			'convert_from' {}
			else {
				out[k] = v
			}
		}
	}
	eq := at(out, 'eq')
	if has_tolerance(out) && is_finite_num(eq) {
		out['approx'] = eq
		out.delete('eq')
	}
	return out
}

fn normalize_rel(raw map[string]Any, contract map[string]Any, pred string) !map[string]Any {
	mut out := desugar_03_rel(raw)
	cf := raw['convert_from'] or { return out }
	from := cf.str()
	units := j_map(contract['units'] or { at(raw, 'unit_conversion') }) or { no_obj }
	schema := map_field(map_field(map_field(contract, 'schema'), 'then'), pred)
	target := (schema['unit'] or { raw['unit'] or { Any('') } }).str()
	if target == from {
		return out
	}
	key := '${from}->${target}'
	ks := if target == '' { units.keys().filter(it.starts_with(key)) } else { [key] }
	v := if ks.len == 1 { at(units, ks[0]) } else { at(no_obj, '') }
	ratio := as_finite_f64(v) or { 0.0 }
	if ratio <= 0 {
		return error('${pred}: missing unit conversion from ${from}')
	}
	return apply_conv_scale(mut out, ratio)
}

fn scale_num_03(v Any, r f64) Any {
	return if n := as_finite_f64(v) { Any(n * r) } else { v }
}

fn apply_conv_scale(mut out map[string]Any, ratio f64) map[string]Any {
	if ratio == 1.0 {
		return out
	}
	for k in ['eq', 'approx', 'min', 'max', 'abs_tol', 'step_max_delta'] {
		v := out[k] or { continue }
		out[k] = scale_num_03(v, ratio)
	}
	for k in ['in', 'not_in'] {
		if arr := j_arr(at(out, k)) {
			out[k] = arr.map(scale_num_03(it, ratio))
		}
	}
	if st := out['sum_total'] {
		if stm := j_map(st) {
			mut sc := stm.clone()
			for k, v in stm {
				sc[k] = scale_num_03(v, ratio)
			}
			out['sum_total'] = sc
		} else {
			out['sum_total'] = scale_num_03(st, ratio)
		}
	}
	return out
}

fn plan_side_pointers(plan map[string]Any, view map[string]Any, case_id string, side string) map[string]string {
	pm := map_field(map_field(map_field(plan, 'cases'), case_id), '${side}_pointers')
	return if pm.len > 0 { string_fields(pm) } else { extract_side_projections(view, side) }
}

fn extract_side_projections(view map[string]Any, side string) map[string]string {
	proj := map_field(view, 'projections')
	mut out := string_fields(proj)
	out.delete('when')
	out.delete('then')
	for k, v in map_field(proj, side) {
		if v is string {
			out[k] = v
		}
	}
	return out
}

fn string_fields(fields map[string]Any) map[string]string {
	mut out := map[string]string{}
	for k, v in fields {
		if v is string {
			out[k] = v
		}
	}
	return out
}

fn pred_pointer(proj map[string]string, pred string) string {
	return proj[pred] or { '/' + escape_pointer(pred) }
}

pub fn escape_pointer(seg string) string {
	return seg.replace('~', '~0').replace('/', '~1')
}

pub fn unescape_pointer(seg string) string {
	return seg.replace('~1', '/').replace('~0', '~')
}

pub fn normalize_pointer(raw string) string {
	if raw == '' {
		return ''
	}
	colon := raw.index_u8(`:`)
	if colon > 0 && colon + 1 < raw.len && raw[colon + 1] == `/` {
		return raw[colon + 1..]
	}
	return if raw.starts_with('/') { raw } else { '/' + escape_pointer(raw) }
}

fn pointer_segments(raw string) []string {
	ptr := normalize_pointer(raw)
	return if ptr == '' { []string{} } else { ptr[1..].split('/').map(unescape_pointer(it)) }
}

fn array_index(key string, len int) ?int {
	i := key.int()
	return if i >= 0 && i < len && key == i.str() { i } else { none }
}

pub fn resolve_pointer(root Any, ptr string) ?Any {
	mut cur := root
	for seg in pointer_segments(ptr) {
		if m := j_map(cur) {
			cur = m[seg] or { return none }
		} else if a := j_arr(cur) {
			cur = a[array_index(seg, a.len)?]
		} else {
			return none
		}
	}
	return cur
}

pub fn is_finite_num(v Any) bool {
	return as_finite_f64(v) != none
}

pub fn as_finite_f64(v Any) ?f64 {
	n := match v {
		i64, int, i32, i16, i8, u64, u32, u16, u8, f64, f32 { v.f64() }
		else { return none }
	}

	return if math.is_finite(n) { n } else { none }
}

pub fn values_equal(a Any, b Any) bool {
	if a is bool || b is bool {
		return a == b
	}
	if order := compare_integers(a, b) {
		return order == 0
	}
	if fa := as_finite_f64(a) {
		fb := as_finite_f64(b) or { return false }
		return math.abs(fa - fb) <= 1e-9
	}
	if a is json2.Null || a is string {
		return a == b
	}
	if aa := j_arr(a) {
		ba := j_arr(b) or { return false }
		if aa.len != ba.len {
			return false
		}
		for i, item in aa {
			if !values_equal(item, ba[i]) {
				return false
			}
		}
		return true
	}
	if am := j_map(a) {
		bm := j_map(b) or { return false }
		if am.len != bm.len {
			return false
		}
		for k, va in am {
			if !values_equal(va, bm[k] or { return false }) {
				return false
			}
		}
		return true
	}
	return false
}

pub fn is_relational_table(v Any) bool {
	m := j_map(v) or { return false }
	return m.len > 0 && m.keys().all(it in rel_keys)
}

fn resolve_peer_target(doc Any, proj_then map[string]string, ref string) ?Any {
	if ref.starts_with('when.') {
		wk := ref[5..]
		dm := j_map(doc) or { return none }
		if v := dm[ref] {
			return v
		}
		for sk in ['when', 'before', '_when_env'] {
			if v := map_field(dm, sk)[wk] {
				return v
			}
		}
		return none
	}
	return resolve_pointer(doc, peer_pointer(proj_then, ref)?)
}

fn peer_pointer(proj map[string]string, ref string) ?string {
	key := ref.trim_string_left('then.')
	if key == '' { return none }
	return if key.starts_with('/') { key } else { pred_pointer(proj, key) }
}

fn len_of_actual(actual Any) ?int {
	return match actual {
		string { actual.len_utf8() }
		[]json2.Any { actual.len }
		map[string]json2.Any { actual.len }
		else { none }
	}
}

pub fn check_relational_leaf(doc Any, actual Any, raw_rel map[string]Any, proj_then map[string]string, pred string) ! {
	rel := normalize_rel(raw_rel, j_map(doc) or { no_obj }, pred)!
	check_rel(doc, actual, rel, proj_then, pred)!
}

pub fn eval_compiled_plan_case(contract_id string, case_id string, plan_case map[string]Any, doc Any) !(bool, []string) {
	mut need := map[string]bool{}
	return eval_compiled_plan_case_mut(contract_id, case_id, plan_case, doc, {}, mut need)
}

fn clause_peers(cl map[string]Any) map[string]string {
	mut peers := map[string]string{}
	for k, v in map_field(cl, 'peer_pointers') {
		peers[k.trim_string_left('then.')] = v.str()
	}
	return peers
}

fn plan_case(plan map[string]Any, cid string) map[string]Any {
	return map_field(map_field(plan, 'cases'), cid)
}

fn eval_compiled_plan_case_mut(contract_id string, case_id string, plan_case map[string]Any, doc Any, mut_rel map[string]Any, mut need map[string]bool) !(bool, []string) {
	clauses := j_arr(at(plan_case, 'clauses')) or {
		return false, []string{}
	}
	mut read_preds := []string{cap: clauses.len}
	for c_any in clauses {
		cm := j_map(c_any) or { continue }
		pred, cl_name := str_field(cm, 'pred'), str_field(cm, 'clause')
		ptr := (cm['pointer'] or { Any('/' + escape_pointer(pred)) }).str()
		raw_rel := mut_rel[cl_name] or { at(cm, 'rel') }
		rel := j_map(raw_rel) or {
			return error('${contract_id}.${case_id}: invalid compiled rel "${pred}"')
		}
		mut eval_doc := doc
		wp := map_field(cm, 'when_peers')
		if 'when_peers' in cm && doc is map[string]Any {
			mut copy_m := doc.clone()
			mut wenv := map_field(copy_m, '_when_env').clone()
			for wk, wv in wp {
				clean := wk.trim_string_left('when.')
				wenv[clean], copy_m['when.${clean}'] = wv, wv
			}
			copy_m['_when_env'] = wenv
			eval_doc = copy_m
		}
		root_keys := keys_guard(rel) && ptr == '/' + escape_pointer(pred)
		peers := clause_peers(cm)
		check_rel(eval_doc, projected_value(eval_doc, pred, ptr, root_keys)!, rel, peers, pred)!
		obs_clause_paths(mut need, doc, peers, ptr, rel, root_keys)
		if cl_name.starts_with('then.') && pred !in read_preds {
			read_preds << pred
		}
	}
	return true, read_preds
}

fn keys_guard(rel map[string]Any) bool {
	return 'allowed_keys' in rel || 'forbid_keys' in rel
}

fn projected_value(doc Any, pred string, ptr string, root_keys bool) !Any {
	if root_keys {
		return (j_map(doc) or { no_obj })[pred] or { doc }
	}
	return resolve_pointer(doc, ptr) or { error('missing pointer "${ptr}" for predicate "${pred}"') }
}

fn has_tolerance(rel map[string]Any) bool {
	return 'abs_tol' in rel || 'rel_tol' in rel
}

fn rel_tolerance(rel map[string]Any, magnitude f64) f64 {
	return (as_finite_f64(at(rel, 'abs_tol')) or { 0.0 }) +
		(as_finite_f64(at(rel, 'rel_tol')) or { 0.0 }) * magnitude
}

fn within(op string, n f64, target f64, tol f64) bool {
	return match op {
		'min', 'ge_field' { n >= target - tol }
		'max', 'le_field' { n <= target + tol }
		else { math.abs(n - target) <= tol }
	}
}

fn check_numeric_bound(pred string, op string, actual Any, bound Any, tol f64) ! {
	ok := if order := compare_integers(actual, bound) {
		if op in ['min', 'ge_field'] { order >= 0 } else { order <= 0 }
	} else {
		n := require_number(actual, pred, op)!
		target := require_number(bound, pred, op)!
		within(op, n, target, tol)
	}
	if !ok {
		return rel_error(pred, op)
	}
}

fn rel_error(pred string, operator string) IError {
	return error('${pred}: ${operator} violated')
}

fn check_rel(doc Any, act Any, rel map[string]Any, proj map[string]string, pred string) ! {
	if eq_v := rel['eq'] {
		if !values_equal(act, eq_v) {
			return error('${pred}: mismatch on eq: got ${act.json_str()}, expected ${eq_v.json_str()}')
		}
	}
	if keys_guard(rel) {
		fields := j_map(act) or {
			return rel_error(pred, 'object key guard')
		}
		if allow := rel['allowed_keys'] {
			list := j_arr(allow) or { return error('${pred}: invalid allowed_keys') }
			for k, v in fields {
				if Any(k) !in list && !(k in ['_frame', '_when_env'] && v is map[string]Any) {
					return error('${pred}: "${k}" outside allowed_keys')
				}
			}
		}
		if forbid := rel['forbid_keys'] {
			root := act == doc
			if key := j_str(forbid) {
				if !scan_key(act, key, root, 0)! {
					return rel_error(pred, 'drop-forbid-key mutant')
				}
			} else {
				list := j_arr(forbid) or { return error('${pred}: invalid forbid_keys') }
				for item in list {
					key := j_str(item) or { continue }
					if scan_key(act, key, root, 0)! {
						return error('${pred}: forbidden key "${key}"')
					}
				}
			}
		}
	}
	for op in ['not_in', 'in'] {
		value := rel[op] or { continue }
		if list := j_arr(value) {
			if (op == 'in') != list.any(values_equal(act, it)) || (op == 'not_in' && act is json2.Null) {
				return rel_error(pred, op)
			}
		} else if op == 'not_in' && (act is json2.Null || !values_equal(act, value)) {
			return rel_error(pred, op)
		}
	}
	is_seq_tuning := 'monotonic' in rel || 'step_max_delta' in rel || 'sum_total' in rel
	abs_tol := as_finite_f64(at(rel, 'abs_tol')) or { 1e-9 }
	tol := if abs_tol >= 0 { abs_tol } else { 1e-9 }
	for op in ['min', 'max'] {
		bound := rel[op] or { continue }
		if !is_seq_tuning {
			check_numeric_bound(pred, op, act, bound, 1e-9)!
		} else if items := j_arr(act) {
			for item in items {
				check_numeric_bound(pred, op, item, bound, tol)!
			}
		}
	}
	if ap_v := rel['approx'] {
		af := require_number(act, pred, 'approx')!
		apf := require_number(ap_v, pred, 'approx')!
		if !has_tolerance(rel) {
			return rel_error(pred, 'approx without tolerance')
		}
		ab := require_number(rel['abs_tol'] or { Any(0) }, pred, 'abs_tol')!
		rt := require_number(rel['rel_tol'] or { Any(0) }, pred, 'rel_tol')!
		if ab < 0.0 || rt < 0.0 || math.abs(af - apf) > ab + rt * math.abs(apf) {
			return rel_error(pred, 'approx')
		}
	}
	for op in ['balance_fields', 'sum_fields'] {
		op_v := rel[op] or { continue }
		af := require_number(act, pred, op)!
		mut total := 0.0
		mut mag := 0.0
		groups := if op == 'sum_fields' {
			[j_arr(op_v) or { return rel_error(pred, op) }]
		} else {
			balance := j_map(op_v) or { return rel_error(pred, op) }
			[arr_field(balance, 'add'), arr_field(balance, 'sub')]
		}
		for sgn_idx, items in groups {
			sgn := if sgn_idx == 0 { 1.0 } else { -1.0 }
			for item in items {
				s := j_str(item) or { continue }
				peer := resolve_peer_target(doc, proj, s) or { return error('${pred}: missing ${op} "${s}"') }
				pf := require_number(peer, pred, s)!
				total += sgn * pf
				mag += math.abs(pf)
			}
		}
		ptol := if has_tolerance(rel) { rel_tolerance(rel, mag) } else { 1e-9 }
		if math.abs(af - total) > ptol {
			return rel_error(pred, op)
		}
	}
	for op in ['min_len', 'max_len', 'non_empty'] {
		value := rel[op] or { continue }
		if op == 'non_empty' && value !is bool {
			continue
		}
		length := len_of_actual(act) or { return rel_error(pred, op) }
		ok := if op == 'non_empty' {
			value.bool() == (length > 0)
		} else {
			limit := require_number(value, pred, op)!
			if op == 'min_len' {
				f64(length) >= math.trunc(limit)
			} else {
				f64(length) <= math.trunc(limit)
			}
		}
		if !ok {
			return rel_error(pred, op)
		}
	}
	for sk in ['prefix', 'suffix'] {
		if sub := j_str(at(rel, sk)) {
			s := j_str(act) or { return rel_error(pred, sk) }
			if !(if sk == 'prefix' { s.starts_with(sub) } else { s.ends_with(sub) }) {
				return rel_error(pred, sk)
			}
		}
	}
	if ct_v := rel['contains'] {
		reqs := j_arr(ct_v) or { [ct_v] }
		for needle in reqs {
			ok := if arr := j_arr(act) {
				arr.any(values_equal(it, needle))
			} else if s := j_str(act) {
				s.contains(j_str(needle) or { return rel_error(pred, 'contains') })
			} else {
				false
			}
			if !ok {
				return rel_error(pred, 'contains')
			}
		}
	}
	for fk in ['eq_field', 'le_field', 'ge_field'] {
		ref_s := j_str(at(rel, fk)) or { continue }
		peer := resolve_peer_target(doc, proj, ref_s) or { return error('${pred}: missing ${fk} "${ref_s}"') }
		if fk != 'eq_field' {
			check_numeric_bound(pred, fk, act, peer, 1e-9)!
		} else if !values_equal(act, peer) {
			return error('${pred}: does not equal eq_field "${ref_s}"')
		}
	}
	for op in ['monotonic', 'step_max_delta'] {
		arg := rel[op] or { continue }
		arr := j_arr(act) or { return rel_error(pred, op) }
		delta := if op == 'step_max_delta' { require_number(arg, pred, op)! } else { 0.0 }
		if arr.len == 0 || (op == 'step_max_delta' && delta <= 0) {
			return rel_error(pred, op)
		}
		mut prev := require_number(arr[0], pred, op)!
		for i := 1; i < arr.len; i++ {
			cur := require_number(arr[i], pred, op)!
			ok := if op == 'step_max_delta' {
				math.abs(cur - prev) <= delta + tol
			} else {
				match arg.str() {
					'non_decreasing' { prev - tol <= cur }
					'strictly_increasing' { prev + tol < cur }
					'non_increasing' { prev + tol >= cur }
					'strictly_decreasing' { prev - tol > cur }
					else { false }
				}
			}
			if !ok {
				return error('${pred}: ${op} ${arg} violated at index ${i}')
			}
			prev = cur
		}
	}
	if st_v := rel['sum_total'] {
		if is_relational_table(act) {
			return rel_error(pred, 'sum_total')
		}
		vals := j_arr(act) or {
			m := j_map(act) or { return rel_error(pred, 'sum_total') }
			m.values()
		}
		if vals.len == 0 {
			return rel_error(pred, 'sum_total')
		}
		mut total := 0.0
		for it in vals {
			total += require_number(it, pred, 'sum_total')!
		}
		stm := j_map(st_v) or {
			{
				'eq': st_v
			}
		}
		for op in ['eq', 'min', 'max'] {
			limit := stm[op] or { continue }
			if !within(op, total, require_number(limit, pred, 'sum_total')!, tol) {
				return rel_error(pred, 'sum_total.${op}')
			}
		}
	}
}

fn is_write_resource_allowed(res string, allowed []Any) bool {
	base := res.all_before('#')
	return allowed.any(it is string && (it == res || it == base
		|| (res == base && it.str().all_before('#') == res)))
}

fn forbidden_writes_of(view map[string]Any, case_id string) []string {
	allowed := j_arr(at(plan_case(view, case_id), 'writes')) or { return []string{} }
	return arr_field(map_field(view, 'scope'), 'writes')
		.filter(it is string && !is_write_resource_allowed(it.str(), allowed)).map(it.str())
}

fn verify_single_frame_obs(pfx string, res string, obs Any, is_ambient bool) ! {
	missing := '${pfx}: frame observation for "${res}" requires counts or snapshots'
	m := j_map(obs) or {
		if as_finite_f64(obs) == none {
			return error(missing)
		}
		{
			'writes': obs
		}
	}
	mut checked := false
	for wk in write_metrics {
		wv := m[wk] or { continue }
		n := frame_count(wv)
		if n < 0 || n != math.trunc(n) {
			return error('${pfx}: invalid frame ${wk} for "${res}"')
		}
		if n > 0 {
			label := if is_ambient {
				'undeclared write on perimeter resource'
			} else {
				'frame violation on resource'
			}
			count := if a := j_arr(wv) { a.len.str() } else { n.str() }
			return error('${pfx}: ${label} "${res}": expected 0 writes, observed ${count}')
		}
		checked = true
	}
	if 'before' in m && 'after' in m {
		if !values_equal(at(m, 'before'), at(m, 'after')) {
			label := if is_ambient {
				'undeclared state mutation on perimeter resource'
			} else {
				'frame state mutation on resource'
			}
			return error('${pfx}: ${label} "${res}": before and after snapshots differ')
		}
		return
	}
	if !checked {
		return error(missing)
	}
}

fn frame_count(v Any) f64 {
	return if a := j_arr(v) { f64(a.len) } else { as_finite_f64(v) or { -1.0 } }
}
