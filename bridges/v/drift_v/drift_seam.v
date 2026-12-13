module drift_v

import x.json2 { Any }

fn (mut ctx DriftContext) seam_producer(target string, cid string, resolved_dir string) !(map[string]Any, map[string]Any) {
	view := load_contract_view(target, resolved_dir)!
	id := str_field(view, 'id')
	if id == ctx.contract_id {
		return error('cannot probe self seam "${id}"')
	}
	check_stubbable_case(view, cid)!
	plan := load_contract_plan(id, resolved_dir, view)
	ctx.record_input('.drift/seam-stub/${id}#${cid}', str_field(plan, 'digest'))
	return view, plan
}

pub fn (mut ctx DriftContext) check_seam_bounds(cid string, target string, producer_case string, execute AdverseExecuteFn, resolved_dir string) ! {
	_ := ctx.case_map(cid)!
	view, plan := ctx.seam_producer(target, producer_case, resolved_dir)!
	variants := arr_field(plan_case(plan, producer_case), 'stub_variants')
	if variants.len == 0 {
		return error('missing seam variants: ${target}#${producer_case}')
	}
	for variant in variants {
		raw := ctx.seam_payload(view, plan, producer_case, variant)!.json_str()
		ctx.check_variant(cid, raw, execute) or {
			return error('${target}#${producer_case} [seam counterexample: ${raw}]: ${err.msg()}')
		}
		if ctx.seam_mutant.len > 0 && !isnil(ctx.mut_target_checked) && unsafe { *ctx.mut_target_checked } {
			break
		}
	}
}

fn (mut ctx DriftContext) check_variant(cid string, raw string, execute AdverseExecuteFn) ! {
	ctx.check_projection(cid, execute(raw)!)!
}

fn (ctx &DriftContext) seam_payload(view map[string]Any, plan map[string]Any, cid string, payload Any) !Any {
	m := ctx.seam_mutant
	prefix := '/cases/${escape_pointer(ctx.mutant_case)}/seam/${escape_pointer(str_field(view, 'id'))}#${escape_pointer(cid)}/'
	path := str_field(m, 'path')
	if !path.starts_with(prefix) {
		return payload
	}
	parts := path[prefix.len..].split('/').map(unescape_pointer(it))
	proj := plan_side_pointers(plan, view, cid, 'then')
	ptr := pred_pointer(proj, parts[0])
	mut segs := pointer_segments(ptr)
	mut val := at(m, 'after')
	op := str_field(m, 'operator')
	if op == 'seam-drop-forbid-key' {
		segs << val.str()
	} else if parts.last() == 'max_len' || parts[1..] == ['len', 'max'] {
		actual := resolve_pointer(payload, ptr) or { return error('missing seam target ${ptr}') }
		n := val.int() - (len_of_actual(actual) or { return error('invalid seam length target') })
		if n <= 0 || n > 4096 {
			return error('invalid seam length increment')
		}
		if s := j_str(actual) {
			val = s + 'x'.repeat(n)
		} else if items := j_arr(actual) {
			val = [...items, ...[]Any{len: n, init: Any(0)}]
		} else {
			return error('invalid seam length target ${ptr}')
		}
	} else if parts.len > 1 && parts[1] !in ['eq', 'min', 'max', 'not_in'] {
		segs << parts[1..]
	}
	out := write_seam_value(payload, segs, val)!
	if out == payload {
		return error('seam mutant left stub unchanged')
	}
	ctx.mark_mutant_checked()
	return out
}

fn (ctx &DriftContext) mark_mutant_checked() {
	if !isnil(ctx.mut_target_checked) {
		unsafe { *ctx.mut_target_checked = true }
	}
}

fn write_seam_value(value Any, path []string, val Any) !Any {
	if path.len == 0 {
		return val
	}
	k := path[0]
	if m := j_map(value) {
		item := write_seam_value(at(m, k), path[1..], val)!
		mut out := m.clone()
		unsafe { out[k] = item }
		return Any(out)
	}
	if a := j_arr(value) {
		if i := array_index(k, a.len) {
			item := write_seam_value(a[i], path[1..], val)!
			mut out := a.clone()
			unsafe { out[i] = item }
			return Any(out)
		}
	}
	return error('cannot apply seam mutant at ${k}')
}
