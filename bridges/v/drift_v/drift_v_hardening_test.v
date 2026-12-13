module drift_v

import os
import time
import x.json2 { Any }

const shard_child = 'DRIFT_V_TEST_SHARD_DIR'

fn testsuite_begin() {
	if dir := os.environ()[shard_child] {
		index := os.getenv('DRIFT_V_TEST_SHARD_INDEX')
		os.write_file(os.join_path(dir, 'ready-${index}'), '') or { panic(err) }
		for _ in 0 .. 1000 {
			if os.exists(os.join_path(dir, 'start')) {
				update_shard_and_meta(dir, '{"i":${index}}', 'C${index}', 'C${index}#t', {
					'f': 'sha256:${index}'
				}, index == '0') or { panic(err) }
				exit(0)
			}
			time.sleep(10 * time.millisecond)
		}
		panic('shard worker did not get start signal')
	}
}

fn test_parallel_shard_inventory_and_corrupt_meta() ! {
	dir := os.join_path(os.temp_dir(), 'drift-v-shard-test-${os.getpid()}')
	os.mkdir(dir)!
	defer {
		os.rmdir_all(dir) or {}
	}
	meta := os.join_path(dir, 'v-shard.meta.json')
	shard := os.join_path(dir, 'v-shard.jsonl')
	mut children := []&os.Process{cap: 8}
	for i in 0 .. 8 {
		mut p := os.new_process(os.executable())
		mut env := os.environ()
		env[shard_child] = dir
		env['DRIFT_V_TEST_SHARD_INDEX'] = i.str()
		p.set_environment(env)
		p.run()
		children << p
	}
	for i in 0 .. 8 {
		ready := os.join_path(dir, 'ready-${i}')
		for _ in 0 .. 500 {
			if os.exists(ready) {
				break
			}
			time.sleep(10 * time.millisecond)
		}
		assert os.exists(ready)
	}
	os.write_file(os.join_path(dir, 'start'), '')!
	for mut p in children {
		p.wait()
		p.close()
		assert p.code == 0
	}
	inv := json2.decode[Any](os.read_file(meta)!)!.as_map()
	lines := os.read_lines(shard)!
	assert lines.len == 8
	assert arr_field(inv, 'classes').len == 8
	assert arr_field(inv, 'tests').len == 8
	assert arr_field(inv, 'self_stubbed') == [Any('C0#t')]
	mut seen := map[int]bool{}
	for line in lines {
		ev := json2.decode[Any](line)!.as_map()
		index := ev['i']!
		seen[index.int()] = true
	}
	for i in 0 .. 8 {
		test := 'C${i}#t'
		assert i in seen
		assert Any('C${i}') in arr_field(inv, 'classes')
		assert Any(test) in arr_field(inv, 'tests')
		assert str_field(map_field(map_field(inv, 'inputs'), test), 'f') == 'sha256:${i}'
	}
	for bad in ['{', '[]', 'null', ' ', '{} trailing'] {
		os.write_file(meta, bad)!
		mut rejected := false
		update_shard_and_meta(dir, '{}', 'C', 'C#never', {}, false) or {
			assert err.msg() == 'corrupt v-shard.meta.json'
			rejected = true
		}
		assert rejected
		assert os.read_file(meta)! == bad
		assert os.read_lines(shard)! == lines
	}
	// Legacy empty sidecars remain recoverable, and error paths release the lock.
	os.write_file(meta, '')!
	update_shard_and_meta(dir, '{}', 'C', 'C#after', {}, false)!
	assert os.read_lines(shard)!.len == 9
	assert os.ls(dir)!.all(!it.ends_with('.tmp'))
}

fn test_projected_need_set_preserves_peer_invariant_and_frame() ! {
	mut ctx := DriftContext{
		contract_id: 'proj'
		cases:       ['small']
		view:        json2.decode[Any]('{
			"drift":"0.3","cases":{"small":{"writes":[],"then":{"name":{"len":{"max":5}},"count":{"peer":{"eq":"limit"}},"nil":{"eq":null}}}},
			"scope":{"writes":["DB"]},
			"invariants":{"guard":{"keys":{"forbid":["secret"]}},"missing":{"eq":null}},
			"projections":{"then":{"name":"/data/1/name","count":"/data/1/$count","limit":"/~0~1","guard":"/data/1/map"}}
		}')!.as_map()
	}
	pad := 'x'.repeat(6000)
	ctx.check_projection('small', '{"data":["${pad}",{"name":"😀😀😀😀😀","$count":9007199254740991,"map":{"a":1,"b":2}}],
		"~/":9007199254740991,"nil":null,"unused":"${pad}","_frame":{"DB":{"writes":0}}}')!
	obs := ctx.observations['small'] or { panic('small projection was omitted') }
	assert observation_fits(obs)
	assert resolve_pointer(obs, '/data/1/name')? == Any('😀😀😀😀😀')
	assert resolve_pointer(obs, '/data/1/$$count')?.json_str() == '9007199254740991'
	assert resolve_pointer(obs, '/~0~1')?.json_str() == '9007199254740991'
	assert resolve_pointer(obs, '/data/1/map/b')?.int() == 2
	assert resolve_pointer(obs, '/nil')? is json2.Null
	for absent in ['/missing', '/unused', '/_frame'] {
		assert resolve_pointer(obs, absent) == none
	}
	assert 'small' in ctx.obs_frames
	assert ctx.obs_frames['small'].len == 0
}

fn test_projection_keeps_full_keys_and_object_equality_targets() ! {
	mut ctx := DriftContext{
		contract_id: 'proj'
		cases:       ['keys']
		view:        json2.decode[Any]('{
			"cases":{"keys":{"then":{"guard":{"keys":{"forbid":["secret"]}},
				"eq_map":{"eq":{"a":1,"b":2}},"allow":{"keys":{"allow":["a","b"]}}}}},
			"projections":{"then":{"guard":"/outer/guard","eq_map":"/outer/eq","allow":"/outer/allow"}}
		}')!.as_map()
	}
	ok := '{"outer":{"guard":{"keep":{"a":1}},"eq":{"a":1,"b":2},"allow":{"a":1,"b":2}}}'
	ctx.check_projection('keys', ok)!
	obs := ctx.observations['keys']!
	assert resolve_pointer(obs, '/outer/guard/keep/a')?.int() == 1
	assert resolve_pointer(obs, '/outer/eq/b')?.int() == 2
	assert resolve_pointer(obs, '/outer/allow/b')?.int() == 2
	for bad in [
		ok.replace('"keep":', '"secret":'),
		ok.replace('"eq":{"a":1', '"eq":{"extra":0,"a":1'),
		ok.replace('"allow":{"a":1', '"allow":{"extra":0,"a":1'),
	] {
		mut rejected := false
		ctx.check_projection('keys', bad) or {
			assert err.msg().contains('forbidden key') || err.msg().contains('outside allowed_keys')
				|| err.msg().contains('mismatch on eq')
			rejected = true
		}
		assert rejected
		assert 'keys' !in ctx.observations
	}
}

fn test_projected_plan_uses_clause_and_peer_pointers() ! {
	mut ctx := DriftContext{
		contract_id: 'proj'
		cases:       ['plan']
		view:        json2.decode[Any]('{"drift":"0.3","cases":{"plan":{"then":{"n":3}}}}')!.as_map()
		plan:        json2.decode[Any]('{"cases":{"plan":{"then_pointers":{"n":"/out/n","guard":"/guard"},
			"clauses":[{"pred":"guard","clause":"invariants.guard","pointer":"/guard","rel":{"forbid_keys":["secret"]}},
			{"pred":"n","clause":"then.n","pointer":"/out/n","peer_pointers":{"then.base":"/source/base"},
			"rel":{"eq_field":"then.base"}}]}}}')!.as_map()
	}
	pad := 'x'.repeat(6000)
	ctx.check_projection('plan', '{"out":{"n":3,"unused":"${pad}"},"source":{"base":3,"other":0},"guard":{"a":1,"b":2}}')!
	obs := ctx.observations['plan']!
	assert resolve_pointer(obs, '/out/n')?.int() == 3
	assert resolve_pointer(obs, '/source/base')?.int() == 3
	assert resolve_pointer(obs, '/guard/b')?.int() == 2
	assert resolve_pointer(obs, '/out/unused') == none
	assert resolve_pointer(obs, '/source/other') == none
}

fn test_projection_limits_warn_or_fail_without_recording() ! {
	old := os.getenv_opt('DRIFT_STRICT_OBS')
	defer {
		if prior := old {
			os.setenv('DRIFT_STRICT_OBS', prior, true)
		} else {
			os.unsetenv('DRIFT_STRICT_OBS')
		}
	}
	mut ctx := DriftContext{
		contract_id: 'proj'
		cases:       ['cap']
		view:        json2.decode[Any]('{"cases":{"cap":{"then":{"label":{"len":{"min":1}}}}}}')!.as_map()
	}
	chunk := 'x'.repeat(1024)
	for payload in [
		'{"label":"${'x'.repeat(4200)}"}',
		'{"label":["${chunk}","${chunk}","${chunk}","${chunk}"]}',
	] {
		os.unsetenv('DRIFT_STRICT_OBS')
		ctx.check_projection('cap', '{"label":"ok"}')!
		assert 'cap' in ctx.observations
		ctx.check_projection('cap', payload)!
		assert 'cap' !in ctx.observations
		for strict in ['1', ' true '] {
			os.setenv('DRIFT_STRICT_OBS', strict, true)
			mut rejected := false
			ctx.check_projection('cap', payload) or {
				assert err.msg() == 'bridge.observation_too_large:proj.cap'
				rejected = true
			}
			assert rejected
			assert 'cap' !in ctx.observations
		}
		ctx.self_stubbed = true
		ctx.check_projection('cap', payload)!
		assert 'cap' !in ctx.observations
		ctx.self_stubbed = false
		ctx.in_mutation = true
		ctx.check_projection('cap', payload)!
		assert 'cap' !in ctx.observations
		ctx.in_mutation = false
	}
}

fn test_projected_payload_utf8_boundaries_on_wire() ! {
	dir := os.join_path(os.temp_dir(), 'drift-v-payload-test-${os.getpid()}')
	os.mkdir(dir)!
	defer {
		os.rmdir_all(dir) or {}
	}
	old := os.getenv_opt('DRIFT_STRICT_OBS')
	defer {
		if prior := old {
			os.setenv('DRIFT_STRICT_OBS', prior, true)
		} else {
			os.unsetenv('DRIFT_STRICT_OBS')
		}
	}
	os.unsetenv('DRIFT_STRICT_OBS')
	os.write_file(os.join_path(dir, 'proj.json'), '{
		"drift":"0.3","scope":{"writes":["DB"]},
		"cases":{"cap":{"writes":[],"then":{"label":{"len":{"min":1}},"note":{"len":{"min":1}}}}}
	}')!
	base := 'é'.repeat(1018)
	for i, size in [4095, 4096, 4097, 2071, 2073, 4097] {
		label := if i in [3, 4] { 'é'.repeat(1021 + i) } else { base }
		note := if i in [3, 4] { 'a' } else { base + 'a'.repeat(size - 4094) }
		payload := '{"label":"${label}","note":"${note}"}'
		assert payload.len == size
		strict := i == 5
		if strict {
			os.setenv('DRIFT_STRICT_OBS', '1', true)
		}
		shard := os.join_path(dir, 'v-shard.jsonl')
		outcome := run_drift_case(RunOptions{
			contract:     'proj'
			test:         'Suite#test'
			cases:        ['cap']
			resolved_dir: dir
			events_dir:   dir
		}, fn [label, note] (mut ctx DriftContext) ! {
			ctx.check_projection('cap', '{"label":"${label}","note":"${note}","_frame":{"DB":{"writes":0}}}')!
		}) or { err.msg() }
		assert outcome == if strict { 'bridge.observation_too_large:proj.cap' } else { 'passed' }
		ev := json2.decode[Any](os.read_lines(shard)!.last())!
		assert str_field(ev.as_map(), 'outcome') == if strict { 'failed' } else { 'passed' }
		if i in [0, 1, 3] {
			obs := resolve_pointer(ev, '/observations/cap') or { panic('missing ${size} B observation') }
			assert obs == json2.decode[Any]('{"schema":"drift.observation/1","outcome":"returned","payload":${payload},"frame":{"writes":[]}}')!
		} else {
			assert resolve_pointer(ev, '/observations') == none
		}
	}
}

fn test_each_case_and_mutant_kill_attribution() ! {
	dir := os.join_path(os.temp_dir(), 'drift-v-mutant-test-${os.getpid()}')
	os.mkdir(dir)!
	defer {
		os.rmdir_all(dir) or {}
	}
	os.write_file(os.join_path(dir, 'demo.json'), '{
		"drift":"0.3","cases":{
			"a":{"when":{"op":{"eq":"get"}},"then":{"n":{"eq":1}}},
			"b":{"then":{"n":{"eq":1}}},"c":{"then":{"n":{"eq":1}}}
		}
	}')!
	manifest := os.join_path(dir, 'mutants.json')
	os.write_file(manifest, '{"contracts":[{"id":"demo","digest":"sha256:example","mutants":[
		{"id":"survivor","case":"a","path":"/cases/a/then/n/eq","after":1},
		{"id":"when","case":"a","path":"/cases/a/when/op/eq","after":"bad"},
		{"id":"setup","case":"b","path":"/cases/b/then/n/eq","after":2},
		{"id":"mismatch","case":"c","path":"/cases/c/then/n/eq","after":2}
	]}]}')!
	old := os.getenv_opt('DRIFT_MUTANTS')
	os.setenv('DRIFT_MUTANTS', manifest, true)
	defer {
		if prior := old {
			os.setenv('DRIFT_MUTANTS', prior, true)
		} else {
			os.unsetenv('DRIFT_MUTANTS')
		}
	}
	visits := os.join_path(dir, 'visits')
	out := run_drift_case(RunOptions{
		contract:            'demo'
		test:                'Suite#test'
		cases:               ['a', 'b', 'c']
		resolved_dir:        dir
		events_dir:          dir
		mutation_events_dir: dir
	}, fn [visits] (mut ctx DriftContext) ! {
		ctx.each_case(fn [visits] (mut dc DriftContext, cid string) ! {
			// A file makes the visit sequence observable across callback invocations.
			mut log := os.open_append(visits)!
			defer { log.close() }
			log.writeln(cid)!
			if dc.in_mutation && cid == 'b' {
				_ = dc.then_any('a', 'n')!
				return error('unrelated setup failure before reading b')
			}
			if cid == 'a' && dc.when_str(cid, 'op')! != 'get' {
				return error('when assertion mismatch')
			}
			dc.check_projection(cid, '{"n":1}')!
		})!
	})!
	assert out == 'passed'
	assert os.read_lines(visits)! == ['a', 'b', 'c', 'a', 'a', 'b', 'c']
	lines := os.read_lines(os.join_path(dir, 'v-${os.getpid()}-mutants.jsonl'))!
	assert lines.len == 4
	want := {
		'survivor': 'survived'
		'when':     'killed'
		'setup':    'inconclusive'
		'mismatch': 'killed'
	}
	for line in lines {
		ev := json2.decode[Any](line)!.as_map()
		assert str_field(ev, 'outcome') == want[str_field(ev, 'mutant')]!
	}
}
