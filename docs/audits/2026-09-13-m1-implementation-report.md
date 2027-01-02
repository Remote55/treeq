# M1a/M1b implementation follow-up — 13 กันยายน 2026

รายงานใหม่ต่อจาก [M0 follow-up](2026-09-12-m0-implementation-report.md) และ audits 10–11 กันยายน ฐาน HEAD `6ae2e4816afe80071d1b60f032d1677facfacee6`; งานยังอยู่ใน working tree ไม่ commit/push/deploy เก็บ original reports และ frozen evidence bytes ตามเดิม

## สิ่งที่ implement แล้ว

**M1a: verified legacy boundary.** Pydantic canonical DTO ตรวจ finite strict scalars, safe integers, hash/count/ID/sampling relationships และ field coverage ของ producer Generate JSON Schema/Zod/TS แทน handwritten duplicated DTOs Live fetch และ demo XHR ผ่าน parser เดียวก่อน render API validate ก่อน publish segmented artifact แล้วตอบ safe 502 เมื่อ producer ผิด contract Optional ML fields ไม่ถูก drop; missing per-tree carbon/CO2 ไม่แปลงเป็นศูนย์; real zero ยังคงศูนย์

**M1b: explicit legacy reporting policy.** API และ web มี deterministic `LegacyAssessment` รุ่นเดียวกันพร้อม shared fixtures API derive จาก validated legacy response โดยไม่เชื่อ assessment ที่ ML ส่งมา; model/client ตรวจ assessment ที่แนบมากับค่าที่ควร derive ได้ Positive geometry และ reported carbon เป็น provisional; missing values/zero geometry ไม่เป็น primary report ทุก legacy assessment มี completeness refused และ primary totals null โดย execution ยัง completed ได้ UI อธิบายความหมายและแสดง per-quantity states กับค่ารายงานเดิมอย่างชัดเจน

**Truth copy:** current allometric note ยอมรับ harvested AGB comparison ที่มีจริงใน Cameroon และระบุ scope ที่ไม่ครอบคลุม ไม่เปลี่ยน formulas/calibration หรือ frozen reports; dashboard แสดง analysed/source point counts เท่าที่มีและเรียก hash ตามความหมาย analysed XYZ ก่อน height normalization

ยังไม่ใช่ full M1: ไม่มี versioned scientific input, RunReport/dependency graph, original file lineage หรือ durable ownership และยังไม่เชื่อม isolated-tree API ใหม่

## ขอบเขตไฟล์หลัก

| ส่วน | ไฟล์ |
|---|---|
| Canonical legacy model | `services/api/app/schemas/analyze.py`, `primitives.py` |
| Assessment schema/adapter | `services/api/app/schemas/legacy_assessment.py`, `services/api/app/services/legacy_assessment.py` |
| API producer boundary | `services/api/app/api/v1/upload.py` |
| Exporter/generated output | `scripts/export_analysis_contract.py`, `contracts/schema/legacy-analysis-v1.schema.json`, `apps/web/src/lib/generated/legacy-analysis-v1.ts` |
| Shared fixtures | `contracts/fixtures/legacy-analysis-v1.json`, `contracts/fixtures/legacy-assessment-v1.json` |
| Browser validation | `analysis-contract.ts`, `legacy-assessment.ts`, `api.ts`, `demo-api.ts`, `frozen-demo.ts` ใน web lib |
| Consumer semantics | `result-view-model.ts`, demo rail/table/notice/shell, dashboard viewer page |
| CI checks | `.github/workflows/ci-api.yml`, `.github/workflows/ci-web.yml` |
| Current scientific scope note | `services/ml/pipeline/allometric.py`, `services/ml/tests/test_carbon_validation_note.py` |

Generated schema ใช้ restricted subset ที่ refuse unsupported keywords Semantic rules ทดสอบ parity แยก ไม่อ้าง universal Python/Zod equivalence และ legacy transport ยังคง ignore unknown fields เพื่อ compatibility ต่างจาก strict assessment objects

## Verification ที่รันจริง

### Web integration

จาก `D:\Project_Carbon\apps\web`:

```powershell
node node_modules/vitest/vitest.mjs run src/lib/analysis-contract.test.ts src/lib/legacy-assessment.test.ts src/lib/api.test.ts src/lib/demo-api.test.ts src/lib/result-view-model.test.ts src/lib/frozen-demo.test.ts src/lib/evidence.test.ts src/components/demo/legacy-assessment-notice.test.tsx src/components/demo/tree-result-table.test.tsx src/components/demo/result-rail.test.tsx src/components/demo/demo-shell.test.tsx src/components/demo/provenance-panel.test.tsx src/components/viewer/viewer-stage.test.tsx 'src/app/(dashboard)/dashboard/viewer/page.lifecycle.test.tsx' 'src/app/(dashboard)/dashboard/viewer/page.truth-semantics.test.tsx' --maxWorkers=1 --minWorkers=1
node node_modules/typescript/bin/tsc --noEmit
npm run lint
```

ผล 13 กันยายน 10:07:38 ไทย: **202 passed / 15 files**, 4.05 s; TypeScript ผ่าน และ ESLint ไม่มี warnings/errors Vitest แสดง Vite CJS Node API deprecation warning แยกจาก lint

ก่อนรอบสำเร็จพบ lifecycle mock ไม่มี mandatory `n_input_points` ทำให้ 2 tests fail แก้ให้ใช้ shared valid fixture ผ่าน generated schema มีการแก้ relative import ของ fixture อีกครั้ง จากนั้น 6 lifecycle cases ผ่าน ไม่เพิ่ม product fallback เพื่อซ่อน malformed payload

Tests นี้ใช้ fixtures, SSR และ hook/I/O mocks ไม่ได้เปิด Chrome หรือวัด real-browser interaction ค่า synthetic ไม่ใช่หลักฐานความแม่นยำ ML

### API integration

จาก `D:\Project_Carbon\services\api`:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_legacy_assessment.py tests/test_legacy_analysis_contract.py tests/test_analyze_schema_tracks_pipeline.py tests/test_upload_analyze.py tests/test_species_selection.py tests/test_analysis_concurrency.py tests/test_segmented_cloud_store.py tests/test_segmented_cloud_endpoint.py -q --no-cov --tb=short
.venv/Scripts/mypy.exe app
```

ผล **156 passed**, 0.73 s; strict mypy ผ่าน **27 source files** ครอบคลุม schema/policy parity, forged assessment, invalid producer rejection before publication, ML field coverage, species/concurrency/store regression HTTP tests mock ML subprocess ไม่รัน real pipeline

### Generation และ lint

จาก `D:\Project_Carbon`:

```powershell
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py --check
services/api/.venv/Scripts/python.exe -m pytest scripts/tests/test_export_analysis_contract.py -q --no-cov --tb=short
services/api/.venv/Scripts/ruff.exe check services/api/app/schemas/analyze.py services/api/app/schemas/legacy_assessment.py services/api/app/schemas/primitives.py services/api/app/services/legacy_assessment.py services/api/app/api/v1/upload.py services/api/tests/test_legacy_assessment.py services/api/tests/test_legacy_analysis_contract.py scripts/export_analysis_contract.py scripts/tests/test_export_analysis_contract.py
```

ผล 13 กันยายนหลัง integration fix: generator `status: ok`, stale `[]`; exporter tests **9 passed**, 0.11 s; Ruff ผ่านทั้งหมดในขอบเขตคำสั่งนี้

### ML note และ review

ผู้ implement รายงาน targeted allometric/interval/note tests **29 passed**, 0.06 s, Ruff/ASCII/diff checks ผ่าน และตรวจ AST เทียบ HEAD โดยละ note/docstrings แล้วส่วนคำนวณไม่เปลี่ยน Root ตรวจ diff และรับ read-only review ไม่ได้รัน full ML suite ซ้ำ รายละเอียด test grouping นี้มาจาก implementer ไม่ใช่คำสั่ง root web/API ด้านบน

Reviewer ตรวจ M1a consumer semantics และ M1b reporting boundary แก้ copy ที่เคยสื่อว่า rows ทุกแถวผ่าน geometry gates หรือ values ทุกค่ารายงานได้ และแก้คำที่สื่อ net carbon ให้เป็น legacy reported subtotal Reviewer ของแผนต่อพบ dependency propagation/timeout resource distinctions ที่นำไปแก้ในแผนแล้ว ไม่อ้าง independent review ครบทั้ง monorepo

ตัวเลขแต่ละชุดมี overlap กับการตรวจรอบก่อน **ไม่บวกเป็นจำนวน tests ใหม่ทั้งโปรเจกต์** ผลการตรวจนี้ไม่ใช่ benchmark, validation of allometric accuracy หรือการรับรองคาร์บอนเครดิต

### Final handoff checks

ตรวจ `git diff --check` ผ่าน และ tracked `docs/evidence` / `apps/web/public/demo` ไม่มี diff จาก HEAD จึงไม่ได้แก้หลักฐานต้นฉบับใน patch นี้ ข้อนี้ไม่ยืนยันว่า frozen demo ถูกสร้างจาก uncommitted pipeline รุ่นปัจจุบัน Added Python lines และ new Python files 10 ไฟล์ไม่มี non-ASCII ตาม policy ของ repo

[Verification snapshot](2026-09-13-handoff-verification.json) เก็บ source-file hashes ณ เวลาส่งต่อและผลตรวจที่บันทึกไว้ ใช้ดูความเปลี่ยนแปลงของไฟล์หลัง checkpoint ไม่ใช่ scientific provenance ของต้นไม้หรือ machine-readable raw test log ของทุกคำสั่ง

## ข้อจำกัดและงานค้างที่ยังมีผล

- LegacyAssessment เป็น archival reporting policy: ไม่มี accepted, dependency propagation หรือ provenance ที่สร้างย้อนหลังได้
- `input_sha256` ยังเป็น sampled XYZ float64 LE ก่อน height normalization ไม่ใช่ original file hash; `biomass_kg` legacy ยังหมายถึง AGB+BGB
- API ยังเรียก plot `process`; single-tree helper ไม่มี explicit units/datum และ qsm ยัง clip diameter 120 cm ใน historical path ต้องแก้ใน protocol ใหม่โดยรักษาหลักฐานเก่า
- M0 store ไม่ใช่ durable research archive/owner-bound report service; Docker workers=2 ยังไม่ทำให้ per-process semaphore เป็น deployment-wide quota
- `DBH_BIAS_NOTE` และ note propagation ของ allometric routes อื่นยังต้อง review ตาม scientific scope ไม่ใช่ส่วนที่แก้สูตรในรอบนี้
- ไม่มี production build, browser E2E, Docker build, new CI run, deploy/live smoke, full local ML suite, training หรือ accuracy benchmark ใหม่หลัง patch
- Frozen reports ไม่ถูก rerun/rewrite; `judge_demo_manifest.py check` มอง committed revisions ไม่ครอบคลุม uncommitted pipeline edits หลัง commit ต้องทำ evidence release ใหม่ตาม protocol ก่อนเผยแพร่

## เอกสารรับช่วง

- [CLAUDE.md](../../CLAUDE.md): entry point ล่าสุดและข้อจำกัดเครื่อง/การทำงาน
- [Handoff](../handoffs/2026-09-13-claude-continuation.md): สถานะจริง/ไฟล์/ความหมาย/known blockers และ prompt ให้ Claude
- [แผน implementation ต่อ](../superpowers/plans/2026-09-13-treeq-next-implementation.md): S1–S6, S3b biomass และ M5 research พร้อม acceptance criteria

งานถัดไปที่ควรเริ่มคือ S1 versioned request/report package; ไม่ได้เริ่ม implement v2 ใน checkpoint นี้
