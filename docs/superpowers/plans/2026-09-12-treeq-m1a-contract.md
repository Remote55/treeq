# M1a — verified legacy transport boundary

**Scope:** slice แรกของ M1: schema เดียวสำหรับผล v1 ที่รันอยู่, runtime validation ทั้ง fetch/XHR, และ missing-value semantics. ไม่เติม `accepted`, protocol, original-file hash หรือ model provenance ย้อนหลังให้ legacy reports

**Design ruling:** คง Python DTO ที่ `services/api/app/schemas/analyze.py` เป็น canonical source ระหว่างที่ `/v1/upload/analyze` ยังเป็น consumer หลัก Generate versioned JSON Schema และ Zod/TS ไป `contracts/schema` / `apps/web/src/lib/generated`. เลื่อนการย้าย Python package และ ML runtime dependency ไปพร้อม v2 producer เพื่อไม่สร้าง import/deployment paths สองชุดก่อนมี input protocol จริง นี่คือ M1a ไม่ใช่ M1 ทั้งหมด

## Tasks

- [x] Add shared tiny valid/invalid transport fixtures; fail on malformed counts/types/hash/range/IDs and missing runtime validation. Historical report bytes remain unchanged
- [x] Strengthen canonical legacy Pydantic transport with finite strict scalars, optional unknown values, and explicit semantic checks. Keep legacy unknown-field ignore policy; model actual ML tree fields instead of silently dropping them
- [x] Export deterministic JSON Schema and generated Zod/types with a check command; generator refuses unsupported validation keywords. Implement semantic checks separately in Python/TS and run shared parity fixtures. JSON Schema alone does not encode every semantic rule
- [x] Replace duplicated TS DTOs with generated types; call one parser in live fetch and demo XHR before rendering; map invalid payloads to a safe public error
- [x] Keep absent carbon/CO2e null through view/table; real zero remains zero. Replace READY with neutral reported-result copy
- [x] Add CI drift check and path triggers; targeted tests, typecheck/lint and source review. No full local ML suite or production deployment

## Contract policy

- v1 accepts extra keys and ignores them, matching historical API compatibility. v2 strict version/unknown-field policy is still planned
- Finite numbers, safe integer counts/IDs, hexadecimal SHA-256; no bool/string coercion in number fields
- `total_trees == len(trees)`, unique/disjoint measured/excluded IDs; reported counts must reconcile. Missing optional diagnostics stay unknown
- When source points/fraction are recorded, check their relationship allowing the producer's four-decimal rounding; empty-input fraction is zero
- Bounds low <= high; these are density sensitivity bounds, not a confidence interval. Do not require central estimate to fall inside a density scenario without method metadata
- Preserve reported legacy totals; validating transport/counts does not prove sum/pool/domain/scientific validity. No accepted/completeness claim from HTTP success
- `input_sha256` is analysed XYZ little-endian float64 **before height normalization**, not original upload bytes. `biomass_kg` remains legacy total biomass; never relabel AGB

## Execution ledger

- Plan prepared after read-only API/ML/web contract review. M0 follow-up complete. Root owns schema/generation/clients; delegated consumer task owns view-model/table only
- M1a completed in the working tree, verified with the M1b integration on 13 September: web 202 tests/15 files, API focused 156 tests, exporter 9 tests, generated drift check, TypeScript, lint and API mypy passed. These suites overlap; do not add them to older counts. See the [implementation report](../../audits/2026-09-13-m1-implementation-report.md) for exact commands and limits
- M1b is now a bounded legacy reporting adapter. Versioned input/RunReport, scientific dependency propagation, registry/run identity and durable report semantics remain M1c/M2 work. See the [continuation plan](2026-09-13-treeq-next-implementation.md). No v2 or isolated-tree dispatch was implemented in M1a/M1b
