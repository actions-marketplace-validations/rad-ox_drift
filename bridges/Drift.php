<?php
declare(strict_types=1);

namespace Drift;

use RuntimeException;

/**
 * Zero-dependency PHP 8.2+ forward verification bridge for DRIFT.
 * Consumes precompiled drift.bridge-plan/2 plans and conforms to drift.bridge-capabilities/1.
 */
final class Drift
{
    public const VERSION = 'drift.php@0.16.2';
    public const BRIDGE_RUNTIME_BASELINE = 'php-8.2-cli';
    public const CAPABILITIES = ['predicates', 'projections', 'forbid_keys', 'not_in', 'case_frames', 'counterexample_replay', 'in_process_mutants'];
    public const SUPPORTED_REL_KEYS = ['eq', 'in', 'not_in', 'min', 'max', 'len', 'min_len', 'max_len', 'non_empty', 'prefix', 'suffix', 'contains', 'forbid_keys', 'allowed_keys', 'le_field', 'ge_field', 'eq_field', 'sum_fields', 'monotonic', 'step_max_delta', 'sum_total', 'approx', 'abs_tol', 'rel_tol', 'balance_fields'];

    public static function bridgeCapabilities(): array
    {
        return ['schema' => 'drift.bridge-capabilities/1', 'bridge' => 'drift.php', 'version' => self::VERSION, 'runtime_baseline' => self::BRIDGE_RUNTIME_BASELINE, 'capabilities' => self::CAPABILITIES];
    }

    public static function requireCapabilities(array $required): void
    {
        foreach ($required as $cap) {
            if (!in_array((string)$cap, self::CAPABILITIES, true)) self::rej('bridge.capability_unsupported:' . (string)$cap);
        }
    }

    public static function resolvePointer(array $doc, string $pointer): array
    {
        if ($pointer === '' || $pointer === '/') return [true, $doc];
        if ($pointer[0] !== '/') return [array_key_exists($pointer, $doc), $doc[$pointer] ?? null];
        $cur = $doc;
        foreach (explode('/', substr($pointer, 1)) as $rawSeg) {
            $seg = str_replace(['~1', '~0'], ['/', '~'], $rawSeg);
            if (!is_array($cur) || !array_key_exists($seg, $cur)) return [false, null];
            $cur = $cur[$seg];
        }
        return [true, $cur];
    }

    private static function h(array $a, string $k): bool { return array_key_exists($k, $a); }
    private static function fin(mixed $v): bool { return (is_int($v) || is_float($v)) && is_finite((float)$v); }
    private static function eq(mixed $a, mixed $b): bool
    {
        if (is_bool($a) || is_bool($b)) return is_bool($a) && is_bool($b) && $a === $b;
        if (self::fin($a) || self::fin($b)) return self::fin($a) && self::fin($b) && abs((float)$a - (float)$b) <= 1e-9;
        if ($a === null || $b === null) return $a === $b;
        if (is_array($a) && is_array($b)) {
            if (count($a) !== count($b)) return false;
            if (array_is_list($a) && array_is_list($b)) { foreach ($a as $i => $v) if (!self::eq($v, $b[$i])) return false; return true; }
            foreach ($a as $k => $v) if (!self::h($b, (string)$k) || !self::eq($v, $b[$k])) return false;
            return true;
        }
        return $a === $b;
    }

    private static function fm(mixed $val): bool
    {
        if (!is_array($val)) return false;
        foreach ($val as $v) {
            if (is_int($v) && $v >= 0) continue;
            if (!is_array($v) || array_diff(array_keys($v), ['writes', 'operations', 'events', 'before', 'after', 'observed'])) return false;
        }
        return $val === [] || !array_is_list($val);
    }

    private static function hasK(mixed $v, string $fk, bool $rt = true, int $d = 0): bool
    {
        if ($d > 64) self::rej('observation.incomplete: max_depth_exceeded (> 64)');
        if (!is_array($v)) return false;
        if (($v['_truncated'] ?? false) === true || ($v['__truncated__'] ?? false) === true) self::rej('observation.incomplete: truncated_capture');
        if (array_is_list($v)) { foreach ($v as $x) if (self::hasK($x, $fk, false, $d + 1)) return true; return false; }
        if (self::h($v, $fk)) return true;
        foreach ($v as $k => $x) if (!($rt && (string)$k === '_frame' && self::fm($x)) && self::hasK($x, $fk, false, $d + 1)) return true;
        return false;
    }

    private static function rej(string $m): never { throw new RuntimeException($m); }
    private static function rV(string $k, string $d): never { self::rej("then.{$k}: {$d}"); }

    public static function checkValue(string $k, mixed $a, mixed $e, bool $p = true, array $o = [], array $pt = [], array $we = []): void
    {
        if (is_float($a) && !is_finite($a)) self::rV($k, 'non-finite float');
        if (!is_array($e) || array_is_list($e)) { if (!$p || !self::eq($a, $e)) self::rV($k, 'mismatch'); return; }
        if (!$e) self::rV($k, 'empty predicate');
        foreach (array_keys($e) as $op) if (!in_array((string)$op, self::SUPPORTED_REL_KEYS, true)) self::rV($k, "unsupported operator {$op}");
        $n = is_string($a) ? (function_exists('mb_strlen') ? mb_strlen($a, 'UTF-8') : preg_match_all('/./us', $a)) : (is_array($a) ? count($a) : -1);
        if (self::h($e, 'eq') && (!$p || !self::eq($a, $e['eq']))) self::rV($k, 'eq');
        $ser = self::h($e, 'monotonic') || self::h($e, 'sum_total') || self::h($e, 'step_max_delta');
        if (self::h($e, 'in') && !(is_array($e['in']) && $p && array_reduce($e['in'], fn($z, $c) => $z || self::eq($a, $c), false))) self::rV($k, 'in');
        if (self::h($e, 'not_in')) {
            if (!$p || $a === null) self::rV($k, 'null in not_in');
            if (is_array($e['not_in'])) { foreach ($e['not_in'] as $f) if (self::eq($a, $f)) self::rV($k, 'not_in'); }
            elseif (!self::eq($a, $e['not_in'])) self::rV($k, 'mutant killed');
        }
        if (self::h($e, 'approx')) {
            $at = self::h($e, 'abs_tol') && self::fin($e['abs_tol']) ? (float)$e['abs_tol'] : 0.0;
            $rt = self::h($e, 'rel_tol') && self::fin($e['rel_tol']) ? (float)$e['rel_tol'] : 0.0;
            if (!self::fin($a) || !self::fin($e['approx']) || (!self::h($e, 'abs_tol') && !self::h($e, 'rel_tol')) || $at < 0.0 || $rt < 0.0 || abs((float)$a - (float)$e['approx']) > $at + $rt * abs((float)$e['approx'])) self::rV($k, 'approx');
        }
        if (!$ser && self::h($e, 'min') && (!self::fin($a) || !self::fin($e['min']) || (float)$a + 1e-9 < (float)$e['min'])) self::rV($k, '< min');
        if (!$ser && self::h($e, 'max') && (!self::fin($a) || !self::fin($e['max']) || (float)$a - 1e-9 > (float)$e['max'])) self::rV($k, '> max');
        if (self::h($e, 'len') && (!is_int($e['len']) || $e['len'] < 0 || $n !== $e['len'])) self::rV($k, 'len');
        if (self::h($e, 'min_len') && (!is_int($e['min_len']) || $e['min_len'] < 0 || $n < $e['min_len'])) self::rV($k, '< min_len');
        if (self::h($e, 'max_len') && (!is_int($e['max_len']) || $e['max_len'] < 0 || $n < 0 || $n > $e['max_len'])) self::rV($k, '> max_len');
        if (self::h($e, 'non_empty') && (!is_bool($e['non_empty']) || $n < 0 || ($e['non_empty'] ? $n <= 0 : $n !== 0))) self::rV($k, 'non_empty');
        if (self::h($e, 'prefix') && (!is_string($e['prefix']) || !is_string($a) || !str_starts_with($a, $e['prefix']))) self::rV($k, 'prefix');
        if (self::h($e, 'suffix') && (!is_string($e['suffix']) || !is_string($a) || !str_ends_with($a, $e['suffix']))) self::rV($k, 'suffix');
        if (self::h($e, 'contains')) {
            $ce = $e['contains']; $reqs = is_array($ce) && array_is_list($ce) ? $ce : [$ce];
            $ok = is_string($a) ? (is_string($ce) ? str_contains($a, $ce) : (is_array($ce) && array_is_list($ce) && array_reduce($ce, fn($z, $s) => $z && is_string($s) && str_contains($a, $s), true)))
                : (is_array($a) && array_is_list($a) && array_reduce($reqs, fn($z, $r) => $z && array_reduce($a, fn($f, $it) => $f || self::eq($it, $r), false), true));
            if (!$ok) self::rV($k, 'contains');
        }
        if (self::h($e, 'forbid_keys')) {
            if (!is_array($a) || (array_is_list($a) && $a)) self::rV($k, 'expected object');
            $ir = ($a === $o);
            if (is_array($e['forbid_keys'])) { foreach ($e['forbid_keys'] as $fk) if (self::hasK($a, (string)$fk, $ir)) self::rV($k, "forbidden key {$fk}"); }
            elseif (!is_string($e['forbid_keys']) || !self::hasK($a, $e['forbid_keys'], $ir)) self::rV($k, 'forbid_keys');
        }
        if (self::h($e, 'allowed_keys')) {
            if (!is_array($a) || !is_array($e['allowed_keys'])) self::rV($k, 'expected object');
            foreach (array_keys($a) as $ak) if (!((string)$ak === '_frame' && is_array($a[$ak])) && !in_array((string)$ak, $e['allowed_keys'], true)) self::rV($k, "key {$ak} not allowed");
        }
        $tol = $e['abs_tol'] ?? 1e-9;
        foreach (['le_field', 'ge_field', 'eq_field'] as $op) {
            if (!self::h($e, $op)) continue;
            [$f, $pr] = self::resolvePeer($o, $pt, $e[$op], $we);
            if (!($f && ($op === 'eq_field' ? self::eq($a, $pr) : (self::fin($a) && self::fin($pr) && ($op === 'le_field' ? $a - $tol <= $pr : $a + $tol >= $pr))))) self::rV($k, $op);
        }
        foreach (['sum_fields', 'balance_fields'] as $op) {
            if (!self::h($e, $op)) continue;
            $ex = $e[$op]; if (!is_array($ex) || !self::fin($a) || ($op === 'sum_fields' && count($ex) < 2)) self::rV($k, $op);
            $sd = $op === 'sum_fields' ? ['add' => $ex] : $ex; $tot = 0.0; $mag = 0.0;
            foreach (['add' => 1, 'sub' => -1] as $s => $sg) foreach (($sd[$s] ?? []) as $ref) {
                [$f, $pr] = self::resolvePeer($o, $pt, $ref, $we);
                if (!$f || !self::fin($pr)) self::rV($k, "missing peer {$ref}");
                $tot += $sg * $pr; $mag += abs((float)$pr);
            }
            $ptol = (self::h($e, 'abs_tol') || self::h($e, 'rel_tol')) ? ((float)($e['abs_tol'] ?? 0.0) + (float)($e['rel_tol'] ?? 0.0) * $mag) : 1e-9;
            if (!is_finite($tot) || abs($a - $tot) > $ptol) self::rV($k, $op);
        }
        if ($ser) {
            if (!is_array($a) || !$a || ((self::h($e, 'monotonic') || self::h($e, 'step_max_delta')) && !array_is_list($a))) self::rV($k, 'bad sequence');
            $vs = array_values($a);
            foreach ($vs as $i => $v) {
                if (!self::fin($v) || (self::h($e, 'min') && $v + $tol < $e['min']) || (self::h($e, 'max') && $v - $tol > $e['max'])) self::rV($k, 'sequence bounds');
                if ($i === 0) continue;
                $pv = $vs[$i - 1];
                if (self::h($e, 'monotonic') && !match ($e['monotonic']) { 'non_decreasing' => $pv - $tol <= $v, 'non_increasing' => $pv + $tol >= $v, 'strictly_increasing' => $pv + $tol < $v, 'strictly_decreasing' => $pv - $tol > $v, default => false }) self::rV($k, 'monotonic');
                if (self::h($e, 'step_max_delta') && (!self::fin($e['step_max_delta']) || $e['step_max_delta'] <= 0 || abs($v - $pv) > $e['step_max_delta'] + $tol)) self::rV($k, 'step_max_delta');
            }
            if (self::h($e, 'sum_total')) {
                $tot = array_sum($vs); $b = is_array($e['sum_total']) ? $e['sum_total'] : ['eq' => $e['sum_total']];
                if (!is_finite((float)$tot) || !$b) self::rV($k, 'sum_total');
                foreach ($b as $op => $bd) if (!self::fin($bd) || !match ($op) { 'eq' => abs($tot - $bd) <= $tol, 'min' => $tot + $tol >= $bd, 'max' => $tot - $tol <= $bd, default => false }) self::rV($k, 'sum_total');
            }
        }
    }

    private static function resolvePeer(array $observed, array $projThen, mixed $ref, array $whenEnv): array
    {
        if (!is_string($ref) || $ref === '') return [false, null];
        if (str_starts_with($ref, 'when.')) {
            if (array_key_exists($ref, $observed)) return [true, $observed[$ref]];
            $inputs = array_replace($whenEnv, $observed['_when_env'] ?? [], $observed['before'] ?? [], $observed['when'] ?? []);
            $k = substr($ref, 5);
            return [array_key_exists($k, $inputs), $inputs[$k] ?? null];
        }
        if (str_starts_with($ref, 'then.')) $ref = substr($ref, 5);
        return self::resolvePointer($observed, $projThen[$ref] ?? (str_starts_with($ref, '/') ? $ref : '/' . str_replace(['~', '/'], ['~0', '~1'], $ref)));
    }

    private static function verifySinglePhpFrame(string $res, mixed $obs, bool $isAmbient): void
    {
        $checked = false;
        $lbl = $isAmbient ? "undeclared write on perimeter resource \"{$res}\"" : "frame.violation:{$res}";
        if (is_int($obs) && $obs >= 0) { if ($obs > 0) self::rej("{$lbl}: expected 0 writes, observed {$obs}"); return; }
        if (is_array($obs) && !array_is_list($obs)) {
            foreach (['writes', 'operations', 'events'] as $wk) {
                if (!self::h($obs, $wk)) continue;
                $wv = $obs[$wk];
                if ((is_int($wv) && $wv >= 0) || (is_array($wv) && array_is_list($wv))) {
                    $checked = true;
                    if ((is_int($wv) ? $wv : count($wv)) > 0) self::rej("{$lbl}: expected 0 writes");
                } else self::rej("frame.invalid:{$res}: {$wk} must be a non-negative integer");
            }
            if (self::h($obs, 'before') && self::h($obs, 'after')) {
                $checked = true;
                if (!self::eq($obs['before'], $obs['after'])) self::rej("{$lbl}: snapshots differ");
            }
        }
        if (!$checked) self::rej("frame.invalid:{$res}: missing writes or snapshots");
    }

    public static function checkFrame(array $cv, string $cid, array $fr, array &$rk): void
    {
        $sw = $cv['scope']['writes'] ?? []; $cd = $cv['cases'][$cid] ?? [];
        $hc = self::h($cd, 'writes') && is_array($cd['writes']); $al = $hc ? $cd['writes'] : $sw; $ck = [];
        if ($hc) foreach ($sw as $r) {
            $b = explode('#', (string)$r)[0];
            if (!in_array($r, $al, true) && !in_array($b, $al, true)) {
                $ck[] = (string)$r; $ck[] = $b;
                if (!self::h($fr, (string)$r) && !self::h($fr, $b)) continue;
                $o = self::h($fr, (string)$r) ? $fr[$r] : $fr[$b];
                $hm = is_array($o) && !array_is_list($o) && (self::h($o, 'writes') || self::h($o, 'operations') || self::h($o, 'events') || (self::h($o, 'before') && self::h($o, 'after')));
                if ($hm) self::verifySinglePhpFrame((string)$r, $o, false);
                if (is_array($o) && !array_is_list($o) && ($o['observed'] ?? null) === false) continue;
                if (!$hm) self::verifySinglePhpFrame((string)$r, $o, false);
            }
            $rk[] = "@frame:{$r}";
        }
        foreach ($fr as $fk => $fo) {
            $b = explode('#', (string)$fk)[0];
            if (!in_array((string)$fk, $ck, true) && !in_array((string)$fk, $al, true) && !in_array($b, $al, true)) self::verifySinglePhpFrame((string)$fk, $fo, true);
        }
    }

    private static function checkField(array $obs, string $k, string $ptr, mixed $exp, array $pp, array $we): void
    {
        [$ok, $act] = self::resolvePointer($obs, $ptr);
        if (!$ok && self::h($obs, $k)) [$ok, $act] = [true, $obs[$k]];
        if (!$ok && is_array($exp) && (isset($exp['forbid_keys']) || isset($exp['allowed_keys']))) [$ok, $act] = [true, $obs];
        self::checkValue($k, $act, $exp, $ok, $obs, $pp, $we);
    }

    private static function sO(mixed $v, int $d): array
    {
        if ($d > 6) return [false, null];
        if ($v === null || is_bool($v) || is_int($v)) return [true, $v];
        if (is_float($v)) return [is_finite($v), $v];
        if (is_string($v)) {
            $n = preg_match('//u', $v) === 1 ? preg_match_all('/./us', $v) : false;
            return [$n !== false && $n <= 1024, $v];
        }
        if (!is_array($v)) return [false, null];
        $o = [];
        if (array_is_list($v)) { foreach ($v as $x) { [$ok, $y] = self::sO($x, $d + 1); if (!$ok) return [false, null]; $o[] = $y; } return [true, $o]; }
        ksort($v);
        foreach ($v as $k => $x) {
            $ks = (string)$k; if ($d === 0 && ($ks === '_frame' || $ks === '_when_env')) continue;
            [$ok, $y] = self::sO($x, $d + 1); if (!$ok) return [false, null];
            $o[str_starts_with($ks, '$') ? '$' . $ks : $ks] = $y;
        }
        return [true, $o];
    }

    private static function bO(array $pc, array $o, array $fr, bool $ef): ?array
    {
        $ks = [];
        foreach (($pc['clauses'] ?? []) as $cl) {
            if (isset($cl['pred'])) $ks[(string)$cl['pred']] = true;
            foreach (array_merge([(string)($cl['pointer'] ?? '')], array_values($cl['peer_pointers'] ?? [])) as $p) {
                $p = (string)$p; $c = strpos($p, ':/'); if ($c !== false) $p = substr($p, $c + 1);
                $g = str_replace(['~1', '~0'], ['/', '~'], explode('/', ltrim($p, '/'), 2)[0]);
                if ($g !== '') $ks[$g] = true;
            }
        }
        $sub = []; foreach ($o as $k => $v) if (isset($ks[(string)$k])) $sub[$k] = $v;
        [$ok, $pay] = self::sO($sub, 0); if (!$ok) return null;
        $env = ['schema' => 'drift.observation/1', 'outcome' => 'returned', 'payload' => $pay];
        if ($ef) {
            $fw = []; ksort($fr);
            foreach ($fr as $fk => $fo) if ((is_int($fo) && $fo > 0) || (is_array($fo) && ((isset($fo['writes']) && ((is_int($fo['writes']) && $fo['writes'] > 0) || (is_array($fo['writes']) && $fo['writes']))) || (self::h($fo, 'before') && self::h($fo, 'after') && !self::eq($fo['before'], $fo['after']))))) $fw[] = (string)$fk;
            $env['frame'] = ['writes' => $fw];
        }
        $enc = json_encode($pay, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
        return (is_string($enc) && strlen($enc) <= 4096) ? $env : null;
    }

    public static function runPlanCase(array $planDoc, string $caseId, array $observed, array $frames = []): array
    {
        $pc = $planDoc['cases'][$caseId] ?? null;
        if (!is_array($pc)) self::rej("unknown case {$caseId}");
        $rk = [];
        foreach (($pc['clauses'] ?? []) as $cl) {
            $pred = (string)($cl['pred'] ?? ''); $ptr = (string)($cl['pointer'] ?? "/{$pred}");
            if (!isset($cl['rel']) || !is_array($cl['rel'])) self::rej("missing precompiled rel in drift.bridge-plan/2 clause {$pred}");
            $pp = [];
            foreach (($cl['peer_pointers'] ?? []) as $pk => $pv) { $pp[(string)$pk] = (string)$pv; if (str_starts_with((string)$pk, 'then.')) $pp[substr((string)$pk, 5)] = (string)$pv; }
            self::checkField($observed, $pred, $ptr, $cl['rel'], $pp, array_replace($pc['when'] ?? [], $cl['when_peers'] ?? []));
            if (str_starts_with((string)($cl['clause'] ?? ''), 'then.')) $rk[] = $pred;
        }
        $sw = $planDoc['scope_writes'] ?? []; $ef = ($pc['enforces_frame'] ?? false) === true;
        self::checkFrame(['scope' => ['writes' => $sw], 'cases' => [$caseId => $ef ? ['writes' => $pc['permitted_writes'] ?? []] : []]], $caseId, $frames, $rk);
        $ok = array_reduce($ef ? array_map(fn($r) => "@frame:{$r}", $sw) : [], fn($z, $k) => $z && in_array((string)$k, $rk, true), true);
        $res = ['verified' => $ok, 'read' => array_values(array_unique($rk))];
        if ($ok && ($oe = self::bO($pc, $observed, $frames, $ef)) !== null) $res['observation'] = $oe;
        return $res;
    }

    public static function runProjectionChecks(array $planDoc, string $caseId, array $observed, array $frames = []): array
    {
        $s = (string)($planDoc['schema'] ?? '');
        if ($s !== 'drift.bridge-plan/2') self::rej("unsupported bridge-plan schema {$s} (expected drift.bridge-plan/2)");
        return self::runPlanCase($planDoc, $caseId, $observed, $frames);
    }

    public static function replayCounterexamples(array $contractView, string $caseId, array $fixtures, callable $runner, array $frames = []): int
    {
        $cid = (string)($contractView['id'] ?? '');
        $count = 0;
        foreach ($fixtures as $fx) {
            if (($fx['contract'] ?? '') === $cid && ($fx['case'] ?? '') === $caseId) {
                self::runProjectionChecks($contractView, $caseId, $runner($fx['witness']['when'] ?? []), $frames);
                $count++;
            }
        }
        return $count;
    }

    public static function emitProofShard(string $eventsPath, array $contractView, array $runs, array $phpInputs, array $envMeta = []): void
    {
        [$lines, $tests, $classes, $inputsMap] = [[], [], [], []];
        foreach ($runs as $r) {
            $testId = (string)$r['test'];
            $tests[] = $testId;
            $cls = explode('#', $testId)[0];
            if (!in_array($cls, $classes, true)) $classes[] = $cls;
            $inputsMap[$testId] = $phpInputs;
            $ev = ['contract' => (string)$contractView['id'], 'digest' => (string)$contractView['digest'], 'cases' => $r['cases'], 'level' => (string)($r['level'] ?? 'unit'), 'test' => $testId, 'outcome' => (string)$r['outcome']];
            if (!empty($r['read'])) $ev['read'] = $r['read'];
            if (($contractView['drift'] ?? '') === '0.3') {
                $ev['schema'] = '0.3';
                $ev['capabilities'] = ['rel-keys-guard/1', 'rel-peer-sum/1', 'rel-tol/1'];
                if ($ev['outcome'] === 'passed') {
                    if (!empty($r['observations']) && is_array($r['observations'])) $ev['observations'] = $r['observations'];
                    elseif (!empty($r['observation']) && is_array($r['observation']) && count($r['cases']) === 1) $ev['observations'] = [(string)$r['cases'][0] => $r['observation']];
                }
            }
            $lines[] = json_encode($ev, JSON_UNESCAPED_SLASHES);
        }
        file_put_contents($eventsPath, implode("\n", $lines) . "\n");
        $meta = ['version' => 1, 'classes' => $classes, 'tests' => $tests, 'inputs' => $inputsMap, 'env' => array_merge(['toolchain' => self::BRIDGE_RUNTIME_BASELINE, 'deps' => 'composer-lock-0', 'config' => 'phpunit-1', 'runner' => 'phpunit', 'drift' => '0.16.2', 'adapter' => self::VERSION, 'policy' => 'core@1'], $envMeta)];
        file_put_contents((string)preg_replace('/\.jsonl$/', '.meta.json', $eventsPath), json_encode($meta, JSON_UNESCAPED_SLASHES) . "\n");
    }
}
