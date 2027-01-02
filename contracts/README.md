# TreeQ transport contracts

M1a covers **legacy `/api/v1/upload/analyze`**, named `treeq.legacy-analysis.v1`; M1b adds `treeq.legacy-assessment.v1` under `legacy-reporting-policy.v1`. Neither implements the proposed scientific `RunReport` or isolated-tree protocol.

The canonical Python model is [`services/api/app/schemas/analyze.py`](../services/api/app/schemas/analyze.py). Keep it there while the existing API is the producer boundary; the shared Python package moves with v2 rather than adding an uninstalled import to ML or its container now.

```powershell
# Repository root; API environment already contains Pydantic.
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py --check
```

Generated files:

- `schema/legacy-analysis-v1.schema.json`: structural schema from Pydantic
- `apps/web/src/lib/generated/legacy-analysis-v1.ts`: Zod validators and inferred types

The generator intentionally handles a small schema subset and rejects unsupported keywords. Do not hand-edit generated files. Pydantic can export structural JSON Schema using [`model_json_schema`](https://docs.pydantic.dev/latest/concepts/json_schema/); custom cross-field validators still need explicit parity coverage. The web uses the installed [Zod 3](https://v3.zod.dev/) runtime.

`apps/web/src/lib/analysis-contract.ts` applies the semantic checks after structural parsing. Both live fetch and demo XHR call this parser. Python validates producer data before publishing its segmented artifact. Invalid producer responses become a safe 502, and malformed successful browser responses are rejected before rendering.

`fixtures/legacy-analysis-v1.json` is **synthetic software test data**, not tree measurements. Python and TypeScript run the same cases. Tests cover counts, identities, sampling fractions, exclusion reason/stage pairs, bounds, strict number types and nulls. Nonfinite values and duplicate IDs have additional tests. Matching these fixtures is not a claim of general equivalence for every possible JSON Schema keyword.

Compatibility policy:

- Unknown keys in legacy v1 are ignored. Known optional ML fields are explicitly modeled and preserved. A source-level API test detects newly serialized ML tree fields that the API has not modeled
- Optional absent/null values are unknown; no inferred source count, species confidence or original-file hash. Python may serialize an absent optional field as null; the browser may retain it absent. Neither means zero
- Counts accept mathematically integral JSON numbers (`1` and `1.0`); numeric strings and booleans are refused. Counts/IDs fit JavaScript safe integers
- `input_sha256` identifies sampled XYZ little-endian float64 **before height normalization**, not file bytes. `biomass_kg` retains its legacy meaning of AGB + BGB
- `status: ok` is execution status. Passing transport validation does not assign `accepted`, prove sum/pool/domain validity, validate a biomass method or certify carbon credits
- Density bounds are sensitivity scenarios. They are not full uncertainty or 95% confidence intervals. Historical numeric totals and archived artifact bytes are not rewritten
- The existing frozen bundle retains its manifest/byte validation reader; tests confirm its full result remains compatible, without replacing its recorded metadata or rewriting its files

## LegacyAssessment (M1b)

The strict assessment schema lives in `services/api/app/schemas/legacy_assessment.py`, with a pure Python adapter in `app/services/legacy_assessment.py` and a TypeScript mirror in `apps/web/src/lib/legacy-assessment.ts`. Its structural models are included in the same generated legacy contract outputs above. `fixtures/legacy-assessment-v1.json` supplies shared synthetic policy cases.

- The API validates the legacy producer response, ignores any producer-supplied assessment, then derives its own before artifact publication. The response model and browser parser reject an attached assessment that disagrees with the deterministic adapter
- `execution: completed` and `completeness: refused` deliberately coexist. No legacy quantity is accepted and both primary totals are null, even when old reported values or zero-valued carbon exist
- Positive geometry and reported nonnegative carbon/CO2 are provisional. Nonpositive geometry is null/refused; absent carbon is null/refused. Reasons describe this reporting policy, not a newly discovered ML failure
- The four assessed quantities are adapter scope, not a reconstructed user request; field units do not prove input units. Recorded segment exclusions remain separate and missing exclusions remain unknown
- Archived carbon may remain provisional when geometry is refused by the adapter. This preserves old data without inventing its derivation; it is not the dependency propagation required for new scientific calculations
- Both demo and dashboard render the policy through the result view model. Frozen files retain original bytes; the adapter neither upgrades their evidence nor rewrites their provenance

Next: [versioned input and RunReport](../docs/superpowers/plans/2026-09-13-treeq-next-implementation.md) with protocol/datum/model provenance, dependency propagation and report lifecycle. Until then, M1a/M1b are a safer legacy boundary and reporting policy, not completed M1/M2.
