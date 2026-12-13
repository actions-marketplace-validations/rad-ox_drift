module drift_v

import strconv
import x.json2 { Any }

struct ObservationNumber {
mut:
	value Any
}

fn (mut n ObservationNumber) from_json_number(raw string) ! {
	if raw != '-0' && !raw.contains_any('.eE') {
		n.value = if raw.starts_with('-') {
			Any(strconv.atoi64(raw)!)
		} else {
			u := strconv.atou64(raw)!
			if u <= u64(max_i64) { Any(i64(u)) } else { Any(u) }
		}
	} else {
		n.value = strconv.atof64(raw)!
	}
}

type ObservationJson = []ObservationJson
	| bool
	| map[string]ObservationJson
	| string
	| json2.Null
	| ObservationNumber

fn (v ObservationJson) observation_value() Any {
	return match v {
		bool { Any(v) }
		string { Any(v) }
		json2.Null { at(no_obj, '') }
		ObservationNumber { v.value }
		[]ObservationJson { Any(v.map(it.observation_value())) }
		map[string]ObservationJson {
			mut out := map[string]Any{}
			for k, item in v {
				out[k] = item.observation_value()
			}
			Any(out)
		}
	}
}

fn decode_observation(raw string) !Any {
	return json2.decode[ObservationJson](raw)!.observation_value()
}

fn decode_object(raw string) !map[string]Any {
	return j_map(decode_observation(raw)!) or { error('expected JSON object') }
}

fn obs_tag(kind string, value string) Any {
	return Any({
		r'$t': Any(kind)
		'v':   Any(value)
	})
}

fn integer_magnitude(v Any) ?(bool, u64) {
	match v {
		u64, u32, u16, u8 { return false, v.u64() }
		int, i64, i32, i16, i8 {
			n := v.i64()
			return n < 0, if n < 0 { u64(-(n + 1)) + 1 } else { u64(n) }
		}
		else { return none }
	}
}

fn compare_integers(a Any, b Any) ?int {
	an, am := integer_magnitude(a)?
	bn, bm := integer_magnitude(b)?
	less := if an != bn { an } else { (am < bm) != an }
	return if an == bn && am == bm {
		0
	} else if less {
		-1
	} else {
		1
	}
}

fn signed_number(v Any) !i64 {
	if v is i64 {
		return v
	}
	if n := as_finite_f64(v) {
		if n >= f64(min_i64) && n < -f64(min_i64) {
			return i64(n)
		}
	}
	return error('expected a signed number')
}
