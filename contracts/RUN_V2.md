# TreeQ run contract v2 — local implementation specification

Implemented 2026-10-04: S1 transport package, generation and semantic parsing. This is not a scientific producer, API v2 route, pilot release or accuracy validation. The protocol ID reserves the first isolated-tree path; the producer/QC policy is still developed under S2/S3. Freeze a release before claiming an immutable deployed contract.

## Installation and consumers

From the repository root, install `python -m pip install -e contracts/python` before either API/ML project. Both projects require `treeq-contracts==2.0.0`; this package has only Pydantic as a runtime dependency. It is not published on PyPI. The Docker recipe builds and installs a normal wheel in its builder. A local wheel was installed/imported in the existing ML environment; the API environment uses an editable install. Docker/remote CI for these uncommitted changes have not been run.

Generate with `python -m scripts.export_run_contract`; drift check with the same command plus `--check`. Legacy generation remains `python scripts/export_analysis_contract.py --check`. JSON Schema validates structure; Python and browser add the cross-field rules explicitly. Shared fixtures are synthetic software cases, never field measurements.

- Python: `RunRequest.model_validate`, `RunReport.model_validate`, and consumer `parse_run_report(payload, request=validated_request, original_file_sha256=consumer_hash)`.
- Browser: `parseRunRequest`, then **await** `parseRunReport(payload, expectedBinding)` before render/export. SHA-256 uses native Web Crypto. A structural parse without trusted binding cannot prove the response belongs to the active upload.
- Python model instances are revalidated at the publication boundary. A mutable object returned by a parser is not a durable immutable report store; S6 owns that lifecycle.

## Explicit context and identity

Request versions are exact: `treeq.run-request.v2` / `treeq.isolated-tree.v1`. Unknown fields and versions fail. PLY, `m`/`cm` and `xyz_z_up` are the first supported declarations. An isolated-tree declaration is required; acquisition and leaf state can be `unknown`. Declaration is not surveyed or independently verified evidence.

An explicit datum is `source_z` in **source coordinate units**, with a nonempty `source_reference` and no estimator. Estimation requires opt-in `strategy=estimate`, `estimator=lowest-populated-bin.v1`, and both supplied datum fields null. Unit normalization preserves the source origin. The reader must not subtract datum; S3 converts/interprets it exactly once. This estimator ID is a declared target, not a claim that it ran in S1.

Report versions are exact `treeq.run-report.v2`. All declared fields are required; unknown values use null plus a reason. Original file SHA-256 is top-level even if execution failed before XYZ parsing; completed lineage must repeat the same file identity. Pre-upload transport failures use public errors, not a fabricated report with a fake file hash.

Runtime records commit, dirty state, optional source digest, environment digest and platform. Unknown commit/environment/dirty state prevents accepted results. Dirty source requires a recorded source digest for accepted results. This preserves missing knowledge; hashes do not prove the recorded source is scientifically correct. Accepted model derivations require nonempty known registry identities; source/representativeness/applicability checks are additionally enforced by S3b, not inferred from a 64-character hash.

## Canonical serialization and hashes

`treeq.canonical.tagged-f64.v1` recursively tags JSON data as follows:

| JSON value | Tagged representation |
| --- | --- |
| null | `["null"]` |
| boolean | `["boolean", value]` |
| number | `["number", 16 lowercase hex digits of IEEE-754 binary64 in big-endian order]` |
| string | `["string", value]` |
| array | `["array", [tagged elements in original order]]` |
| object | `["object", [[ASCII key, tagged value], ...]]` with keys sorted by ASCII order |

Serialize tagged data with compact JSON, no ASCII escaping of Unicode, and UTF-8 without BOM. No Unicode normalization is applied. Escapes for quotes, backslash and control characters follow JSON. Reject lone surrogates, non-JSON values, nonfinite numbers and integer magnitudes above `9007199254740991`. Normalize negative zero to positive zero. All numbers, including integer-looking numbers, use F64 bits, so JSON `1` and `1.0` have the same identity. Booleans and numeric strings retain different tags. Contract numerical fields also use the shared safe range. Text lengths use Unicode code points in both runtimes.

Example preimage: `{"z":-0.0,"a":1}` becomes `["object",[["a",["number","3ff0000000000000"]],["z",["number","0000000000000000"]]]]`.

- Request digest: SHA-256 of the canonical **validated full request**, including its request ID and explicit null fields.
- Transform digest: canonical hash of the recorded `treeq.transform.v1` object (`source_units`, `axes`, `target_units`). It covers unit/axis conversion only; datum is not silently subtracted by that transform.
- Original file digest: SHA-256 of original file bytes, not JSON or XYZ.
- Normalized XYZ digest: concatenated unit-normalized, source-origin-preserving XYZ rows, IEEE-754 float64 **little-endian**, row order preserved. No text rounding or JSON float hashing. Normalize signed zeros in coordinates before hashing.
- Analysed XYZ digest: same encoding of the points actually retained in source-row order.
- Sampling index digest: selected original vertex row indices, zero-based, unsigned 64-bit **little-endian**, in the same order as analysed XYZ. It is required for `reservoir.v1`; no sampling selection is claimed for `all`.
- Protocol/environment/source/registry digests: producer must identify the concrete bytes or canonical snapshot used. A digest is not a locator; S4/S6 must retain accessible inputs/configuration where reproducibility is claimed.

## Status, dependencies and totals

Accepted/provisional values are finite; refused/unsupported values are null with a machine reason. Main size/density values are positive; a genuine zero observed extent remains zero. Diagnostics can be signed. Their null value requires a missing reason.

Completed request: all requested quantities accepted means `complete`; some accepted means `partial`; no accepted, including provisional-only, means `refused`. Failed/interrupted means completeness null, no final numerical quantities and no aggregates. Execution refusal is not a crash. Unrequested quantities may exist only as named intermediate dependencies; every requested name must have a unique result.

Dependency IDs must exist, be unique and be acyclic. AGB depends on DBH, total-tree height and wood density; BGB/aboveground carbon depend on AGB; total biomass carbon depends on AGB and BGB; CO2-equivalent stock depends on the matching carbon pool. A refused/unsupported dependency prevents a downstream value and requires `DEPENDENCY_UNAVAILABLE` with upstream IDs. Provisional inputs cannot produce accepted output and a reported provisional derivation carries `DEPENDENCY_PROVISIONAL`.

Aggregates contain explicit member IDs and check accepted status, pool, unit, method/version and numerical sum. **The first contract is a single declared tree with unique quantity names; it has no multi-tree aggregate or plot detection coverage policy.** Do not present these aggregate objects as evidence that multiple entities were detected, matched or covered. Per-request completeness does not imply capture of the whole crown or correctness of a measured quantity.

## Counts and limits

`source_points = parsed_points + rejected_points`; analysed count cannot exceed parsed count. Completed reports require at least one analysed point. Recorded effective source/analysis limits must be respected. `all` requires parsed and analysed counts/XYZ hashes to match; reservoir sampling records seed and source-index identity and must actually reduce the count. S2 records actual source rows and rejection summaries internally; header declarations are not proof that every row was read. Resource limits are service-owned inputs, not capacities demonstrated by S1 tests or a production SLA.

S1 tests establish behavior for the tested corpus and round trips; they are not a proof of equivalence for every possible payload, a validation of field units or an empirical test of geometry/biomass accuracy.
