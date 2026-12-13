module drift_v

import crypto.sha256
import os
import x.json2 { Any }

pub const adapter_id = 'drift_v.v@0.15.0'
pub const bridge_version = '0.15.0'
pub const bridge_runtime_baseline = 'v-0.5.3'
pub const bridge_capabilities_list = ['allowed_keys', 'case_frames', 'counterexample_replay',
	'forbid_keys', 'inventory_sidecar', 'mutants', 'not_in', 'predicates', 'projections',
	'relational_bounds', 'stubs']!

const env_keys = ['adapter', 'config', 'deps', 'drift', 'policy', 'runner', 'toolchain']!

pub struct RunOptions {
pub:
	contract            string
	test                string
	cases               []string
	level               string = 'unit'
	resolved_dir        string
	events_dir          string
	mutation_events_dir string
}

pub struct DriftContext {
pub:
	contract_id    string
	test_id        string
	canonical_test string
	cases          []string
	level          string
	// Shared with read-only when accessors.
	mut_target_checked &bool = unsafe { nil }
pub mut:
	view            map[string]Any
	plan            map[string]Any
	read_keys       map[string]map[string]bool
	inputs          map[string]string
	touched_symbols []string
	observations    map[string]Any
	obs_frames      map[string][]string
	self_stubbed    bool
	in_mutation     bool
	mutant_case     string
	mutant_rel      map[string]Any
	seam_mutant     map[string]Any
}

pub fn normalize_crlf_bytes(raw []u8) []u8 {
	if 0 in raw {
		return raw
	}
	mut out := []u8{cap: raw.len}
	for i := 0; i < raw.len; i++ {
		if i + 1 < raw.len && raw[i] == 13 && raw[i + 1] == 10 {
			out << 10
			i++
		} else {
			out << raw[i]
		}
	}
	return out
}

pub fn hash_fixture_bytes(raw []u8) string {
	return 'sha256:${sha256.hexhash(normalize_crlf_bytes(raw).bytestr())}'
}

pub fn canonical_test_id(test string) !(string, string, string) {
	trimmed := test.trim_space()
	hash := trimmed.index_u8(`#`)
	if hash <= 0 || hash + 1 >= trimmed.len {
		return error('test id "${test}" must have form <class>#<method>')
	}
	cls := trimmed[..hash]
	mut mth := trimmed[hash + 1..]
	idx := mth.index_any('([')
	if idx >= 0 {
		mth = mth[..idx]
	}
	mth = mth.trim_space()
	if mth == '' || mth.contains('#') {
		return error('invalid test id "${test}"')
	}
	return cls, mth, '${cls}#${mth}'
}

fn resolve_env_map() !map[string]Any {
	raw := os.getenv('DRIFT_ENV').trim_space()
	pk := os.getenv('DRIFT_PROOF_KEY').trim_space()
	if raw == '' && pk !in ['1', 'true'] {
		return {}
	}
	values := [adapter_id, 'default', 'none', bridge_version, 'core@1', 'v-test', 'v@0.15.0']!
	mut base := map[string]Any{}
	for i, key in env_keys {
		base[key] = values[i]
	}
	if raw != '' {
		for k, v in (decode_object(raw) or { return error('DRIFT_ENV must be a JSON object') }) {
			s := (j_str(v) or { '' }).trim_space()
			if k !in base || s == '' {
				return error('invalid DRIFT_ENV key "${k}"')
			}
			base[k] = s
		}
	}
	return base
}

fn find_up(start string, rel string, matches fn (string) bool) string {
	mut dir := start
	for {
		cand := os.join_path(dir, rel)
		if matches(cand) {
			return cand
		}
		parent := os.dir(dir)
		if parent == dir {
			return ''
		}
		dir = parent
	}
}

fn find_drift_cli() string {
	raw := os.getenv('DRIFT_CLI').trim_space()
	if raw != '' {
		return raw
	}
	bin := find_up(os.getwd(), os.join_path('.build', 'drift'), os.is_executable)
	return if bin == '' { 'drift' } else { bin }
}

fn from_env(option string, key string) string {
	return if option != '' { option } else { os.getenv(key).trim_space() }
}

fn load_contract_plan(contract_id string, resolved_dir string, view map[string]Any) map[string]Any {
	rdir := from_env(resolved_dir, 'DRIFT_RESOLVED')
	// No fallback: plan must match this generation.
	if rdir == '' { return no_obj }
	txt := os.read_file(os.join_path(rdir, '.plans', '${contract_id}.plan.json')) or { return {} }
	pm := decode_object(txt) or { return {} }
	pdig := str_field(pm, 'digest')
	valid := str_field(pm, 'schema') == 'drift.bridge-plan/2' && pdig != ''
		&& pdig in [str_field(view, 'digest'), str_field(view, 'ref')]
	return if valid { pm } else { no_obj }
}

fn load_contract_view(contract_id string, resolved_dir string) !map[string]Any {
	sd := resolve_state_dir(os.getwd())!
	rdir := from_env(resolved_dir, 'DRIFT_RESOLVED')
	if rdir != '' {
		p := os.join_path(rdir, '${contract_id}.json')
		txt := os.read_file(p) or { return error('cannot read resolved view ${p}') }
		return decode_object(txt) or { error('invalid resolved view ${p}: ${err.msg()}') }
	}
	rel := os.join_path('.drift', 'contracts', '${contract_id}.toml')
	toml_path := if sd != '' { os.join_path(sd, rel) } else { find_up(os.getwd(), rel, os.is_file) }
	if toml_path == '' || (sd != '' && !os.is_file(toml_path)) {
		return error('contract not found: ${contract_id}')
	}
	mut args := [find_drift_cli(), 'show', toml_path, '--as', 'json']
	if sd != '' {
		args << ['--state-dir', sd]
	}
	res := os.exec(args)
	if res.exit_code != 0 {
		return error('drift show ${toml_path}: ${res.output}')
	}
	return decode_object(res.output) or { error('invalid JSON from drift show: ${err.msg()}') }
}

fn (ctx &DriftContext) case_map(cid string) !map[string]Any {
	if ctx.in_mutation && ctx.seam_mutant.len == 0 && ctx.mutant_case == cid {
		ctx.mark_mutant_checked()
	}
	if cid !in ctx.cases {
		return error('case "${cid}" is not tagged on test "${ctx.test_id}"')
	}
	return find_case(ctx.view, cid)
}

pub fn (mut ctx DriftContext) each_case(cb fn (mut DriftContext, string) !) ! {
	if ctx.in_mutation {
		cb(mut ctx, ctx.mutant_case)!
		return
	}
	for cid in ctx.cases {
		cb(mut ctx, cid)!
	}
}

fn (mut ctx DriftContext) mark_read(case_id string, key string) {
	if case_id !in ctx.read_keys {
		ctx.read_keys[case_id] = map[string]bool{}
	}
	ctx.read_keys[case_id][key] = true
}

fn (ctx &DriftContext) unwrap_if_03(val Any) Any {
	m := j_map(val) or { return val }
	if m.len == 1 && str_field(ctx.view, 'drift') == '0.3' {
		return m['eq'] or { val }
	}
	return val
}

pub fn (ctx &DriftContext) when_any(case_id string, key string) !Any {
	return ctx.predicate(case_id, 'when', key)
}

fn (ctx &DriftContext) predicate(cid string, side string, key string) !Any {
	c := ctx.case_map(cid)!
	m := j_map(at(c, side)) or { return error('case "${cid}" has no ${side}') }
	return ctx.unwrap_if_03(m[key] or { return error('case "${cid}" has no ${side}."${key}"') })
}

pub fn (ctx &DriftContext) when_str(case_id string, key string) !string {
	return j_str(ctx.when_any(case_id, key)!) or { error('when."${key}" is not a string') }
}

pub fn (ctx &DriftContext) when_int(case_id string, key string) !i64 {
	return signed_number(ctx.when_any(case_id, key)!)
}

pub fn (ctx &DriftContext) find_when_str(case_id string, key string, fallback string) string {
	return ctx.when_str(case_id, key) or { fallback }
}

pub fn (mut ctx DriftContext) then_any(case_id string, key string) !Any {
	val := ctx.predicate(case_id, 'then', key)!
	ctx.mark_read(case_id, key)
	return val
}

pub fn (mut ctx DriftContext) then_str(case_id string, key string) !string {
	return j_str(ctx.then_any(case_id, key)!) or { error('then."${key}" is not a string') }
}

pub fn (mut ctx DriftContext) then_int(case_id string, key string) !i64 {
	return signed_number(ctx.then_any(case_id, key)!)
}

pub fn (mut ctx DriftContext) then_bool(case_id string, key string) !bool {
	return j_bool(ctx.then_any(case_id, key)!) or { error('then."${key}" is not a bool') }
}

pub fn (mut ctx DriftContext) record_input(rel_path string, digest string) {
	if !ctx.in_mutation {
		ctx.inputs[rel_path.replace('\\', '/').trim_left('/')] = digest
	}
}

pub fn (mut ctx DriftContext) read_fixture(rel_path string) !string {
	raw := os.read_bytes(rel_path) or { return error('cannot read fixture "${rel_path}"') }
	ctx.record_input(rel_path, hash_fixture_bytes(raw))
	return raw.bytestr()
}

pub fn (mut ctx DriftContext) verify_golden(rel_path string, actual string) ! {
	expected_raw := os.read_bytes(rel_path) or { return error('cannot read golden "${rel_path}"') }
	exp_dig := hash_fixture_bytes(expected_raw)
	ctx.record_input(rel_path, exp_dig)
	if exp_dig != hash_fixture_bytes(actual.bytes()) {
		return error('golden mismatch for "${rel_path}"')
	}
}

pub type AdverseExecuteFn = fn (string) !string

pub fn (mut ctx DriftContext) check_adverse(cid string, variants []string, exec AdverseExecuteFn) ! {
	cm := ctx.case_map(cid)!
	pfx := '${ctx.contract_id}.${cid}'
	if variants.len == 0 {
		return error('${pfx}: no adverse variants')
	}
	ptrs := plan_side_pointers(ctx.plan, ctx.view, cid, 'when')
	for v_json in variants {
		v_doc := decode_observation(v_json)!
		_ = check_bola_variant_pair(pfx, v_doc)!
		if v_doc is map[string]Any {
			for wk, wexp in map_field(cm, 'when') {
				act := resolve_pointer(v_doc, pred_pointer(ptrs, wk)) or { continue }
				if !values_equal(act, wexp) {
					return error('${pfx}.when.${wk} fixture mismatch')
				}
			}
		}
		ctx.check_variant(cid, v_json, exec)!
	}
}

fn is_unobserved_frame_entry(obs Any) bool {
	return if m := j_map(obs) { !bool_field(m, 'observed', true) } else { false }
}

fn verify_frame_entry(pfx string, res string, obs Any, is_ambient bool, strict bool) !bool {
	unobserved := is_unobserved_frame_entry(obs)
	m := j_map(obs) or { no_obj }
	if !unobserved || write_metrics.any(it in m) || ('before' in m && 'after' in m) {
		verify_single_frame_obs(pfx, res, obs, is_ambient)!
	}
	if unobserved && strict {
		lbl := if is_ambient { 'perimeter resource "${res}"' } else { '"${res}"' }
		return error('${pfx}: frame.observer_missing for ${lbl}')
	}
	return !unobserved
}

pub fn (mut ctx DriftContext) check_frame(case_id string, frame_json string) ! {
	_ := ctx.case_map(case_id)!
	ctx.check_frame_map(case_id, decode_object(frame_json)!, true)!
}

fn (mut ctx DriftContext) check_frame_map(cid string, fmap map[string]Any, strict bool) ! {
	forbidden := forbidden_writes_of(ctx.view, cid)
	pfx := '${ctx.contract_id}.${cid}'
	mut checked := map[string]bool{}
	mut all_obs := true
	mut obs_writes := []string{cap: fmap.len}
	for res in forbidden {
		base_res := res.all_before('#')
		checked[res], checked[base_res] = true, true
		key := if res in fmap { res } else { base_res }
		obs := fmap[key] or {
			if strict {
				return error('${pfx}: missing frame observation for "${res}"')
			}
			all_obs = false
			continue
		}
		if verify_frame_entry(pfx, res, obs, false, strict)! {
			ctx.mark_read(cid, '@frame:${res}')
		} else {
			all_obs = false
		}
	}
	allowed := j_arr(at(plan_case(ctx.view, cid), 'writes')) or {
		arr_field(map_field(ctx.view, 'scope'), 'writes')
	}
	mut fkeys := fmap.keys()
	fkeys.sort()
	for k in fkeys {
		obs_k := fmap[k] or { continue }
		if is_unobserved_frame_entry(obs_k) {
			all_obs = false
		}
		if frame_entry_wrote(obs_k) {
			obs_writes << k
		}
		if k !in checked && !is_write_resource_allowed(k, allowed) {
			_ = verify_frame_entry(pfx, k, obs_k, true, strict)!
		}
	}
	if !ctx.in_mutation {
		if all_obs && (forbidden.len > 0 || obs_writes.len > 0) {
			ctx.obs_frames[cid] = obs_writes
		} else {
			ctx.obs_frames.delete(cid)
		}
	}
}

pub fn (mut ctx DriftContext) check_struct[T](cid string, obs T) ! {
	ctx.check_projection(cid, json2.encode(obs, json5: true))!
}

pub fn (mut ctx DriftContext) check_projection(cid string, payload_json string) ! {
	doc := decode_observation(payload_json) or {
		ctx.observations.delete(cid)
		return error('invalid observation JSON: ${err.msg()}')
	}
	ctx.check_value(cid, doc)!
}

pub fn (mut ctx DriftContext) check_value(cid string, orig_doc Any) ! {
	if !ctx.in_mutation {
		ctx.observations.delete(cid)
	}
	cm := ctx.case_map(cid)!
	t_map := j_map(at(cm, 'then')) or {
		return error('case "${cid}" has no then table')
	}
	mut doc := orig_doc
	if dm_orig := j_map(doc) {
		if 'when' !in dm_orig && 'before' !in dm_orig {
			mut dm := dm_orig.clone()
			mut w_env := map[string]Any{}
			for wk, wv in map_field(cm, 'when') {
				if wm := j_map(wv) {
					if 'peer' in wm || 'eq_field' in wm {
						continue
					}
					w_env[wk] = wm['eq'] or { continue }
				} else {
					w_env[wk] = wv
				}
			}
			unsafe { dm['_when_env'] = w_env }
			doc = dm
		}
	}
	proj_then := extract_side_projections(ctx.view, 'then')
	check_ui_projection_guards(ctx.contract_id, cid, doc, proj_then, t_map)!
	mut need := map[string]bool{}
	if !ctx.in_mutation && !ctx.self_stubbed && t_map.len > 0 && !is_ui_observation(orig_doc) {
		need[''] = false
	}
	mut used_plan := false
	mrel := if ctx.mutant_case == cid { ctx.mutant_rel } else { no_obj }
	if ctx.mutant_case != cid || mrel.len > 0 || ctx.seam_mutant.len > 0 {
		ok, preds := eval_compiled_plan_case_mut(ctx.contract_id, cid, plan_case(ctx.plan, cid),
			doc, mrel, mut need)!
		used_plan = ok
		for p in preds {
			ctx.mark_read(cid, p)
		}
	}
	if !used_plan {
		for pred, raw_expected in t_map {
			ctx.mark_read(cid, pred)
			rel := if is_relational_table(raw_expected) {
				normalize_rel(raw_expected.as_map(), ctx.view, pred)!
			} else {
				{
					'eq': raw_expected
				}
			}
			ptr := pred_pointer(proj_then, pred)
			root_keys := keys_guard(rel) && pred !in proj_then
			check_rel(doc, projected_value(doc, pred, ptr, root_keys)!, rel, proj_then, pred)!
			obs_clause_paths(mut need, orig_doc, proj_then, ptr, rel, root_keys)
		}
		for pred, raw in map_field(ctx.view, 'invariants') {
			rel := desugar_03_rel(j_map(raw) or { no_obj })
			obs_clause_paths(mut need, orig_doc, proj_then, pred_pointer(proj_then, pred), rel,
				keys_guard(rel) && pred !in proj_then)
		}
	}
	if fr := j_map(at(j_map(doc) or { no_obj }, '_frame')) {
		ctx.check_frame_map(cid, fr, !fr.values().any(is_unobserved_frame_entry(it)))!
	}
	if need.len > 0 {
		ctx.record_projected_obs(cid, orig_doc, need)!
	}
}

fn check_stubbable_case(view map[string]Any, cid string) ! {
	st := j_str(at(find_case(view, cid)!, 'status')) or { return }
	if st != '' {
		return error('cannot synthesize stub for ${st} case "${cid}"')
	}
}

fn find_case(view map[string]Any, cid string) !map[string]Any {
	return j_map(at(map_field(view, 'cases'), cid)) or { error('unknown case "${cid}"') }
}

fn plan_stub(plan map[string]Any, cid string) !Any {
	return plan_case(plan, cid)['stub_output'] or {
		error('missing drift.bridge-plan/2 stub_output for "${cid}"')
	}
}

fn (mut ctx DriftContext) build_self_stub(case_id string) !string {
	check_stubbable_case(ctx.view, case_id)!
	if !ctx.in_mutation {
		ctx.self_stubbed = true
	}
	ctx.record_input('.drift/self-stub/${ctx.contract_id}', 'sha256:self-stub')
	return plan_stub(ctx.plan, case_id)!.json_str()
}

pub fn (mut ctx DriftContext) build_output(case_id string) !string {
	if case_id !in ctx.cases {
		return error('case "${case_id}" is not tagged on test "${ctx.test_id}"')
	}
	return ctx.build_self_stub(case_id)
}

pub fn (mut ctx DriftContext) build_stub(target string, case_id string, resolved_dir string) !string {
	if target == ctx.contract_id {
		return ctx.build_self_stub(case_id)
	}
	view, plan := ctx.seam_producer(target, case_id, resolved_dir)!
	return ctx.seam_payload(view, plan, case_id, plan_stub(plan, case_id)!)!.json_str()
}

fn (ctx &DriftContext) fully_read_cases() []string {
	mut out := []string{}
	for cid in ctx.cases {
		then := map_field(plan_case(ctx.view, cid), 'then')
		if then.len > 0 && cid in ctx.read_keys && then.keys().all(ctx.read_keys[cid][it])
			&& forbidden_writes_of(ctx.view, cid).all(ctx.read_keys[cid]['@frame:${it}']) {
			out << cid
		}
	}
	out.sort()
	return out
}

fn inventory_ids(arr []Any, item string) []Any {
	mut dst := []string{cap: arr.len + 1}
	if item != '' {
		dst << item
	}
	for v in arr {
		s := v.str()
		if s !in dst {
			dst << s
		}
	}
	if item != '' {
		dst.sort()
	}
	return dst.map(Any(it))
}

fn update_shard_and_meta(events_dir string, event_line string, cls string, canon_test string, inputs map[string]string, self_stubbed bool) ! {
	os.mkdir_all(events_dir)!
	base := os.join_path(events_dir, 'v-shard')
	// Keep lock inode shared by waiters.
	handle := lock_shard(base + '.lock')!
	defer {
		unlock_shard(handle)
	}
	meta := base + '.meta.json'
	raw := os.read_file(meta) or {
		if !os.is_not_exist(err) {
			return err
		}
		''
	}
	defer {
		unsafe { raw.free() }
	}

	inv := if raw == '' {
		no_obj
	} else {
		decode_object(raw) or { return error('corrupt v-shard.meta.json') }
	}
	mut all_inputs := map_field(inv, 'inputs').clone()
	if inputs.len > 0 {
		mut my_inps := map_field(all_inputs, canon_test).clone()
		for k, v in inputs {
			my_inps[k] = v
		}
		all_inputs[canon_test] = my_inps
	}
	mut meta_obj := {
		'version': Any(1)
		'classes': Any(inventory_ids(arr_field(inv, 'classes'), cls))
		'tests':   Any(inventory_ids(arr_field(inv, 'tests'), canon_test))
	}
	snap := os.getenv('DRIFT_SNAPSHOT').trim_space()
	if snap.len in [40, 64] {
		meta_obj['snapshot'] = snap
	}
	if all_inputs.len > 0 {
		meta_obj['inputs'] = all_inputs
	}
	stubs := inventory_ids(arr_field(inv, 'self_stubbed'), if self_stubbed {
		canon_test
	} else {
		''
	})
	for k, v in {
		'self_stubbed': Any(stubs)
		'env':          Any(resolve_env_map()!)
	} {
		if v.as_array().len > 0 {
			meta_obj[k] = v
		}
	}
	tmp := '${base}.meta.${os.getpid()}.tmp'
	os.rm(tmp) or {
		if !os.is_not_exist(err) {
			return err
		}
	}
	stage := os.vfopen(tmp, 'wbx')!
	defer {
		os.rm(tmp) or {}
	}
	write_and_close(stage, Any(meta_obj).json_str() + '\n')!
	write_and_close(os.vfopen(base + '.jsonl', 'ab')!, event_line + '\n')!
	// os.mv can fall back to a non-atomic copy.
	rename_shard(tmp, meta)!
}

fn write_and_close(f &C.FILE, text string) ! {
	n := uint(text.len)
	written := C.fwrite(text.str, 1, n, f)
	if C.fclose(f) != 0 || written != n {
		return error('cannot write V bridge output')
	}
}

fn run_in_process_mutants(opts RunOptions, base DriftContext, cb fn (mut DriftContext) !) ! {
	if opts.events_dir != '' && opts.mutation_events_dir == '' {
		return
	}
	mut_dir := from_env(opts.mutation_events_dir, 'DRIFT_MUTATION_EVENTS')
	mut_file := os.getenv('DRIFT_MUTANTS').trim_space()
	if mut_dir == '' || !os.is_file(mut_file) {
		return
	}
	raw := os.read_file(mut_file)!
	manifest_id := 'sha256:${sha256.hexhash(raw)}'
	doc := decode_object(raw) or { return error('invalid DRIFT_MUTANTS JSON') }
	os.mkdir_all(mut_dir)!
	out_file := os.join_path(mut_dir, 'v-${os.getpid()}-mutants.jsonl')
	mut new_lines := ''
	for c_item in arr_field(doc, 'contracts') {
		cm := j_map(c_item) or { continue }
		if str_field(cm, 'id') != opts.contract {
			continue
		}
		cdig := str_field(cm, 'digest')
		for item in arr_field(cm, 'mutants') {
			mm := j_map(item) or { continue }
			mcase, mid, mpath := str_field(mm, 'case'), str_field(mm, 'id'), str_field(mm, 'path')
			mafter := mm['after'] or { continue }
			if mcase !in opts.cases || mid == '' {
				continue
			}
			mut checked := false
			side := pointer_segments(mpath)[2] or { '' }
			mut mut_ctx := DriftContext{
				...base
				view:               if side == 'seam' {
					base.view
				} else {
					apply_mutant_to_view(base.view, mcase, mpath, mafter)
				}
				in_mutation:        true
				mutant_case:        mcase
				mutant_rel:         if side == 'when' { no_obj } else { map_field(mm, 'rel') }
				seam_mutant:        if side == 'seam' { mm } else { no_obj }
				mut_target_checked: &checked
			}
			mut outcome := 'survived'
			cb(mut mut_ctx) or { outcome = if checked { 'killed' } else { 'inconclusive' } }
			ev := {
				'manifest': manifest_id
				'contract': opts.contract
				'digest':   cdig
				'mutant':   mid
				'case':     mcase
				'outcome':  outcome
				'control':  'passed'
			}
			new_lines += json2.encode(ev) + '\n'
		}
	}
	write_and_close(os.vfopen(out_file, 'ab')!, new_lines)!
}

pub fn run_drift_case(opts RunOptions, cb fn (mut DriftContext) !) !string {
	if opts.contract.trim_space() == '' || opts.cases.len == 0 {
		return error('contract and cases are required')
	}
	cls, _, canon_test := canonical_test_id(opts.test)!
	view := load_contract_view(opts.contract, opts.resolved_dir)!
	plan := load_contract_plan(opts.contract, opts.resolved_dir, view)
	digest := (view['ref'] or { Any(str_field(view, 'digest')) }).str()
	ev_raw := from_env(opts.events_dir, 'DRIFT_EVENTS')
	sd := resolve_state_dir(os.getwd())!
	ev_dir := if ev_raw == '' { default_state_events_dir(sd) } else { ev_raw }
	base := DriftContext{
		contract_id:    opts.contract
		test_id:        opts.test
		canonical_test: canon_test
		cases:          opts.cases
		level:          if opts.level != '' { opts.level } else { 'unit' }
		view:           view
		plan:           plan
	}
	mut ctx := base
	mut outcome := 'passed'
	mut run_err := ''
	cb(mut ctx) or {
		outcome = 'failed'
		run_err = err.msg()
	}
	if ev_dir != '' {
		mut ev := {
			'cases':    Any(opts.cases.map(Any(it)))
			'contract': opts.contract
			'level':    ctx.level
			'outcome':  outcome
			'test':     opts.test
		}

		if digest != '' {
			ev['digest'] = digest
		}
		read_list := if outcome == 'passed' { ctx.fully_read_cases() } else { []string{} }
		if read_list.len > 0 {
			ev['read'] = read_list.map(Any(it))
		}
		if str_field(view, 'drift') == '0.3' {
			supported_03 := ['rel-keys-guard/1', 'rel-linear-balance/1', 'rel-peer-sum/1',
				'rel-series/1', 'rel-tol/1', 'unit-conversion/1']
			for item in arr_field(view, 'required_capabilities') {
				if item.str() !in supported_03 {
					return error('bridge.capability_unsupported:${item.str()}')
				}
			}
			ev['schema'] = '0.3'
			ev['capabilities'] = supported_03.map(Any(it))
			if outcome == 'passed' && !ctx.self_stubbed && ctx.observations.len > 0 {
				syms := ctx.touched_symbols.sorted().map(Any(it))
				mut obs_out := map[string]Any{}
				for ck in read_list {
					payload := ctx.observations[ck] or { continue }
					has_fr := ck in ctx.obs_frames
					if !observation_fits(payload) || (!has_fr && forbidden_writes_of(view, ck).len > 0) {
						continue
					}
					mut env_m := {
						'outcome': Any('returned')
						'payload': payload
						'schema':  Any('drift.observation/1')
					}
					if syms.len > 0 {
						env_m['touched_symbols'] = syms
					}
					if has_fr {
						env_m['frame'] = {
							'writes': Any(ctx.obs_frames[ck].map(Any(it)))
						}
					}
					obs_out[ck] = env_m
				}
				if obs_out.len > 0 {
					ev['observations'] = obs_out
				}
			}
		}
		update_shard_and_meta(ev_dir, Any(ev).json_str(), cls, canon_test, ctx.inputs,
			ctx.self_stubbed)!
	}
	if outcome != 'passed' {
		return error(run_err)
	}
	run_in_process_mutants(opts, base, cb)!
	return outcome
}

pub fn (mut ctx DriftContext) record_touched_symbol(sym string) {
	s := sym.trim_space()
	if s != '' && s !in ctx.touched_symbols {
		ctx.touched_symbols << s
	}
}

fn observation_fits(payload Any) bool {
	encoded := payload.json_str()
	fits := encoded.len <= 4096
	unsafe { encoded.free() }
	return fits
}

pub fn (mut ctx DriftContext) record_observation(case_id string, payload Any) {
	if case_id == '' {
		return
	}
	if observation_fits(payload) {
		ctx.observations[case_id] = payload
	} else {
		ctx.observations.delete(case_id)
	}
}

pub fn require_capabilities(required []string) ! {
	for cap in required {
		k := cap.trim_space()
		if k !in bridge_capabilities_list {
			return error('bridge.capability_unsupported:${k}')
		}
	}
}
