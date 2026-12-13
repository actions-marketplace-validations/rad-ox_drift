module drift_v

import os

fn test_seam_extrema_report_failure_and_incoming_mutants_require_delivery() ! {
	dir := os.join_path(os.temp_dir(), 'drift-v-seam-${os.getpid()}')
	os.mkdir_all(os.join_path(dir, '.plans'))!
	defer {
		os.rmdir_all(dir) or {}
	}
	os.write_file(os.join_path(dir, 'producer.json'),
		'{"id":"producer","ref":"dr2b:producer","cases":{"send":{"then":{"n":{"min":10,"max":50}}}}}')!
	os.write_file(os.join_path(dir, '.plans', 'producer.plan.json'),
		'{"schema":"drift.bridge-plan/2","digest":"dr2b:producer","cases":{"send":{"then_pointers":{"n":"/data/n"},"stub_output":{"data":{"n":10}},"stub_variants":[{"data":{"n":10}},{"data":{"n":50}}]}}}')!
	mut delivered := false
	mut ctx := DriftContext{
		contract_id:        'consumer'
		cases:              ['take']
		view:               decode_observation('{"cases":{"take":{"then":{"status":{"eq":200}}}}}')!.as_map()
		mut_target_checked: &delivered
	}
	ctx.check_seam_bounds('take', 'producer', 'send', fn (stub string) !string {
		n := resolve_pointer(decode_observation(stub)!, '/data/n') or { return error('no n') }
		return if n.int() in [10, 50] { '{"status":200}' } else { '{"status":500}' }
	}, dir)!
	assert ctx.inputs['.drift/seam-stub/producer#send']! == 'dr2b:producer'
	mut caught := false
	ctx.check_seam_bounds('take', 'producer', 'send', fn (stub string) !string {
		return if stub.contains('50') { '{"status":500}' } else { '{"status":200}' }
	}, dir) or {
		assert err.msg().contains('[seam counterexample: {"data":{"n":50}}]')
		caught = true
	}
	assert caught
	ctx.in_mutation = true
	ctx.mutant_case = 'take'
	ctx.seam_mutant = decode_observation('{"path":"/cases/take/seam/producer#send/n/min","operator":"seam-out-of-bounds-min","after":9}')!.as_map()
	ctx.check_projection('take', '{"status":200}')!
	assert !delivered
	stub := ctx.build_stub('producer', 'send', dir)!
	assert delivered && stub == '{"data":{"n":9}}'
	caught = false
	ctx.check_seam_bounds('take', 'producer', 'send', fn (stub string) !string {
		return if stub.contains(':9') { '{"status":500}' } else { '{"status":200}' }
	}, dir) or {
		assert err.msg().contains('[seam counterexample: {"data":{"n":9}}]')
		caught = true
	}
	assert caught
	ctx.check_seam_bounds('take', 'producer', 'send', fn (_ string) !string {
		return '{"status":200}'
	}, dir)!
	check_seam_mutant_events(dir)!
}

fn check_seam_mutant_events(dir string) ! {
	os.write_file(os.join_path(dir, 'consumer.json'),
		'{"cases":{"take":{"then":{"status":{"eq":200}}}}}')!
	manifest := os.join_path(dir, 'seam-manifest.json')
	os.write_file(manifest, '{"contracts":[{"id":"consumer","digest":"sha256:example","mutants":[
		{"id":"reject","case":"take","path":"/cases/take/seam/producer#send/n/min","operator":"seam-out-of-bounds-min","after":9},
		{"id":"ignore","case":"take","path":"/cases/take/seam/producer#send/n/max","operator":"seam-out-of-bounds-max","after":51},
		{"id":"unread","case":"take","path":"/cases/take/seam/other#send/n/min","operator":"seam-out-of-bounds-min","after":9}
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
	run_drift_case(RunOptions{
		contract:            'consumer'
		test:                'Seam#test'
		cases:               ['take']
		resolved_dir:        dir
		events_dir:          dir
		mutation_events_dir: dir
	}, fn [dir] (mut ctx DriftContext) ! {
		if str_field(ctx.seam_mutant, 'id') == 'unread' {
			ctx.check_projection('take', '{"status":500}')!
			return
		}
		ctx.check_seam_bounds('take', 'producer', 'send', fn (stub string) !string {
			return if stub.contains(':9') { '{"status":500}' } else { '{"status":200}' }
		}, dir)!
	})!
	lines := os.read_lines(os.join_path(dir, 'v-${os.getpid()}-mutants.jsonl'))!
	assert lines.map(str_field(decode_observation(it) or { panic(err) }.as_map(), 'outcome')) == [
		'killed',
		'survived',
		'inconclusive',
	]
}
