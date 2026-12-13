module drift_v

import x.json2

fn required_ui_capability_for(pred string, ptr string) string {
	for k in [pred, ptr.all_after_last('/')] {
		match k {
			'min_contrast_ratio', 'min_contrast_wcag22', 'min_contrast_text_normal',
			'min_contrast_text_large', 'min_contrast_ui_component', 'contrast_violations_count' {
				return 'wcag22_contrast'
			}
			'assistive_announcement', 'active_assistive_focus' {
				return 'assistive_focus'
			}
			'observed_transition_ms', 'max_transition_ms', 'observed_duration_ms' {
				return 'observed_transition'
			}
			'scroll_context_preserved' {
				return 'scroll_state'
			}
			'horizontal_overflow_px', 'min_target_px', 'clipped_elements',
			'unintentional_clipped_count', 'obscured_focus_elements', 'fully_obscured_focus_count',
			'partially_obscured_focus_count', 'notice_precedes_detail' {
				return 'geometry'
			}
			'after_focus_role', 'active_focus', 'trigger_restored', 'unexpected_focus_steals',
			'input_focus_role' {
				return 'input_focus'
			}
			else {}
		}
	}
	return ''
}

fn check_ui_projection_guards(contract string, case_id string, doc json2.Any, proj_then map[string]string, then_map map[string]json2.Any) ! {
	dm := j_map(doc) or { return }
	is_ui_obs := str_field(dm, 'schema') == 'drift.ui-observation/1'
	surface := ['surface_found', 'surfaceFound'].map(j_bool(at(dm, it)))
	if surface.any(it == ?bool(false)) || (is_ui_obs && surface.all(it == none)) {
		return error('${contract}.${case_id}: surface.missing')
	}
	if bool_field(map_field(dm, 'collector'), 'settle_timed_out', false)
		|| json2.Any('ui.settle_timeout') in arr_field(map_field(dm, 'evidence'), 'unverifiable_reasons') {
		return error('${contract}.${case_id}: ui.settle_timeout')
	}
	caps := j_arr(at(map_field(dm, 'adapter'), 'capabilities'))
	for pred, exp in then_map {
		ptr := pred_pointer(proj_then, pred)
		if ca := caps {
			req_cap := required_ui_capability_for(pred, ptr)
			if req_cap != '' && json2.Any(req_cap) !in ca {
				return error('${contract}.${case_id}: ui.capability_unverifiable:${req_cap} for then.${pred}')
			}
		}
		if is_ui_obs && exp !is json2.Null
			&& (resolve_pointer(doc, ptr) or { json2.Any(0) }) is json2.Null {
			return error('${contract}.${case_id}: unverifiable then.${pred}: unmeasured value at "${ptr}"')
		}
	}
}
