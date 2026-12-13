# DRIFT Diagnostic Error Catalog (`DR-E*`)

> Every diagnostic emitted by `drift check`, `drift review`, `drift approve`, `drift gate`, and `verifier/drift_verify.py` carries a permanent `DR-E*` identifier. Removed codes are never reused.

Run `drift explain <CODE>` (for example `drift explain DR-E601`) in your terminal for instant offline guidance.

## Quick Index

| Code | Name | Stage | Summary Cause |
|---|---|---|---|
| [`DR-E001`](#dr-e001) | `TOML_SYNTAX` | `Q0` | The file is not valid TOML 1.0, or it defines the same key twice. |
| [`DR-E002`](#dr-e002) | `SCHEMA_UNSUPPORTED` | `Q0` | The drift header is missing or names a schema other than "0.3" (including retired schema "0.2"). |
| [`DR-E003`](#dr-e003) | `VALUE_INVALID` | `Q0` | A value has the wrong type or form: ids are lowercase kebab-case, integers fit in +-(2^53-1), dates appear only in approval.at, and approval refs use dr1: (config) or dr2b:/dr2a: (0.3) hex. |
| [`DR-E004`](#dr-e004) | `COMMENT_UNSUPPORTED` | `Q0` | The file contains a TOML comment. Comments sit outside the digest and the formatter cannot keep them. |
| [`DR-E101`](#dr-e101) | `UNKNOWN_PREDICATE` | `Q0` | A when/then key is not in the vocabulary of the declared profile; the kernel vocabulary is empty. |
| [`DR-E102`](#dr-e102) | `UNKNOWN_KEY` | `Q0` | The key is not part of the schema of this block. |
| [`DR-E103`](#dr-e103) | `ID_MISMATCH` | `Q1` | The id, or the profile name, differs from the file name. |
| [`DR-E104`](#dr-e104) | `MISSING_KEY` | `Q0` | A required key is missing or empty. |
| [`DR-E105`](#dr-e105) | `ID_DUPLICATE` | `Q1` | An identifier, definition, link or inherited domain conflicts: a case, decision, invariant, parameter, projection, concept, predicate, risk or control is defined twice, lacks its reciprocal risk/control link, or contradicts or loosens a profile extends or invariant constraint. |
| [`DR-E201`](#dr-e201) | `SCALE_INVALID` | `Q6` | A scale value is not one of "1/4", "2/4", "3/4", "4/4". |
| [`DR-E202`](#dr-e202) | `ENUM_INVALID` | `Q0` | The value is not one of the allowed words. |
| [`DR-E203`](#dr-e203) | `REVISIT_MISSING` | `Q6` | evidence is not observed and revisit_if is missing. |
| [`DR-E204`](#dr-e204) | `PICK_UNKNOWN` | `Q6` | pick names an option that does not exist. |
| [`DR-E205`](#dr-e205) | `CASE_REF_UNKNOWN` | `Q1` | A card names a case that is neither in the contract nor inherited from the profile. |
| [`DR-E206`](#dr-e206) | `OPTIONS_COUNT` | `Q6` | A card has no options or more than 4. |
| [`DR-E207`](#dr-e207) | `SOURCE_MISSING` | `Q6` | An assumption or divergence card has no source. |
| [`DR-E208`](#dr-e208) | `WHY_MISSING` | `Q6` | The pick costs more hours than an alternative that is not dominated, and why is missing. |
| [`DR-E209`](#dr-e209) | `TEXT_TOO_LONG` | `Q0` | intent or concept means is more than one sentence, ask is longer than 120 characters or does is longer than 100. |
| [`DR-E401`](#dr-e401) | `PROFILE_NOT_FOUND` | `Q1` | The profile named in [use] is not in the profiles directory. |
| [`DR-E402`](#dr-e402) | `PARAM_MISSING` | `Q1` | A parameter declared by the profile has no value in [use]. |
| [`DR-E403`](#dr-e403) | `PARAM_UNKNOWN` | `Q1` | [use] sets a parameter the profile does not declare. |
| [`DR-E404`](#dr-e404) | `PLACEHOLDER_UNRESOLVED` | `Q1` | A \${name} placeholder does not name a parameter of the profile. |
| [`DR-E405`](#dr-e405) | `WAIVE_UNKNOWN` | `Q1` | [use].waive names a case the profile does not define. |
| [`DR-E406`](#dr-e406) | `REQUIRES_UNMET` | `Q2` | A contract violates a profile requirement, declares case writes outside scope.writes, binds code outside assurance.guards.target, or names an unknown case or predicate in cutover.intentional_diffs. |
| [`DR-E601`](#dr-e601) | `APPROVAL_STALE` | `Q5` | The digest in [approval] (ref in 0.2, or behavior_ref / assurance_ref in 0.3) no longer matches the resolved content and profiles. |
| [`DR-E602`](#dr-e602) | `APPROVAL_BLOCKED` | `Q5` | An open card or question that blocks approval, indirect = "unknown", or a todo value is present while approving or approved. |
| [`DR-E603`](#dr-e603) | `APPROVER_UNKNOWN` | `Q5` | The approver is not listed in the active core@1 policy. |
| [`DR-E701`](#dr-e701) | `EVENT_INVALID` | `Q4` | A line of the events file is not a valid proof event, misses 0.3 schema or required capabilities, or carries an invalid observations envelope. |
| [`DR-E702`](#dr-e702) | `KEY_INPUT_MISSING` | `Q4` | An input of the proof key or 0.3 execution key is missing, so no result can be reused. |

---

## DR-E001

<a id="dr-e001"></a>
- **Symbolic Name:** `TOML_SYNTAX`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** The file is not valid TOML 1.0, or it defines the same key twice.
- **Remediation:** Fix the syntax at the reported position; define each key once.

## DR-E002

<a id="dr-e002"></a>
- **Symbolic Name:** `SCHEMA_UNSUPPORTED`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** The drift header is missing or names a schema other than "0.3" (including retired schema "0.2").
- **Remediation:** Start every contract, profile, and configuration file with drift = "0.3".

## DR-E003

<a id="dr-e003"></a>
- **Symbolic Name:** `VALUE_INVALID`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** A value has the wrong type or form: ids are lowercase kebab-case, integers fit in +-(2^53-1), dates appear only in approval.at, and approval refs use dr1: (config) or dr2b:/dr2a: (0.3) hex.
- **Remediation:** Write the value with the type or form named in the message.

## DR-E004

<a id="dr-e004"></a>
- **Symbolic Name:** `COMMENT_UNSUPPORTED`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** The file contains a TOML comment. Comments sit outside the digest and the formatter cannot keep them.
- **Remediation:** Move the text into a prose key (intent, ask, why, because) or delete it.

## DR-E101

<a id="dr-e101"></a>
- **Symbolic Name:** `UNKNOWN_PREDICATE`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** A when/then key is not in the vocabulary of the declared profile; the kernel vocabulary is empty.
- **Remediation:** Use a predicate of the profile vocabulary; adding one means publishing a new profile version.

## DR-E102

<a id="dr-e102"></a>
- **Symbolic Name:** `UNKNOWN_KEY`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** The key is not part of the schema of this block.
- **Remediation:** Rename it as suggested or remove it; prose belongs in the existing prose keys.

## DR-E103

<a id="dr-e103"></a>
- **Symbolic Name:** `ID_MISMATCH`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** The id, or the profile name, differs from the file name.
- **Remediation:** Make id equal to the file name without .toml; a profile lives in <name>@<N>.toml.

## DR-E104

<a id="dr-e104"></a>
- **Symbolic Name:** `MISSING_KEY`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** A required key is missing or empty.
- **Remediation:** Add the key named in the path.

## DR-E105

<a id="dr-e105"></a>
- **Symbolic Name:** `ID_DUPLICATE`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** An identifier, definition, link or inherited domain conflicts: a case, decision, invariant, parameter, projection, concept, predicate, risk or control is defined twice, lacks its reciprocal risk/control link, or contradicts or loosens a profile extends or invariant constraint.
- **Remediation:** Rename or remove the duplicate, restore the reciprocal risk/control link, tighten the conflicting clause to satisfy the profile or invariant, or waive an inherited case in [use].waive.

## DR-E201

<a id="dr-e201"></a>
- **Symbolic Name:** `SCALE_INVALID`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** A scale value is not one of "1/4", "2/4", "3/4", "4/4".
- **Remediation:** Write the anchored scale as a string, e.g. "2/4".

## DR-E202

<a id="dr-e202"></a>
- **Symbolic Name:** `ENUM_INVALID`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** The value is not one of the allowed words.
- **Remediation:** Use one of the values listed in the message.

## DR-E203

<a id="dr-e203"></a>
- **Symbolic Name:** `REVISIT_MISSING`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** evidence is not observed and revisit_if is missing.
- **Remediation:** Add revisit_if: an observable condition that reopens the decision.

## DR-E204

<a id="dr-e204"></a>
- **Symbolic Name:** `PICK_UNKNOWN`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** pick names an option that does not exist.
- **Remediation:** Set pick to an option id, or to "" while the card is open.

## DR-E205

<a id="dr-e205"></a>
- **Symbolic Name:** `CASE_REF_UNKNOWN`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** A card names a case that is neither in the contract nor inherited from the profile.
- **Remediation:** Link the card to an existing case id.

## DR-E206

<a id="dr-e206"></a>
- **Symbolic Name:** `OPTIONS_COUNT`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** A card has no options or more than 4.
- **Remediation:** Keep 1 to 4 options; split the decision when more are needed.

## DR-E207

<a id="dr-e207"></a>
- **Symbolic Name:** `SOURCE_MISSING`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** An assumption or divergence card has no source.
- **Remediation:** Add source: the legacy reference, ADR or owner decision the card rests on.

## DR-E208

<a id="dr-e208"></a>
- **Symbolic Name:** `WHY_MISSING`
- **Quality / Lifecycle Stage:** `Q6`
- **Cause:** The pick costs more hours than an alternative that is not dominated, and why is missing.
- **Remediation:** Add why in one line.

## DR-E209

<a id="dr-e209"></a>
- **Symbolic Name:** `TEXT_TOO_LONG`
- **Quality / Lifecycle Stage:** `Q0`
- **Cause:** intent or concept means is more than one sentence, ask is longer than 120 characters or does is longer than 100.
- **Remediation:** Label `options.<x>.does` (<=100 code points); use why or unsigned note.

## DR-E401

<a id="dr-e401"></a>
- **Symbolic Name:** `PROFILE_NOT_FOUND`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** The profile named in [use] is not in the profiles directory.
- **Remediation:** Check name and version, or pass --profiles DIR.

## DR-E402

<a id="dr-e402"></a>
- **Symbolic Name:** `PARAM_MISSING`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** A parameter declared by the profile has no value in [use].
- **Remediation:** Add the parameter to [use].

## DR-E403

<a id="dr-e403"></a>
- **Symbolic Name:** `PARAM_UNKNOWN`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** [use] sets a parameter the profile does not declare.
- **Remediation:** Remove it or use the suggested name.

## DR-E404

<a id="dr-e404"></a>
- **Symbolic Name:** `PLACEHOLDER_UNRESOLVED`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** A \${name} placeholder does not name a parameter of the profile.
- **Remediation:** Use a declared parameter name.

## DR-E405

<a id="dr-e405"></a>
- **Symbolic Name:** `WAIVE_UNKNOWN`
- **Quality / Lifecycle Stage:** `Q1`
- **Cause:** [use].waive names a case the profile does not define.
- **Remediation:** Waive only inherited case ids.

## DR-E406

<a id="dr-e406"></a>
- **Symbolic Name:** `REQUIRES_UNMET`
- **Quality / Lifecycle Stage:** `Q2`
- **Cause:** A contract violates a profile requirement, declares case writes outside scope.writes, binds code outside assurance.guards.target, or names an unknown case or predicate in cutover.intentional_diffs.
- **Remediation:** Satisfy the profile requirement, align case writes, bind.code and cutover entries with the contract scope and vocabulary, or choose a fitting profile.

## DR-E601

<a id="dr-e601"></a>
- **Symbolic Name:** `APPROVAL_STALE`
- **Quality / Lifecycle Stage:** `Q5`
- **Cause:** The digest in [approval] (ref in 0.2, or behavior_ref / assurance_ref in 0.3) no longer matches the resolved content and profiles.
- **Remediation:** Run drift diff approved <file> or drift review --base approved and ask an approver to approve again; never edit [approval] by hand.

## DR-E602

<a id="dr-e602"></a>
- **Symbolic Name:** `APPROVAL_BLOCKED`
- **Quality / Lifecycle Stage:** `Q5`
- **Cause:** An open card or question that blocks approval, indirect = "unknown", or a todo value is present while approving or approved.
- **Remediation:** Decide the card, answer the question, replace todo values or qualify the indirect effects from the sources, then approve.

## DR-E603

<a id="dr-e603"></a>
- **Symbolic Name:** `APPROVER_UNKNOWN`
- **Quality / Lifecycle Stage:** `Q5`
- **Cause:** The approver is not listed in the active core@1 policy.
- **Remediation:** Use an approver listed by the clean, currently approved policy configuration.

## DR-E701

<a id="dr-e701"></a>
- **Symbolic Name:** `EVENT_INVALID`
- **Quality / Lifecycle Stage:** `Q4`
- **Cause:** A line of the events file is not a valid proof event, misses 0.3 schema or required capabilities, or carries an invalid observations envelope.
- **Remediation:** Fix the adapter output: provide test, contract, cases, level and outcome, plus schema = "0.3", required capabilities and valid drift.observation/1 observations on 0.3 contracts.

## DR-E702

<a id="dr-e702"></a>
- **Symbolic Name:** `KEY_INPUT_MISSING`
- **Quality / Lifecycle Stage:** `Q4`
- **Cause:** An input of the proof key or 0.3 execution key is missing, so no result can be reused.
- **Remediation:** Provide every environment field; until then the proof runs again.
