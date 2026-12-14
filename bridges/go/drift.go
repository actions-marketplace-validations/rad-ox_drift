// Package drift provides a zero-dependency MIT test bridge for DRIFT 0.3 contracts in Go (`go test`).
package drift

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
)

// Version is the synchronized DRIFT bridge release version.
const Version = "0.16.2"

// SupportedCapabilities lists the schema 0.3 capabilities implemented by this Go bridge.
var SupportedCapabilities = []string{
	"eq",
	"ne",
	"min",
	"max",
	"in",
	"not_in",
	"contains",
	"prefix",
	"suffix",
	"tol",
	"keys",
}

// Spec describes a bound DRIFT test execution.
type Spec struct {
	Contract     string
	Test         string
	Cases        []string
	Level        string
	ResolvedDir  string
	EventsTarget string
}

type resolvedContract struct {
	Drift                string                  `json:"drift"`
	ID                   string                  `json:"id"`
	Digest               string                  `json:"digest"`
	Ref                  string                  `json:"ref"`
	RequiredCapabilities []string                `json:"required_capabilities"`
	Cases                map[string]resolvedCase `json:"cases"`
}

type resolvedCase struct {
	At   []string               `json:"at"`
	When map[string]any         `json:"when"`
	Then map[string]any         `json:"then"`
}

// CaseHandle exposes contract inputs (`When`), expectation checks (`Check`), and non-proving stub helpers (`BuildOutput`).
type CaseHandle struct {
	doc          resolvedContract
	allowedCases map[string]bool
	readKeys     map[string]map[string]bool
	observations map[string]map[string]any
	selfStubbed  bool
}

// RequireCapabilities fails closed when the contract requires capabilities unsupported by this bridge.
func RequireCapabilities(required []string) error {
	sup := make(map[string]bool, len(SupportedCapabilities))
	for _, c := range SupportedCapabilities {
		sup[c] = true
	}
	for _, r := range required {
		if !sup[r] {
			return fmt.Errorf("drift: unsupported required capability %q", r)
		}
	}
	return nil
}

// When reads a declared `when.<key>` input for `caseID`.
func (h *CaseHandle) When(caseID, key string) (any, error) {
	rc, ok := h.doc.Cases[caseID]
	if !ok {
		return nil, fmt.Errorf("drift: unknown case %q in contract %q", caseID, h.doc.ID)
	}
	v, ok := rc.When[key]
	if !ok {
		return nil, fmt.Errorf("drift: missing when.%s in %s#%s", key, h.doc.ID, caseID)
	}
	if m, isMap := v.(map[string]any); isMap && len(m) == 1 {
		if eqVal, hasEq := m["eq"]; hasEq {
			return eqVal, nil
		}
	}
	return v, nil
}

// BuildOutput materializes a literal map of `eq` expectations for test setup without crediting `then.*` reads.
func (h *CaseHandle) BuildOutput(caseID string) (map[string]any, error) {
	rc, ok := h.doc.Cases[caseID]
	if !ok {
		return nil, fmt.Errorf("drift: unknown case %q in contract %q", caseID, h.doc.ID)
	}
	h.selfStubbed = true
	out := make(map[string]any, len(rc.Then))
	for k, spec := range rc.Then {
		if m, isMap := spec.(map[string]any); isMap {
			if eqVal, hasEq := m["eq"]; hasEq {
				out[k] = eqVal
				continue
			}
		}
		out[k] = spec
	}
	return out, nil
}

// Check verifies `actual` observations against every declared `then.*` field of `caseID` and records a lossless observation.
func (h *CaseHandle) Check(caseID string, actual map[string]any) error {
	if !h.allowedCases[caseID] {
		return fmt.Errorf("drift: case %q was not declared in Spec.Cases", caseID)
	}
	rc, ok := h.doc.Cases[caseID]
	if !ok {
		return fmt.Errorf("drift: unknown case %q in contract %q", caseID, h.doc.ID)
	}
	if actual == nil {
		return fmt.Errorf("drift: nil actual observation map for %s#%s", h.doc.ID, caseID)
	}
	if h.readKeys[caseID] == nil {
		h.readKeys[caseID] = make(map[string]bool)
	}
	for key, rule := range rc.Then {
		val, present := actual[key]
		if !present {
			return fmt.Errorf("drift: no check for then.%s in %s#%s", key, h.doc.ID, caseID)
		}
		if err := CheckValue(key, val, rule); err != nil {
			return err
		}
		h.readKeys[caseID][key] = true
	}
	obsCopy := make(map[string]any, len(actual))
	for k, v := range actual {
		obsCopy[k] = v
	}
	h.observations[caseID] = map[string]any{
		"schema":  "drift.observation/1",
		"payload": obsCopy,
	}
	return nil
}

// FullyReadCases returns sorted case IDs for which every declared `then.*` key was checked (unless self-stubbed).
func (h *CaseHandle) FullyReadCases() []string {
	if h.selfStubbed {
		return []string{}
	}
	var out []string
	for cid := range h.allowedCases {
		rc, ok := h.doc.Cases[cid]
		if !ok {
			continue
		}
		rk := h.readKeys[cid]
		allRead := true
		for k := range rc.Then {
			if !rk[k] {
				allRead = false
				break
			}
		}
		if allRead {
			out = append(out, cid)
		}
	}
	sort.Strings(out)
	if out == nil {
		return []string{}
	}
	return out
}

func asFloat(v any) (float64, bool) {
	switch n := v.(type) {
	case int:
		return float64(n), true
	case int64:
		return float64(n), true
	case float64:
		if math.IsNaN(n) || math.IsInf(n, 0) {
			return 0, false
		}
		return n, true
	case json.Number:
		f, err := n.Float64()
		return f, err == nil && !math.IsNaN(f) && !math.IsInf(f, 0)
	default:
		return 0, false
	}
}

func valuesEqual(a, b any) bool {
	if fa, okA := asFloat(a); okA {
		if fb, okB := asFloat(b); okB {
			return fa == fb
		}
	}
	return reflect.DeepEqual(a, b)
}

// CheckValue evaluates a single DRIFT `0.3` field constraint against an observed value.
func CheckValue(field string, actual any, rule any) error {
	m, isMap := rule.(map[string]any)
	if !isMap {
		if !valuesEqual(actual, rule) {
			return fmt.Errorf("drift: expected then.%s=%v, got %v", field, rule, actual)
		}
		return nil
	}
	if eqVal, hasEq := m["eq"]; hasEq {
		if tolRaw, hasTol := m["tol"].(map[string]any); hasTol {
			fa, okA := asFloat(actual)
			fe, okE := asFloat(eqVal)
			if !okA || !okE {
				return fmt.Errorf("drift: tol on then.%s requires numeric values", field)
			}
			diff := math.Abs(fa - fe)
			if absTol, ok := asFloat(tolRaw["abs"]); ok && diff > absTol {
				return fmt.Errorf("drift: then.%s=%v exceeds abs tol %v from %v", field, actual, absTol, eqVal)
			}
			if relTol, ok := asFloat(tolRaw["rel"]); ok && diff > relTol*math.Abs(fe) {
				return fmt.Errorf("drift: then.%s=%v exceeds rel tol %v from %v", field, actual, relTol, eqVal)
			}
		} else if !valuesEqual(actual, eqVal) {
			return fmt.Errorf("drift: expected then.%s=%v, got %v", field, eqVal, actual)
		}
	}
	if neVal, hasNe := m["ne"]; hasNe && valuesEqual(actual, neVal) {
		return fmt.Errorf("drift: forbidden value then.%s=%v", field, actual)
	}
	if minVal, hasMin := m["min"]; hasMin {
		fa, okA := asFloat(actual)
		fm, okM := asFloat(minVal)
		if !okA || !okM || fa < fm {
			return fmt.Errorf("drift: expected then.%s >= %v, got %v", field, minVal, actual)
		}
	}
	if maxVal, hasMax := m["max"]; hasMax {
		fa, okA := asFloat(actual)
		fm, okM := asFloat(maxVal)
		if !okA || !okM || fa > fm {
			return fmt.Errorf("drift: expected then.%s <= %v, got %v", field, maxVal, actual)
		}
	}
	if inList, hasIn := m["in"].([]any); hasIn {
		matched := false
		for _, item := range inList {
			if valuesEqual(actual, item) {
				matched = true
				break
			}
		}
		if !matched {
			return fmt.Errorf("drift: expected then.%s in %v, got %v", field, inList, actual)
		}
	}
	if notInList, hasNotIn := m["not_in"].([]any); hasNotIn {
		for _, item := range notInList {
			if valuesEqual(actual, item) {
				return fmt.Errorf("drift: expected then.%s not_in %v, got %v", field, notInList, actual)
			}
		}
	}
	if sub, hasContains := m["contains"].(string); hasContains {
		s, ok := actual.(string)
		if !ok || !strings.Contains(s, sub) {
			return fmt.Errorf("drift: expected then.%s to contain %q, got %v", field, sub, actual)
		}
	}
	if pref, hasPref := m["prefix"].(string); hasPref {
		s, ok := actual.(string)
		if !ok || !strings.HasPrefix(s, pref) {
			return fmt.Errorf("drift: expected then.%s prefix %q, got %v", field, pref, actual)
		}
	}
	if suf, hasSuf := m["suffix"].(string); hasSuf {
		s, ok := actual.(string)
		if !ok || !strings.HasSuffix(s, suf) {
			return fmt.Errorf("drift: expected then.%s suffix %q, got %v", field, suf, actual)
		}
	}
	return nil
}

func resolveEventPaths(target string) (string, string, error) {
	if target == "" {
		target = os.Getenv("DRIFT_EVENTS")
	}
	if target == "" {
		return "", "", errors.New("drift: DRIFT_EVENTS is not set")
	}
	if strings.HasSuffix(target, ".jsonl") {
		base := strings.TrimSuffix(target, ".jsonl")
		return target, base + ".meta.json", nil
	}
	if err := os.MkdirAll(target, 0o755); err != nil {
		return "", "", err
	}
	shard := filepath.Join(target, fmt.Sprintf("go-%d.jsonl", os.Getpid()))
	meta := filepath.Join(target, fmt.Sprintf("go-%d.meta.json", os.Getpid()))
	return shard, meta, nil
}

func updateInventorySidecar(metaPath, testID string) error {
	parts := strings.SplitN(testID, "#", 2)
	if len(parts) != 2 || parts[0] == "" || parts[1] == "" {
		return fmt.Errorf("drift: test identifier %q must follow <ClassOrSuite>#<testName>", testID)
	}
	cls := parts[0]
	type sidecar struct {
		Version int      `json:"version"`
		Classes []string `json:"classes"`
		Tests   []string `json:"tests"`
	}
	sc := sidecar{Version: 1}
	if raw, err := os.ReadFile(metaPath); err == nil && len(raw) > 0 {
		_ = json.Unmarshal(raw, &sc)
	}
	classSet := map[string]bool{cls: true}
	for _, c := range sc.Classes {
		classSet[c] = true
	}
	testSet := map[string]bool{testID: true}
	for _, t := range sc.Tests {
		testSet[t] = true
	}
	sc.Version = 1
	sc.Classes = sc.Classes[:0]
	for c := range classSet {
		sc.Classes = append(sc.Classes, c)
	}
	sort.Strings(sc.Classes)
	sc.Tests = sc.Tests[:0]
	for t := range testSet {
		sc.Tests = append(sc.Tests, t)
	}
	sort.Strings(sc.Tests)
	encoded, err := json.Marshal(sc)
	if err != nil {
		return err
	}
	tmp := fmt.Sprintf("%s.%d.tmp", metaPath, os.Getpid())
	if err := os.WriteFile(tmp, append(encoded, '\n'), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, metaPath)
}

// RunDriftCase loads the resolved contract view, executes `fn`, and appends a schema `0.3` proof event + `.meta.json` inventory entry.
func RunDriftCase(spec Spec, fn func(*CaseHandle) error) error {
	if spec.Contract == "" || len(spec.Cases) == 0 || spec.Level == "" || spec.Test == "" {
		return errors.New("drift: Spec requires non-empty Contract, Test, Cases, and Level")
	}
	resDir := spec.ResolvedDir
	if resDir == "" {
		resDir = os.Getenv("DRIFT_RESOLVED")
	}
	if resDir == "" {
		return errors.New("drift: DRIFT_RESOLVED is not set")
	}
	viewPath := filepath.Join(resDir, spec.Contract+".json")
	raw, err := os.ReadFile(viewPath)
	if err != nil {
		return fmt.Errorf("drift: cannot read resolved view %s: %w", viewPath, err)
	}
	var doc resolvedContract
	if err := json.Unmarshal(raw, &doc); err != nil {
		return fmt.Errorf("drift: invalid resolved JSON in %s: %w", viewPath, err)
	}
	if doc.Drift != "0.3" {
		return fmt.Errorf("drift: unsupported resolved schema %q (expected \"0.3\")", doc.Drift)
	}
	if err := RequireCapabilities(doc.RequiredCapabilities); err != nil {
		return err
	}
	allowed := make(map[string]bool, len(spec.Cases))
	for _, cid := range spec.Cases {
		if _, exists := doc.Cases[cid]; !exists {
			return fmt.Errorf("drift: case %q absent from resolved contract %q", cid, spec.Contract)
		}
		allowed[cid] = true
	}
	shardPath, metaPath, err := resolveEventPaths(spec.EventsTarget)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(shardPath), 0o755); err != nil {
		return err
	}

	handle := &CaseHandle{
		doc:          doc,
		allowedCases: allowed,
		readKeys:     make(map[string]map[string]bool),
		observations: make(map[string]map[string]any),
	}

	runErr := fn(handle)
	outcome := "passed"
	readCases := []string{}
	if runErr != nil {
		outcome = "failed"
	} else {
		readCases = handle.FullyReadCases()
	}

	event := map[string]any{
		"schema":       "0.3",
		"test":         spec.Test,
		"contract":     spec.Contract,
		"digest":       doc.Digest,
		"cases":        spec.Cases,
		"level":        spec.Level,
		"outcome":      outcome,
		"read":         readCases,
		"capabilities": SupportedCapabilities,
	}
	if len(handle.observations) > 0 && runErr == nil && !handle.selfStubbed {
		event["observations"] = handle.observations
	}
	line, err := json.Marshal(event)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(shardPath, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		return err
	}
	_, wErr := f.Write(append(line, '\n'))
	cErr := f.Close()
	if wErr != nil {
		return wErr
	}
	if cErr != nil {
		return cErr
	}
	if err := updateInventorySidecar(metaPath, spec.Test); err != nil {
		return err
	}
	return runErr
}
