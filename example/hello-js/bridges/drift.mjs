// Zero-dependency Node.js / TypeScript / Vitest / Jest bridge for DRIFT.
import { AsyncLocalStorage } from 'node:async_hooks';
import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { desugar03Rel } from './drift_ui_recovery.mjs';
import { normalizeBytes, writeSidecar } from './drift_cli.mjs';
import process from 'node:process';
import { fileURLToPath } from 'node:url';
import { applyMutation, attachBridgePlan, bindUiEnvironment, buildWhenEnv, CAPS_03, captureSurfaceView, checkProjectedLeaf, checkRelationalLeaf, checkViewTable, cloneJson, collectPlaywrightSequence, collectUiSequence, escapePointer, evaluateScenarioMatrix, evaluateTaskRecovery, expandDomain, invokeVerifiedCallback, isAssertErr, isObj, isStr, observeUiSequence, parseMutationSegments, readPointer, resolveSelectedFiles, runDriftCli, sidecarHead, throwAssertionError as aErr, throwError as err, unwrap03Eq, writePointer } from './drift_checks.mjs';
import { buildEnvObj, discoverEventsDirFrom, loadViewFromEnv, parseMutantsManifest, parseSelectionJson, recordContextInput, recordDiscoveryInto, verifyRecordedInputs } from './drift_probes.mjs';
import { extractTestOrigin, forbiddenWritesOf, requiredProbesOf, resolveSeamMutatedThen, runAdverseChecks, runIdempotencyProbe, runLogSinkProbe, runProjectionChecks, runRollbackProbe, runSeamBoundsChecks, runSeamProbe, verifyCaseFrame } from './drift_security.mjs';
import { autoResolveView, clearUpstreamCache, extractProjectionMap, findUpstreamContract, resolveStubCaseId, runCaseMutants, synthesizeViewOutput, synthesizeViewVariants } from './drift_upstream.mjs';
export { bindUiEnvironment, captureSurfaceView, checkViewTable, collectPlaywrightSequence, collectUiSequence, evaluateScenarioMatrix, evaluateTaskRecovery, expandDomain, observeUiSequence };
const VIEWS = new Map(), METRICS = new Map(), DIGESTS = new Map(), TOML_DIRS = new Map(), WARMED = new Set(), BATCH = new Map(), INVENTORIES = new Map(), DERIVED = new Map(), DISCOVERED_CLASSES = new Set(), DISCOVERED_TESTS = new Set(), CTX_ALS = new AsyncLocalStorage(), MUT_ALS = new AsyncLocalStorage();
let envCache = null, selectionCache = null, fastContractCache = null, mutationCache = null, eventsDirCache = null, shardPath = null, mutationShardPath = null, shardSeq = 0, exitHook = false;
const ENV_KEYS = ['adapter', 'config', 'deps', 'drift', 'policy', 'runner', 'toolchain'];
const WARNED = new Set();
const stripBom = (t) => (t.charCodeAt(0) === 0xfeff ? t.slice(1) : t);
const parseJson = (s) => JSON.parse(stripBom(s));
const readJson = (p) => parseJson(fs.readFileSync(p, 'utf8'));
const hashBuf = (buf) => `sha256:${crypto.createHash('sha256').update(normalizeBytes(buf)).digest('hex')}`;
function inputDigest(abs, pre = null) {
 const st = fs.statSync(abs), sig = `${st.mtimeMs}:${st.size}`, cached = DIGESTS.get(abs);
 if (pre === null && st.size > 65536 && cached && cached.sig === sig) return cached.hex;
 const hex = hashBuf(pre ?? fs.readFileSync(abs));
 DIGESTS.set(abs, { sig, hex });
 return hex;
}
function resolveEnv() {
 const raw = (process.env.DRIFT_ENV || '').trim(), pk = (process.env.DRIFT_PROOF_KEY || '').trim();
 if (!raw && pk !== '1' && pk !== 'true') return null;
 const key = `${pk}\u0000${raw}`;
 if (envCache && envCache.key === key) return envCache.value;
 return (envCache = { key, value: buildEnvObj('drift.mjs@0.16.2', raw, process.versions.node, parseJson, ENV_KEYS, err) }).value;
}
function flushInventory(out, inv) {
 inv.scheduled = false;
 if (!inv.dirty) return;
 inv.dirty = false;
 writeSidecar(out, inv, out === shardPath, () => {
  const head = sidecarHead(process.env, inv.classes, inv.tests), inputs = {}, env = resolveEnv();
  for (const tid of [...inv.inputs.keys()].sort()) { const fm = inv.inputs.get(tid); if (fm?.size) inputs[tid] = Object.fromEntries([...fm.keys()].sort().map((fp) => [fp, fm.get(fp)])); }
  return { ...head, ...(Object.keys(inputs).length ? { inputs } : {}), ...(env ? { env } : {}) };
 }, fs, path, process.cwd(), process.env);
}
function flushAllInventories() { for (const [out, inv] of INVENTORIES.entries()) flushInventory(out, inv); }
const AUTO_STATE = { batch: BATCH, tomlDirs: TOML_DIRS, warmed: WARMED, cachedCliKey: '', cachedCliPath: '' };
function autoResolve(id, targetJson = '') { return autoResolveView(id, AUTO_STATE, fs, path, execFileSync, readJson, parseJson, targetJson); }
function resolveStubContract(idOrRes, caseId, base = {}) {
 const up = findUpstreamContract(idOrRes, process.cwd(), fs, path), curCtx = CTX_ALS.getStore();
 if (up && curCtx && up.file && idOrRes !== curCtx.contractId) curCtx.recordInput(up.file);
 const v = up ? up.view : loadView(idOrRes), resolvedId = resolveStubCaseId(v, idOrRes, caseId, base, err);
 if (curCtx) {
  if (idOrRes === curCtx.contractId || (!up && v.id === curCtx.contractId)) curCtx.recordInput(`.drift/self-stub/${curCtx.contractId}`, 'sha256:self-stub');
  else curCtx.recordInput(`.drift/seam-stub/${v.id || idOrRes}#${resolvedId}`, v.ref || v.digest || 'sha256:seam-stub');
 }
 return [v, resolvedId];
}
export function buildStub(idOrRes, caseId, base = {}) {
 const [v, resolvedId] = resolveStubContract(idOrRes, caseId, base);
 return synthesizeViewOutput(v, resolvedId, base, resolveSeamMutatedThen(CTX_ALS.getStore(), v, idOrRes, resolvedId));
}
export function buildStubVariants(idOrRes, caseId, base = {}) {
 const [v, resolvedId] = resolveStubContract(idOrRes, caseId, base);
 return synthesizeViewVariants(v, resolvedId, base);
}
export function verifyStub(idOrRes, caseId, payload) {
 const [v, resolvedId] = resolveStubContract(idOrRes, caseId), proj = extractProjectionMap(v, 'then');
 for (const [k, exp] of Object.entries(v.cases[resolvedId].then || {})) checkProjectedLeaf(v.id || idOrRes, resolvedId, k, exp, payload, proj, null, true, 'no projection for');
 return true;
}
function loadView(id) {
 return loadViewFromEnv(id, VIEWS, process.env, autoResolve, attachBridgePlan, fs, path, readJson, err);
}
function loadSelection() {
 if (selectionCache !== null) return selectionCache;
 const f = process.env.DRIFT_SELECT || '';
 if (!f || !fs.existsSync(f)) return (selectionCache = { all: true, tests: new Set(), byC: new Map(), tagged: new Set() });
 return (selectionCache = parseSelectionJson(readJson(f)));
}
export function shouldRun(contractId, testId, cases = []) {
 recordDiscovery(testId);
 const fc = (process.env.DRIFT_CONTRACTS || '').trim();
 if (fc) {
  if (!fastContractCache || fastContractCache.raw !== fc) fastContractCache = { raw: fc, set: new Set(fc.split(',').map((x) => x.trim()).filter(Boolean)) };
  if (!fastContractCache.set.has(contractId)) return false;
 }
 const s = loadSelection();
 if (s.all || s.tests.has(testId) || s.tagged.has(contractId)) return true;
 const ch = s.byC.get(contractId);
 return Boolean(ch && cases.some((c) => ch.has(c)));
}
function discoverEventsDir() {
 if (eventsDirCache !== null) return eventsDirCache;
 return (eventsDirCache = discoverEventsDirFrom(process.cwd(), process.env, fs, path));
}
function resolveEventsFile() {
 const tgt = process.env.DRIFT_EVENTS || discoverEventsDir();
 if (!tgt) return '';
 if (tgt.endsWith('.jsonl')) { fs.mkdirSync(path.dirname(tgt), { recursive: true }); return tgt; }
 if (!shardPath) { fs.mkdirSync(tgt, { recursive: true }); shardPath = path.join(tgt, `${String(Date.now()).padStart(13, '0')}-${process.pid}-${++shardSeq}.jsonl`); }
 return shardPath;
}
function ensureInventory(out) {
 let inv = INVENTORIES.get(out);
 if (!inv) INVENTORIES.set(out, (inv = { classes: new Set(DISCOVERED_CLASSES), tests: new Set(DISCOVERED_TESTS), inputs: new Map(), dirty: true, scheduled: false }));
 return inv;
}
function writeEvent(ev) {
 const out = resolveEventsFile();
 if (out) { recordDiscovery(ev.test, out); fs.appendFileSync(out, JSON.stringify(ev) + '\n', 'utf8'); }
}
function ensureExitHook() { if (!exitHook) { exitHook = true; process.once('exit', flushAllInventories); } }
function recordDiscovery(testId, activeOut = '') {
 recordDiscoveryInto(testId, activeOut, process.env, discoverEventsDir, shardPath, DISCOVERED_CLASSES, DISCOVERED_TESTS, ensureInventory, flushInventory, ensureExitHook, fs, err);
}
function loadMutants() {
 const file = (process.env.DRIFT_MUTANTS || '').trim(), outputTarget = (process.env.DRIFT_MUTATION_EVENTS || '').trim();
 if (!file && !outputTarget) return null;
 if (!file || !outputTarget) err('DRIFT_MUTANTS and DRIFT_MUTATION_EVENTS must be set together');
 if (mutationCache && mutationCache.file === file && mutationCache.outT === outputTarget) return mutationCache;
 return (mutationCache = parseMutantsManifest(file, outputTarget, fs.readFileSync(file), crypto, parseJson, escapePointer, parseMutationSegments, err));
}
function resolveMutationFile(outputTarget) {
 if (outputTarget.endsWith('.jsonl')) { fs.mkdirSync(path.dirname(outputTarget), { recursive: true }); return outputTarget; }
 if (!mutationShardPath || !mutationShardPath.startsWith(outputTarget)) { fs.mkdirSync(outputTarget, { recursive: true }); mutationShardPath = path.join(outputTarget, 'results.jsonl'); }
 return mutationShardPath;
}
export function mutationDepth() { return (MUT_ALS.getStore() || []).length; }
export function observe(rec) {
 const tgt = (process.env.DRIFT_OBSERVE || '').trim();
 if (!tgt || !isObj(rec) || !isObj(rec.then)) return false;
 const out = tgt.endsWith('.jsonl') ? tgt : path.join(tgt, `trace-${process.pid}.jsonl`);
 fs.mkdirSync(path.dirname(out), { recursive: true });
 const row = { kind: 'trace', version: 1, ...(isStr(rec.contract) && rec.contract ? { contract: rec.contract } : {}), ...(isStr(rec.case) && rec.case ? { case: rec.case } : {}), ...(isStr(rec.test) && rec.test ? { test: rec.test } : {}), ...(Array.isArray(rec.at) && rec.at.length ? { at: rec.at } : {}), when: isObj(rec.when) ? rec.when : {}, then: rec.then };
 fs.appendFileSync(out, JSON.stringify(row) + '\n', 'utf8');
 return true;
}
export async function withMutation(target, fn) {
 if (!isObj(target) || !isStr(target.contract) || !isStr(target.case) || !isStr(target.path)) err('invalid mutation target');
 return MUT_ALS.run([...(MUT_ALS.getStore() || []), target], fn);
}
function activeMutationFor(contractId, cases) {
 const stack = MUT_ALS.getStore() || [];
 for (let i = stack.length - 1; i >= 0; i--) if (stack[i]?.contract === contractId && cases.includes(stack[i].case)) return stack[i];
 return null;
}
export class DriftContext {
 constructor(contractId, testId, cases, level, mutationOverride = null) {
  if (!Array.isArray(cases) || !cases.length) err(`@DriftCase for "${testId}" requires at least one case id`);
  Object.assign(this, { contractId, testId, cases: [...new Set(cases)], level: level || 'unit', reads: new Map(), whenReads: new Map(), unobservedCases: new Set(), inputFiles: new Map(), obs: {} });
  const m = (this.mutationOverride = mutationOverride ?? activeMutationFor(contractId, this.cases));
  this.view = loadView(contractId);
  const isW = Boolean(m && m.contract === contractId && (m.isWhen === true || (isStr(m.path) && m.path.startsWith(`/cases/${escapePointer(m.case)}/when/`))));
  const isS = Boolean(m && isStr(m.path) && m.path.startsWith(`/cases/${escapePointer(m.case)}/seam/`));
  this.mutatedWhen = isW ? applyMutation(this.view.cases[m.case]?.when || {}, contractId, m.case, m.path, m.after, 'when', m.segments || null) : null;
  this.mutatedThen = (m && m.contract === contractId && !isW && !isS) ? applyMutation(this.view.cases[m.case]?.then || {}, contractId, m.case, m.path, m.after, 'then', m.segments || null) : null;
  for (const c of this.cases) {
   if (!this.view.cases || !(c in this.view.cases)) err(`contract "${contractId}" has no case "${c}"`);
   this.reads.set(c, new Set());
   this.whenReads.set(c, new Set());
  }
 }
 _wt(c) {
  return this._convertedTable('when', (this.mutatedWhen && this.mutationOverride.case === c) ? this.mutatedWhen : (this.view.cases[c]?.when || {}));
 }
 _tt(c) {
  return this._convertedTable('then', (this.mutatedThen && this.mutationOverride.case === c) ? this.mutatedThen : (this.view.cases[c]?.then || {}));
 }
 _convertedTable(side, table) {
  if (!Object.values(table).some((v) => isObj(v) && 'convert_from' in v)) return table;
  return Object.fromEntries(Object.entries(table).map(([k, v]) => [k, isObj(v) && 'convert_from' in v
   ? desugar03Rel(v, this.view.units ?? {}, this.view.schema?.[side]?.[k]?.unit) : v]));
 }
 _tag(c) {
  if (!this.reads.has(c)) err(`test "${this.testId}" is not tagged with case "${c}"`);
 }
 _u03(v) { return this.view.drift === '0.3' ? unwrap03Eq(v) : v; }
 _whenEnv(c, payload = null, explicitWhen = null) {
  return buildWhenEnv(this._wt(c), this._projMap('when'), this._tt(c), this._projMap('then'), payload, explicitWhen, readPointer, checkRelationalLeaf, this.contractId, c);
 }
 when(c, k) {
  this._tag(c);
  const w = this._wt(c);
  if (!(k in w)) err(`case "${c}" has no when.${k}`);
  this.whenReads.get(c).add(k);
  return this._u03(w[k]);
 }
 findWhen(c, k, fb = undefined) {
  this._tag(c);
  const w = this._wt(c);
  if (!(k in w)) return fb;
  this.whenReads.get(c).add(k);
  return this._u03(w[k]);
 }
 whenTable(c) {
  this._tag(c);
  const wt = cloneJson(this._wt(c)), wr = this.whenReads.get(c);
  for (const k of Object.keys(wt)) wr.add(k);
  return this.view.drift === '0.3' ? Object.fromEntries(Object.entries(wt).map(([k, v]) => [k, unwrap03Eq(v)])) : wt;
 }
 unreadWhen(c) {
  this._tag(c);
  const wr = this.whenReads.get(c);
  return Object.keys(this._wt(c)).filter((k) => !wr.has(k)).sort();
 }
 async forEachCase(fn) {
  for (const c of this.cases) await fn(c, this.whenTable(c));
 }
 expect(c, k) {
  this._tag(c);
  const t = this._tt(c);
  if (!(k in t)) err(`case "${c}" has no then.${k}`);
  this.reads.get(c).add(k);
  return this._u03(t[k]);
 }
 findThen(c, k, fb = undefined) {
  this._tag(c);
  const t = this._tt(c);
  if (!(k in t)) return fb;
  this.reads.get(c).add(k);
  return this._u03(t[k]);
 }
 then(c) {
  this._tag(c);
  const seen = this.reads.get(c);
  const is03 = this.view.drift === '0.3';
  return new Proxy(this._tt(c), {
   get(tgt, prop, recv) {
    if (isStr(prop) && prop in tgt) seen.add(prop);
    const val = Reflect.get(tgt, prop, recv);
    return is03 ? unwrap03Eq(val) : val;
   },
  });
 }
 recordInput(filePath, pre = null) {
  return recordContextInput(this, filePath, pre, process.cwd(), inputDigest, resolveEventsFile, recordDiscovery, INVENTORIES, flushInventory, path);
 }
 readFixture(filePath, encoding = 'utf8') {
  const raw = fs.readFileSync(path.resolve(process.cwd(), String(filePath)));
  this.recordInput(filePath, raw);
  return encoding ? stripBom(raw.toString(encoding)) : raw;
 }
 bindUiEnvironment(p, o) { return bindUiEnvironment(this, p, o); }
 _recordObs(cid, pay) {
  delete this.obs[cid];
  if (this.view.drift !== '0.3' || this.mutationOverride || this.selfStub) return;
  const enc = (v, d = 0) => {
   if (d > 6) throw 0;
   if (v === null || typeof v === 'boolean') return v;
   if (typeof v === 'string') { if (v.length > 1024 && [...v].length > 1024) throw 0; return v; }
   if (typeof v === 'number') { if (!Number.isFinite(v) || (Number.isInteger(v) && !Number.isSafeInteger(v))) throw 0; return v; }
   if (Array.isArray(v)) { if (v.length > 64) throw 0; return v.map((x) => enc(x, d + 1)); }
   if (isObj(v)) {
    const ks = Object.keys(v); if (ks.length > 64) throw 0;
    const o = {};
    for (const k of ks) { if (d === 0 && (k === '_frame' || k === '_when_env')) continue; o[k[0] === '$' ? '$' + k : k] = enc(v[k], d + 1); }
    return o;
   }
   throw 0;
  };
  try {
   const ep = enc(pay), s = JSON.stringify(ep);
   if (!s) return;
   const n = Buffer.byteLength(s);
   if (n <= 4096) this.obs[cid] = { schema: 'drift.observation/1', outcome: 'returned', payload: ep };
   else if (!WARNED.has(cid)) {
    WARNED.add(cid);
    console.warn(`drift: obs >4096B (${n}B) omitted (${cid})`);
   }
  } catch {}
 }
 _recordProjectedObs(cid, pay, ch) {
  delete this.obs[cid];
  const hasCb = isObj(ch) && Object.entries(ch).some(([k, v]) => k !== 'frame' && k !== 'strictFrame' && typeof v === 'function');
  const obj = isObj(pay), isUi = obj && (pay.schema === 'drift.ui-observation/1' || isObj(pay.evidence));
  if (hasCb || isUi || pay == null || this.view.drift !== '0.3' || this.mutationOverride || this.selfStub) return;
  const tt = this._tt(cid), proj = this._projMap('then'), inv = isObj(this.view.invariants) ? this.view.invariants : {};
  const need = new Set(Object.keys(tt));
  if (!need.size) return;
  for (const k of Object.keys(inv)) need.add(k);
  const add = (x) => { if (isStr(x) && !x.startsWith('when.')) need.add(x.startsWith('then.') ? x.slice(5) : x); else if (Array.isArray(x)) x.forEach(add); };
  for (const c of [...Object.values(tt), ...Object.values(inv)]) {
   if (!isObj(c)) continue;
   const p = isObj(c.peer) ? c.peer : null;
   for (const x of [p?.eq, p?.le, p?.ge, p?.sum, p?.balance?.add, p?.balance?.sub, c.eq_field, c.le_field, c.ge_field, c.sum_fields]) add(x);
  }
  let out = {};
  for (const k of need) {
   const inTt = k in tt;
   if (k in proj) {
    const rd = readPointer(pay, proj[k]);
    if (rd.found) out = writePointer(out, proj[k], rd.value);
    else if (inTt && obj && k in pay) out = writePointer(out, proj[k], pay[k]);
    else if (inTt) return;
   } else if (obj && k in pay) out = writePointer(out, `/${escapePointer(k)}`, pay[k]);
   else if (inTt) return;
  }
  this._recordObs(cid, out);
 }
 async check(caseId, checks, when = null) {
  this._tag(caseId);
  const seen = this.reads.get(caseId), tt = this._tt(caseId), whenEnv = this._whenEnv(caseId, checks, when);
  const src = isObj(checks) && isObj(checks.then) && !Object.keys(tt).some((k) => k in checks) ? checks.then : checks;
  let decl = true;
  const pay = {};
  for (const [k, exp] of Object.entries(tt)) {
   if (!isObj(src) || !(k in src)) aErr(`${this.contractId}.${caseId}: no check for then.${k}`);
   const fn = src[k];
   if (typeof fn === 'function') { decl = false; await invokeVerifiedCallback(fn, this.contractId, caseId, k, unwrap03Eq(exp)); }
   else { checkProjectedLeaf(this.contractId, caseId, k, exp, checks, {}, this.mutationOverride, false, 'no check for', whenEnv); pay[k] = fn; }
   seen.add(k);
  }
  if (decl && !Object.keys(this._projMap('then')).length) this._recordObs(caseId, pay);
  else delete this.obs[caseId];
 }
 async checkBounds(caseId, domain, checks) {
  this._tag(caseId);
  const samples = expandDomain(domain, false);
  const seen = this.reads.get(caseId);
  const list = [];
  for (const [k, exp] of Object.entries(this._tt(caseId))) {
   const fn = isObj(checks) ? checks[k] : undefined;
   if (typeof fn !== 'function') aErr(`${this.contractId}.${caseId}: no check for then.${k}`);
   list.push([k, unwrap03Eq(exp), fn]);
  }
  for (const s of samples) {
   for (const [k, exp, fn] of list) {
    try {
     await invokeVerifiedCallback(fn, this.contractId, caseId, k, exp, s);
    } catch (e) {
     if (isAssertErr(e) && !String(e.message || '').includes('[counterexample:')) {
      aErr(`${this.contractId}.${caseId}.then.${k} failed [counterexample: ${JSON.stringify(s)}]: ${e.message}`);
     }
     throw e;
    }
   }
  }
  for (const [k] of list) seen.add(k);
 }
 _domSpec(p) {
  const specs = this.view.param_specs;
  if (!isObj(specs)) err(`contract "${this.contractId}" has no param_specs`);
  if (Array.isArray(p)) {
   if (!p.length) err('profile parameter array must not be empty');
   return Object.fromEntries(p.map((k) => {
    if (!isStr(k) || !(k in specs)) err(`contract "${this.contractId}" has no bounded param_specs.${k}`);
    return [k, specs[k]];
   }));
  }
  if (!isStr(p) || !(p in specs)) err(`contract "${this.contractId}" has no bounded param_specs.${p}`);
  return specs[p];
 }
 profileDomain(p) { return expandDomain(this._domSpec(p), Boolean(this.mutationOverride)); }
 async checkProfileBounds(caseId, p, checks) { return this.checkBounds(caseId, this._domSpec(p), checks); }
 _projMap(side) { return extractProjectionMap(this.view, side); }
 buildInput(caseId, base = {}) {
  this._tag(caseId);
  const wp = !this.mutatedWhen ? this.view?.__plan?.cases?.[caseId]?.when_pointers : null;
  const whenProj = isObj(wp) ? wp : this._projMap('when'), bare = isObj(wp), wr = this.whenReads.get(caseId);
  let out = cloneJson(isObj(base) ? base : {});
  for (const [k, rawV] of Object.entries(this._wt(caseId))) {
   wr.add(k);
   const v = unwrap03Eq(rawV);
   if (k in whenProj) out = writePointer(out, whenProj[k], v, bare);
   else if (isObj(out)) out[k] = cloneJson(v);
  }
  return out;
 }
 buildOutput(caseId, base = {}) {
  this._tag(caseId);
  this.recordInput(`.drift/self-stub/${this.contractId}`, 'sha256:self-stub');
  return synthesizeViewOutput(this.view, caseId, base, this._tt(caseId), !(this.mutatedThen && this.mutationOverride?.case === caseId));
 }
 async checkProjection(caseId, payload, checks = {}, when = null) {
  delete this.obs[caseId];
  const r = await runProjectionChecks(this, caseId, payload, checks, when);
  this._recordProjectedObs(caseId, payload, checks);
  return r;
 }
 async checkAdverse(caseId, harness, checks = {}) { return runAdverseChecks(this, caseId, harness, checks); }
 async checkSeamBounds(caseId, idOrRes, prodCase, checks, base = {}) {
  return runSeamBoundsChecks(this, caseId, idOrRes, prodCase, checks, base, resolveStubContract, synthesizeViewVariants);
 }
 checkFrame(caseId, frameObs) { return verifyCaseFrame(this, caseId, frameObs, true); }
 async checkIdempotency(caseId, obs) { return runIdempotencyProbe(this, caseId, obs, runProjectionChecks); }
 checkSeamProbe(caseId, obs) { return runSeamProbe(this, caseId, obs); }
 checkRollback(caseId, obs) { return runRollbackProbe(this, caseId, obs); }
 checkLogSink(caseId, obs) { return runLogSinkProbe(this, caseId, obs); }
 async checkView(caseId, view, checks = {}, when = null) {
  this._tag(caseId);
  await checkViewTable(this.contractId, caseId, this._tt(caseId), this.reads.get(caseId), view, checks, this.mutationOverride, METRICS, () => this._projMap('then'), this._whenEnv(caseId, view, when));
 }
 fullyReadCases() {
  return this.cases.filter((c) => {
   if (this.unobservedCases && this.unobservedCases.has(c)) return false;
   const keys = Object.keys(this.view.cases[c]?.then || {});
   const forbidden = forbiddenWritesOf(this.view, c);
   const reqProbes = requiredProbesOf(this.view, c);
   const seen = this.reads.get(c);
   return keys.length > 0 && seen.size >= keys.length + forbidden.length + reqProbes.length
    && keys.every((k) => seen.has(k))
    && forbidden.every((r) => seen.has(`@frame:${r}`))
    && reqProbes.every((p) => seen.has(`@probe:${p}`));
  });
 }
}
export function resetDriftCache() {
 flushAllInventories();
 clearUpstreamCache();
 for (const m of [VIEWS, TOML_DIRS, WARMED, BATCH, METRICS, DIGESTS, DERIVED, DISCOVERED_CLASSES, DISCOVERED_TESTS]) {
  m.clear();
 }
 envCache = selectionCache = fastContractCache = mutationCache = eventsDirCache = shardPath = mutationShardPath = null;
}
export function selectFiles(sel = process.env.DRIFT_SELECT || '', rootDir = process.cwd()) {
 const raw = isStr(sel) ? (sel && fs.existsSync(sel) ? readJson(sel) : null) : sel;
 return resolveSelectedFiles(raw, rootDir, fs, path);
}
export function testIdOf(t) {
 const [file, name] = extractTestOrigin(t);
 if (!file) err('runDriftCase needs t (pass the node:test TestContext: async (t) => runDriftCase({ ..., t }, ...)) or test ("Class#method")');
 const rel = path.relative(process.cwd(), file);
 if (!rel || rel.startsWith('..') || path.isAbsolute(rel)) err(`run the tests from the project root or pass test: ${file} is outside ${process.cwd()}`);
 const unsafe = /[\s#[\]()]+/gu;
 return `${rel.split(/[\\/]/u).join('.').replace(unsafe, '_')}#${name.split(' > ').join('/').replace(unsafe, '_')}`;
}
function derivedTestId(t, contract, project) {
 const id = prefixTestId(testIdOf(t), project), [file, name] = extractTestOrigin(t), origin = `${file} > ${name}`, key = `${contract}\u0000${id}`, first = DERIVED.get(key);
 if (first === origin) err(`test "${origin}" runs contract ${contract} twice: call runDriftCase once per contract or pass distinct test ids`);
 if (first !== undefined) err(`"${first}" and "${origin}" both map to test id ${id} for contract ${contract}: rename one test or pass test`);
 DERIVED.set(key, origin);
 return id;
}
function prefixTestId(id, project) {
 const raw = String(project ?? process.env.DRIFT_TEST_PREFIX ?? '').trim();
 if (!raw) return id;
 const p = raw.replace(/[\s#[\]/\\]+/gu, '_');
 return p && id.includes('#') && !id.startsWith(`${p}.`) ? `${p}.${id}` : id;
}
export async function runDriftCase({ contract, test, t, project, strictWhen, allowUnreadWhen, cases, level = 'unit' } = {}, fn) {
 if (strictWhen && allowUnreadWhen) throw new Error('strictWhen and allowUnreadWhen cannot both be true');
 let dk = '';
 if (!test) { test = derivedTestId(t, contract, project); dk = `${contract}\u0000${test}`; }
 else test = prefixTestId(test, project);
 try { if (!shouldRun(contract, test, cases)) return 'skipped-by-select'; } catch (e) { if (dk) DERIVED.delete(dk); throw e; }
 let ctx;
 try { ctx = new DriftContext(contract, test, cases, level); } catch (e) { if (dk) DERIVED.delete(dk); writeEvent({ test, contract, cases, level, outcome: 'failed', read: [] }); throw e; }
 const version = ctx.view.ref || ctx.view.digest || '', mutCfg = loadMutants(), start = performance.now();
 const enforceWhen = allowUnreadWhen ? false : Boolean(strictWhen || process.env.DRIFT_STRICT_WHEN === '1' || process.env.DRIFT_STRICT_WHEN === 'true');
 let passed = false, controlErr = null;
 try {
  await CTX_ALS.run(ctx, () => fn(ctx));
  if (enforceWhen) {
   for (const cid of ctx.cases) {
    const u = ctx.unreadWhen(cid);
    if (u.length) aErr(`${contract}.${cid}: unread ${u.map((k) => `when.${k}`).join(', ')}`);
   }
  }
  verifyRecordedInputs(contract, test, ctx.inputFiles, DIGESTS, fs, hashBuf, aErr);
  passed = true;
 } catch (e) { controlErr = e; }
 const is03 = ctx.view.drift === '0.3';
 if (is03 && Array.isArray(ctx.view.required_capabilities)) {
  for (const rc of ctx.view.required_capabilities) if (!CAPS_03.includes(rc)) err(`bridge.capability_unsupported:${rc}`);
 }
 const readCases = ctx.fullyReadCases();
 const obsOut = {};
 if (is03 && passed && !ctx.selfStub) {
  for (const cid of readCases) {
   const o = ctx.obs[cid];
   if (!o) continue;
   const hasFr = ctx.obsFrames && cid in ctx.obsFrames;
   if (forbiddenWritesOf(ctx.view, cid).length && !hasFr) continue;
   obsOut[cid] = hasFr ? { ...o, frame: { writes: ctx.obsFrames[cid] } } : o;
  }
 }
 writeEvent({ test, contract, cases: ctx.cases, level: ctx.level, outcome: passed ? 'passed' : 'failed', read: readCases, ...(version ? { digest: version } : {}), ...(is03 ? { schema: '0.3', capabilities: CAPS_03 } : {}), ...(Object.keys(obsOut).length ? { observations: obsOut } : {}) });
 const elapsed = Math.max(1, performance.now() - start);
 if (mutCfg) await runCaseMutants(mutCfg, resolveMutationFile(mutCfg.outT), ctx, contract, passed, elapsed, performance, isAssertErr, withMutation, (target) => new DriftContext(contract, test, cases, level, target), fn, fs);
 if (!passed) { if (dk) DERIVED.delete(dk); throw controlErr; }
 return 'passed';
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 process.exit(runDriftCli(process.argv.slice(2), execFileSync, fs, path, process));
}
