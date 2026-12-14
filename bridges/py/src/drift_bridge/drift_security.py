"""Security probing and pre-projection payload checks for the DRIFT Python bridge."""
from __future__ import annotations

from collections.abc import Callable, Mapping
import json
from pathlib import Path
import re
from typing import Any
try:
  from . import drift_probes as _pm
except ImportError:
  import drift_probes as _pm  # type: ignore[no-redef]
ThenView, check_bola_variant_pair, has_key_recursive, is_frame_metadata_envelope, merge_prior_inventory, required_probes_of, run_idempotency_probe, run_log_sink_probe, run_rollback_probe, run_seam_probe, sidecar_head = _pm.ThenView, _pm.check_bola_variant_pair, _pm.has_key_recursive, _pm.is_frame_metadata_envelope, _pm.merge_prior_inventory, _pm.required_probes_of, _pm.run_idempotency_probe, _pm.run_log_sink_probe, _pm.run_rollback_probe, _pm.run_seam_probe, _pm.sidecar_head
def _case_write_lists(view: Mapping[str, Any], case_id: str) -> tuple[list[str], Any]:
  scope = view.get('scope') if isinstance(view, Mapping) else None
  cases = view.get('cases') if isinstance(view, Mapping) else None
  cm = cases.get(case_id) if isinstance(cases, Mapping) else None
  return ([str(x) for x in (scope.get('writes') or ())] if isinstance(scope, Mapping) else []), (cm.get('writes') if isinstance(cm, Mapping) else None)
def _allowed_write_sets_of(view: Mapping[str, Any], case_id: str) -> tuple[set[str], set[str]]:
  sw, cw = _case_write_lists(view, case_id)
  raw = [str(x) for x in cw] if isinstance(cw, (list, tuple)) else sw
  return set(raw), {w.partition('#')[0] for w in raw}
def _is_write_resource_allowed(res: str, allowed: set[str], allowed_bases: set[str]) -> bool:
  base = res.partition('#')[0]
  return res in allowed or base in allowed or ('#' not in res and res in allowed_bases)
def forbidden_writes_of(view: Mapping[str, Any], case_id: str) -> list[str]:
  sw, cw = _case_write_lists(view, case_id)
  if not isinstance(cw, (list, tuple)):
    return []
  allowed = {str(x) for x in cw}
  allowed_bases = {w.partition('#')[0] for w in allowed}
  return [r for r in sw if not _is_write_resource_allowed(r, allowed, allowed_bases)]
def _verify_single_frame_obs(pfx: str, res: str, obs: Any, values_mismatch: Callable[[Any, Any], bool], is_ambient: bool) -> None:
  checked_any = False
  write_label = f'undeclared write on perimeter resource "{res}"' if is_ambient else f'frame violation on resource "{res}"'
  snap_label = f'undeclared state mutation on perimeter resource "{res}"' if is_ambient else f'frame state mutation on resource "{res}"'
  if isinstance(obs, int) and not isinstance(obs, bool) and obs >= 0:
    checked_any = True
    if obs > 0:
      raise AssertionError(f'{pfx}: {write_label}: expected 0 writes, observed {obs}')
  elif isinstance(obs, Mapping):
    w_count: int | None = None
    for w_key in ('writes', 'operations', 'events'):
      if w_key in obs:
        wv = obs[w_key]
        if isinstance(wv, int) and not isinstance(wv, bool) and wv >= 0:
          w_count = wv
          break
        if isinstance(wv, (list, tuple)):
          w_count = len(wv)
          break
        raise AssertionError(f'{pfx}: invalid frame {w_key} for "{res}": expected non-negative integer, got {wv!r}')
    if w_count is not None:
      checked_any = True
      if w_count > 0:
        raise AssertionError(f'{pfx}: {write_label}: expected 0 writes, observed {w_count}')
    if 'before' in obs and 'after' in obs:
      checked_any = True
      if values_mismatch(obs['before'], obs['after']):
        raise AssertionError(f'{pfx}: {snap_label}: before and after snapshots differ')
  if not checked_any:
    raise AssertionError(f'{pfx}: frame observation for "{res}" must supply writes/operations/events or before/after snapshots')
def _frame_entry_wrote(obs: Any, values_mismatch: Callable[[Any, Any], bool]) -> bool:
  if isinstance(obs, int) and not isinstance(obs, bool) and obs > 0: return True
  if not isinstance(obs, Mapping): return False
  for wk in ('writes', 'operations', 'events'):
    if wk in obs:
      wv = obs[wk]
      if (isinstance(wv, int) and not isinstance(wv, bool) and wv > 0) or (isinstance(wv, (list, tuple)) and len(wv) > 0): return True
  return 'before' in obs and 'after' in obs and values_mismatch(obs['before'], obs['after'])
def verify_case_frame(ctx: Any, case_id: str, frame_obs: Any, values_mismatch: Callable[[Any, Any], bool], strict: bool = True) -> None:
  ctx._require_tagged(case_id)
  forbidden = forbidden_writes_of(ctx.view, case_id)
  pfx = f'{ctx.contract_id}.{case_id}'
  seen = ctx.reads[case_id]
  checked_keys: set[str] = set()
  all_obs = True
  obs_writes: list[str] = []
  for res in forbidden:
    base_res = res.partition('#')[0]
    checked_keys.add(res)
    checked_keys.add(base_res)
    obs = (frame_obs.get(res) if res in frame_obs else frame_obs.get(base_res)) if isinstance(frame_obs, Mapping) else None
    has_metrics = isinstance(obs, Mapping) and (any(k in obs for k in ('writes', 'operations', 'events')) or ('before' in obs and 'after' in obs))
    if has_metrics:
      _verify_single_frame_obs(pfx, res, obs, values_mismatch, False)
    if obs is None or (isinstance(obs, Mapping) and obs.get('observed') is False):
      all_obs = False
      _pm.mark_unobserved(ctx, case_id)
      if strict:
        msg = f'missing frame observation for forbidden write resource "{res}"' if obs is None else f'frame.observer_missing for forbidden write resource "{res}"'
        raise AssertionError(f'{pfx}: {msg}')
      continue
    if not has_metrics:
      _verify_single_frame_obs(pfx, res, obs, values_mismatch, False)
    seen.add(f'@frame:{res}')
  if isinstance(frame_obs, Mapping):
    allowed, allowed_bases = _allowed_write_sets_of(ctx.view, case_id)
    for k in sorted(str(x) for x in frame_obs.keys()):
      obs_k = frame_obs.get(k)
      if isinstance(obs_k, Mapping) and obs_k.get('observed') is False: all_obs = False
      if _frame_entry_wrote(obs_k, values_mismatch): obs_writes.append(k)
      if k in checked_keys or _is_write_resource_allowed(k, allowed, allowed_bases):
        continue
      has_k_metrics = isinstance(obs_k, Mapping) and (any(x in obs_k for x in ('writes', 'operations', 'events')) or ('before' in obs_k and 'after' in obs_k))
      if has_k_metrics:
        _verify_single_frame_obs(pfx, k, obs_k, values_mismatch, True)
      if isinstance(obs_k, Mapping) and obs_k.get('observed') is False:
        if strict:
          raise AssertionError(f'{pfx}: frame.observer_missing for perimeter resource "{k}"')
        continue
      if not has_k_metrics:
        _verify_single_frame_obs(pfx, k, obs_k, values_mismatch, True)
  if hasattr(ctx, '__dict__'):
    fr = getattr(ctx, '_obs_frames', None)
    if not isinstance(fr, dict):
      fr = {}
      ctx._obs_frames = fr
    if all_obs and (forbidden or obs_writes): fr[case_id] = obs_writes
    else: fr.pop(case_id, None)
def run_projection_checks(
  ctx: Any,
  case_id: str,
  payload: Any,
  checks: Mapping[str, Callable[[Any], Any]] | None,
  invoke_verified_callback: Callable[..., None],
  check_projected_leaf: Callable[..., None],
  read_pointer: Callable[[Any, str], tuple[bool, Any]] | None = None,
  when_obs: Mapping[str, Any] | None = None,
) -> None:
  ctx._require_tagged(case_id)
  seen = ctx.reads[case_id]
  proj = ctx._proj_map('then')
  when_env = ctx._when_env(case_id, payload, when_obs) if hasattr(ctx, '_when_env') else None
  for k, exp in ctx._then_table(case_id).items():
    if isinstance(checks, Mapping) and callable(checks.get(k)):
      invoke_verified_callback(checks[k], ctx.contract_id, case_id, k, exp['eq'] if isinstance(exp, Mapping) and len(exp) == 1 and 'eq' in exp else exp)
    else:
      check_projected_leaf(ctx.contract_id, case_id, k, exp, payload, proj, ctx.mutation_override, True, 'no check or projection for', when_env, ctx.view)
    seen.add(k)
  verify_projection_frame(ctx, case_id, payload, checks, lambda a, b: a != b)
def verify_projection_frame(ctx: Any, case_id: str, payload: Any, checks: Mapping[str, Any] | None, mismatch: Callable[[Any, Any], bool]) -> None:
  fo = checks.get('frame') if isinstance(checks, Mapping) and isinstance(checks.get('frame'), Mapping) else (payload.get('_frame') if isinstance(payload, Mapping) and is_frame_metadata_envelope(payload.get('_frame')) else None)
  if fo is not None:
    verify_case_frame(ctx, case_id, fo, mismatch, bool(isinstance(checks, Mapping) and checks.get('strictFrame') is True) or not any(isinstance(v, Mapping) and v.get('observed') is False for v in fo.values()))
def run_adverse_checks(
  ctx: Any,
  case_id: str,
  harness: Mapping[str, Any],
  checks: Mapping[str, Callable[[Any], Any]] | None,
  escape_pointer: Callable[[str], str],
  read_pointer: Callable[[Any, str], tuple[bool, Any]],
  values_mismatch: Callable[[Any, Any], bool],
  invoke_verified_callback: Callable[..., None],
  check_projected_leaf: Callable[..., None],
) -> None:
  ctx._require_tagged(case_id)
  variants = harness.get('variants') if isinstance(harness, Mapping) else None
  execute = harness.get('execute') if isinstance(harness, Mapping) else None
  if not isinstance(variants, (list, tuple)) or not variants or not callable(execute):
    raise ValueError(f'check_adverse for {ctx.contract_id}.{case_id} requires non-empty variants and an execute callback')
  pfx = f'{ctx.contract_id}.{case_id}'
  when_tbl = ctx._when_table(case_id)
  when_proj = ctx._proj_map('when')
  saw_cross_owner = False
  for variant in variants:
    if check_bola_variant_pair(pfx, variant):
      saw_cross_owner = True
    if isinstance(variant, Mapping):
      for wk, raw_wexp in when_tbl.items():
        wexp = raw_wexp['eq'] if isinstance(raw_wexp, Mapping) and len(raw_wexp) == 1 and 'eq' in raw_wexp else raw_wexp
        ptr = when_proj.get(wk) or f'/{escape_pointer(wk)}'
        found, val = read_pointer(variant, ptr)
        if found and not isinstance(wexp, Mapping) and values_mismatch(val, wexp):
          raise AssertionError(f'{ctx.contract_id}.{case_id}.when.{wk} fixture mismatch: expected {wexp!r}, got {val!r}')
    run_projection_checks(ctx, case_id, execute(variant), checks, invoke_verified_callback, check_projected_leaf, read_pointer, variant if isinstance(variant, Mapping) else None)
  if (harness.get('requireCrossOwner') is True or harness.get('require_cross_owner') is True or harness.get('bola') is True) and not saw_cross_owner:
    ctx.reads[case_id].clear()
    if harness.get('strict') is not False:
      raise AssertionError(f'{pfx}: bola.unobserved: no cross-owner variant with distinct actor_owner and resource_owner supplied')
BRIDGE_CAPABILITIES: tuple[str, ...] = (
  'allowed_keys',
  'case_frames',
  'counterexample_replay',
  'forbid_keys',
  'inventory_sidecar',
  'mutants',
  'not_in',
  'predicates',
  'projections',
  'relational_bounds',
  'stubs',
)
def bridge_capabilities() -> dict[str, Any]:
  return {
    'bridge': 'drift.py',
    'capabilities': list(BRIDGE_CAPABILITIES),
    'runtime_baseline': 'python-3.14',
    'schema': 'drift.bridge-capabilities/1',
    'version': '0.16.2',
  }
def require_capabilities(required: list[str] | tuple[str, ...]) -> None:
  if not isinstance(required, (list, tuple)):
    raise RuntimeError('bridge.capability_unsupported:invalid')
  for cap in required:
    k = cap.strip() if isinstance(cap, str) else ''
    if not k or k not in BRIDGE_CAPABILITIES:
      raise RuntimeError(f'bridge.capability_unsupported:{k}')
def replay_counterexamples(
  ctx: Any,
  case_id: str,
  fixtures: list[Mapping[str, Any]],
  sut: Callable[[Mapping[str, Any]], Any],
  invoke_verified_callback: Callable[..., None],
  check_projected_leaf: Callable[..., None],
  read_pointer: Callable[[Any, str], tuple[bool, Any]] | None = None,
  checks: Mapping[str, Any] | None = None,
) -> int:
  ctx._require_tagged(case_id)
  count = 0
  for fx in fixtures:
    if not isinstance(fx, Mapping) or fx.get('contract') != ctx.contract_id:
      continue
    if fx.get('case') and fx.get('case') != case_id:
      continue
    wit = fx.get('witness')
    if not isinstance(wit, Mapping) or not isinstance(wit.get('when'), Mapping):
      raise ValueError('counterexample fixture missing witness.when')
    actual = sut(wit['when'])
    run_projection_checks(ctx, case_id, actual, checks, invoke_verified_callback, check_projected_leaf, read_pointer)
    count += 1
  return count
_RES_PFX_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
def split_resource_pointer(ptr: str) -> tuple[str, str]:
  if not isinstance(ptr, str) or not ptr: return ('', ptr)
  st, col = (1 if ptr.startswith('/') else 0), ptr.find(':/', 1 if ptr.startswith('/') else 0)
  return (ptr[st:col], ptr[col + 1:]) if col > st and _RES_PFX_RE.match(ptr[st:col]) else ('', ptr)
def clone_json(val: Any) -> Any:
  return [clone_json(x) for x in val] if isinstance(val, (list, tuple)) else ({str(k): clone_json(v) for k, v in val.items()} if isinstance(val, Mapping) else val)
def _is_relational_map(val: Any, rk: frozenset[str]) -> bool:
  return isinstance(val, Mapping) and bool(val) and all(k in rk for k in val)
def capture_worktree_snapshot(area: Path) -> str:
  import os, shutil, subprocess
  try:
    st_p = subprocess.run(['git', '-C', str(area), 'status', '--porcelain', '--untracked-files=normal'], capture_output=True, text=True, check=False)
    if st_p.returncode == 0 and not st_p.stdout.strip():
      tr_p = subprocess.run(['git', '-C', str(area), 'rev-parse', '--verify', '--quiet', 'HEAD^{tree}'], capture_output=True, text=True, check=False)
      tr = tr_p.stdout.strip()
      if len(tr) in (40, 64):
        return tr
    rev_p = subprocess.run(['git', '-C', str(area), 'rev-parse', '--show-toplevel', '--git-dir'], capture_output=True, text=True, check=False)
    rev_lines = [ln.strip() for ln in rev_p.stdout.splitlines() if ln.strip()]
    if rev_p.returncode != 0 or len(rev_lines) < 2:
      return ''
    top = (area / rev_lines[0]).resolve()
    git_dir = (area / rev_lines[1]).resolve()
    real_idx = git_dir / 'index'
    tmp_idx = area / '.drift-work' / f'.git-index-{os.getpid()}'
    try:
      if real_idx.is_file():
        shutil.copy2(real_idx, tmp_idx)
      elif tmp_idx.exists():
        tmp_idx.unlink()
      env = {**os.environ, 'GIT_INDEX_FILE': str(tmp_idx)}
      ex = [f':(exclude){d}' for d in ('.drift-work', '.build', 'target') if subprocess.run(['git', '-C', str(top), 'check-ignore', '-q', '--', f'{d}/'], capture_output=True, check=False).returncode != 0]
      subprocess.run(['git', '-C', str(top), '-c', 'core.safecrlf=false', 'add', '-A', '--', '.', *ex], env=env, capture_output=True, check=False)
      tr_p = subprocess.run(['git', '-C', str(top), 'write-tree'], env=env, capture_output=True, text=True, check=False)
      tr = tr_p.stdout.strip()
      if tr_p.returncode == 0 and len(tr) in (40, 64):
        return tr
    finally:
      if tmp_idx.exists():
        tmp_idx.unlink()
  except Exception:
    pass
  return ''
