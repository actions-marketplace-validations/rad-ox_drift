module drift_v

import x.json2 { Any }

struct TypedObservation {
	values map[string]u64
}

fn test_typed_projection_keeps_exact_integers_and_wire_keys() ! {
	mut ctx := DriftContext{
		cases: ['sample']
		view:  decode_observation(r'{"cases":{"sample":{"then":{"number":{"eq":9007199254740993},"ceiling":{"min":18446744073709551615}}}},"projections":{"then":{"number":"/values/$t","ceiling":"/values/$$"}}}')!.as_map()
	}
	obs := TypedObservation{
		values: {
			r'$t': u64(9007199254740993)
			r'$$': max_u64
		}
	}
	ctx.check_struct('sample', obs)!
	payload := ctx.observations['sample']!
	assert resolve_pointer(payload, r'/values/$$t/$t')? == Any('i64')
	assert resolve_pointer(payload, r'/values/$$t/v')? == Any('9007199254740993')
	assert resolve_pointer(payload, r'/values/$$$/$t')? == Any('u64')
	assert resolve_pointer(payload, r'/values/$$$/v')? == Any('18446744073709551615')
	mut rejected := false
	ctx.check_struct('sample', TypedObservation{
		values: {
			r'$t': u64(9007199254740992)
			r'$$': max_u64
		}
	}) or {
		assert err.msg().contains('mismatch on eq')
		rejected = true
	}
	assert rejected && 'sample' !in ctx.observations
}

struct TypedLimitObservation {
	chunks []string
}

fn test_typed_projection_emits_at_4096_bytes_but_not_above() ! {
	mut ctx := DriftContext{
		cases: ['sample']
		view:  decode_observation('{"cases":{"sample":{"then":{"chunks":{"len":{"min":1}}}}}}')!.as_map()
	}
	chunk := 'x'.repeat(1024)
	for size in [4096, 4097] {
		ctx.check_struct('sample', TypedLimitObservation{
			chunks: [chunk, chunk, chunk, 'x'.repeat(size - 3096)]
		})!
		if size == 4096 {
			assert ctx.observations['sample']!.json_str().len == 4096
		} else {
			assert 'sample' !in ctx.observations
		}
	}
}
