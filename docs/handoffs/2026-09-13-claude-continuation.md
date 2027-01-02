# ส่งต่องานให้ Claude — 13 กันยายน 2026

เอกสารนี้บันทึกสถานะหลัง Codex ตรวจและแก้ M0, M1a และ M1b ใน working tree ตามคำสั่งผู้ใช้ให้ปรับโครงสร้างโดยยึดความถูกต้อง และเตรียมให้ Claude ทำต่อ **ไม่ใช่หลักฐานว่า rebuild ทั้งโปรเจกต์เสร็จหรือพร้อม production**

## 1. เริ่มงานจากตรงนี้

1. อ่าน [CLAUDE.md](../../CLAUDE.md) และเอกสารนี้ก่อน
2. อ่าน [แผนงานต่อแบบลงมือทำ](../superpowers/plans/2026-09-13-treeq-next-implementation.md) และ [architecture design](../superpowers/specs/2026-09-11-treeq-evidence-workbench-design.md)
3. อ่าน [PROJECT_SPEC.md](../PROJECT_SPEC.md) เพื่อเข้าใจระบบเดิม แต่ตรวจข้อมูลที่ขัดกับเอกสารล่าสุดจากโค้ดอีกครั้ง โดยเฉพาะ database, queue, deployment และ validation
4. รัน `git status --short` และอ่าน diff ของไฟล์ที่จะทำงานก่อนแก้ ห้าม reset, checkout ทับ หรือ clean working tree เพื่อเริ่มใหม่
5. เริ่ม **S1: RunRequest/RunReport contract + packaging** ในแผนต่อ ห้ามข้ามไปทำหน้าจอที่ต้องเดาหน่วย/datum หรือเปลี่ยนผล legacy ให้เป็น accepted

ฐาน commit ที่ตรวจคือ `6ae2e4816afe80071d1b60f032d1677facfacee6` งาน audit/patch/เอกสารรอบ 10–13 กันยายนยังไม่ commit, push หรือ deploy ณ checkpoint นี้ หาก HEAD เปลี่ยนหลังจากนี้ต้องตรวจ diff ใหม่ อย่าถือว่าหลักฐานเก่าครอบคลุมการเปลี่ยนแปลงใหม่โดยอัตโนมัติ

ผู้ใช้อนุญาตการปรับโครงสร้างและแก้โค้ดต่อใน repo แล้ว ไม่ต้องถามอนุมัติซ้ำสำหรับงาน reversible ในขอบเขตนี้ แต่คำสั่งนี้ไม่ได้สั่งให้ส่งข้อความหาผู้อื่น ซื้อบริการ หรือเปิดเผยข้อมูล/credentials

## 2. เป้าหมายผลิตภัณฑ์ที่ใช้ตัดสินงาน

TreeQ ควรเริ่มจาก **เครื่องมือวัดและจัดหลักฐานสำหรับ point cloud ของต้นไม้ที่แยกมาแล้วหนึ่งต้น** ผู้ใช้รู้ว่าไฟล์มาจากไหน ใช้หน่วยอะไร อ้างระดับพื้นจากอะไร วัด quantity ใดได้หรือไม่ได้ และดาวน์โหลดรายงานที่ตรวจสอบย้อนกลับได้

เส้นทางเป้าหมายคือ input ที่ระบุบริบท → geometry พร้อม QC → AGB เมื่อเข้า domain และมี inputs ครบ → carbon stock ตาม pool/assumptions ที่ประกาศ → report พร้อม lineage ห้ามให้หน้าตาสวยหรือ API ตอบ 200 เป็นเหตุผลในการยกระดับความน่าเชื่อถือของตัวเลข

ข้อจำกัดผู้ใช้: ทำคนเดียว ใช้ open data ไม่มี scanner/GPU หรือทรัพยากรสถาบัน ต้องประเมินค่าใช้จ่ายจริงก่อนเลือกบริการ เป้าหมายตีพิมพ์เป็นเป้าหมายการพัฒนา ยังไม่ใช่ผลสำเร็จที่พิสูจน์แล้ว

## 3. สถานะจริงแยกตามงาน

| ส่วน | สิ่งที่มี ณ checkpoint | สิ่งที่ยังไม่มี |
|---|---|---|
| M0 integrity | ปิด credential/redirect boundary, parser allocation guards, stale viewer responses, spatial allocation และ artifact expiry defects ที่พบ | process-tree quota, durable reports, owner-bound artifacts, browser E2E/production validation |
| M1a legacy transport | canonical Pydantic → generated JSON Schema/Zod, shared fixtures, live fetch/XHR runtime parsing, null/zero semantics | versioned input, scientific dependency graph, shared runtime Python package |
| M1b legacy reporting | deterministic LegacyAssessment, provisional/refused ต่อ quantity, primary totals null, UI แยก execution ออกจาก reporting readiness | accepted evidence, RunReport, original run identity หรือการตรวจหน่วย/datum ย้อนหลัง |
| ML/API ปัจจุบัน | CPU `tlsep`; API synchronous subprocess เรียก plot `process`; isolated-tree helper มีใน library | isolated protocol ใหม่ที่ API เรียกจริง, independent per-quantity gates |
| Allometric | Chave default, T-VER opt-in, catalogue density/assumptions และหลักฐานเปรียบเทียบ Cameroon เดิม | validation ของ BGB/carbon fraction/ไทย/full plot; domain/density policy สำหรับ v2 |
| Deployment | มี configuration/runtime เดิมและเว็บ Vercelตามประวัติโปรเจกต์ | รอบนี้ไม่ได้ตรวจ live, build container หรือ deploy patch |
| Research | historical/development evidence Demol, Cameroon, Wan และ independent PointNet comparison | independent final split สำหรับ protocol ใหม่ที่ freeze ก่อนพัฒนา/เลือกโมเดล |

ไม่มีเปอร์เซ็นต์ความคืบหน้า เพราะยังไม่ได้กำหนดและผ่าน acceptance criteria ทั้งระบบ

## 4. โค้ดที่แก้แล้วและเหตุผล

### M0 — ป้องกันข้อมูลผิดและทรัพยากรหลุดขอบเขต

- `apps/web/src/lib/api.ts`: session/bearer ใช้เฉพาะ trusted API origin ที่ configure ไว้; runtime demo endpoint ไม่ได้สิทธิ์ session; fetch ที่เกี่ยวข้องปฏิเสธ redirects
- `safe-return-path.ts`, auth callback และ login: return path จำกัดเส้นทางภายใน origin
- `ply-loader.ts`: ตรวจ bytes/header/count/layout ก่อน allocation; nonfinite/malformed values ไม่กลายเป็นจุดศูนย์; class ผิดรูปไม่กลายเป็น wood label
- `dashboard/viewer/page.tsx`: generation + AbortController ป้องกันผลไฟล์ A ทับไฟล์ B รวม file read, analysis, segmented download, reset, species และ unmount
- `canopy_height_model.py` และ ground datum ใน `single_tree.py`: finite/budget checks ก่อนสร้าง arrays ใหญ่ ไม่เปลี่ยน numerical method ของ inputs ที่ผ่านเกณฑ์เดิม
- `segmented_cloud_store.py`: persisted wall-clock expiry, atomic metadata publication, restart reconciliation และ Windows locked-file cleanup; store ยังเป็น transient TTL 30 นาที/cap 32 ไม่ใช่ archive

อ่านรายละเอียดและหลักฐานแต่ละ boundary ใน [M0 follow-up](../audits/2026-09-12-m0-implementation-report.md) อย่าลบ guards เหล่านี้ระหว่างแยก components หรือเพิ่ม v2

### M1a — contract ที่ API และ web ตรวจเหมือนกันในขอบเขตที่กำหนด

Canonical model อยู่ที่ `services/api/app/schemas/analyze.py` ชั่วคราว ไม่ต้องย้าย legacy เพื่อความสวยงาม `primitives.py` รวม safe JSON integer ที่รับ `1`/`1.0` แต่ไม่รับ bool/string หรือ nonintegral

`scripts/export_analysis_contract.py` สร้าง:

- `contracts/schema/legacy-analysis-v1.schema.json`
- `apps/web/src/lib/generated/legacy-analysis-v1.ts`

ห้ามแก้ไฟล์ generated ด้วยมือ Generator รองรับ JSON Schema subset ที่จำกัดและปฏิเสธ keyword ที่ไม่รู้ ไม่ใช่ compiler ทั่วไป Cross-field rules อยู่ใน Python และ `analysis-contract.ts` พร้อม shared fixture parity; schema เพียงอย่างเดียวไม่ได้ encode semantic rules ทั้งหมด

Transport ตรวจ finite numbers, safe integers, SHA-256 รูปแบบถูกต้อง, count relationships, ID uniqueness/disjointness, analysed/source fraction ตาม rounding ของ producer, exclusion stage/reason และ low ≤ high รักษา optional ML fields เช่น crown radius/species confidence ไม่ทำหาย Unknown fields ของ legacy ถูก ignore เพื่อ compatibility; assessment ใหม่เป็น strict object

API validate producer ก่อน publish artifact; invalid producer กลายเป็น safe 502 ทั้ง fetch และ demo XHR parse ก่อน render ไม่มี null → 0 ใน per-tree carbon/CO2 อีกแล้ว แต่ reported legacy totals ยังเป็นตัวเลขเดิม ไม่ได้พิสูจน์ว่าเป็นผลรวม/pool ที่ถูกต้อง

### M1b — อ่านผลเก่าโดยไม่เติมหลักฐานที่ไม่มี

Python schema/service: `app/schemas/legacy_assessment.py` และ `app/services/legacy_assessment.py` Browser mirror: `legacy-assessment.ts` Shared fixtures: `contracts/fixtures/legacy-assessment-v1.json`

`treeq.legacy-assessment.v1` ภายใต้ `legacy-reporting-policy.v1` มีเพียง DBH, height, carbon stock และ CO2 stock mass ตามขอบเขต adapter รายการนี้ **ไม่ใช่ reconstructed user request** หน่วยใน fields คือ output semantics ไม่ได้แปลว่าระบบตรวจหน่วยของไฟล์เก่าแล้ว

| กรณี | การอ่านผล |
|---|---|
| legacy producer status `ok` | execution `completed` |
| DBH/height เป็นบวก | provisional; protocol context เดิมไม่ครบ |
| DBH/height เป็นศูนย์ | null/refused; nonpositive measurement ไม่ใช้เป็นผลวัด |
| carbon/CO2 มีค่า ≥ 0 รวมศูนย์จริง | provisional; ไม่เปลี่ยนค่าที่รายงานไว้ |
| carbon/CO2 ขาด | null/refused; `NOT_REPORTED_IN_LEGACY` |
| ทุก legacy assessment รวม empty result | completeness `refused`, primary carbon/CO2 null ไม่มี accepted |

ค่าติดลบ/ผิดชนิดถูก legacy transport ปฏิเสธก่อนถึง adapter Geometry ที่ขาด mandatory field ก็ไม่ใช่ supported response ของ contract นี้ `refused` ของ adapter แปลว่าไม่ผ่าน reporting policy ไม่ใช่การค้นพบ ML failure ใหม่หรือข้อพิสูจน์ว่าค่าเดิมผิด

Legacy carbon ที่ยังมีค่าอาจเป็น provisional ได้แม้ DBH ของแถวถูก reporting policy ปฏิเสธ นี่คือการเก็บ archival value ไม่ใช่ permission ให้คำนวณ carbon ใหม่จาก geometry ที่ใช้ไม่ได้ และไม่ใช่ dependency propagation ของ RunReport

API ทิ้ง assessment ที่ ML producer ส่งมาและสร้างเองจาก validated legacy response จากนั้น model ตรวจ embedded assessment อีกชั้น Web เปรียบเทียบ assessment ที่ส่งมากับ local deterministic adapter จึงปลอม status/value ให้ดีขึ้นผ่าน embedded object ไม่ได้

UI ใช้ `legacy-assessment-notice.tsx`, view model, result rail และ tree table แสดงผลหลัก “ยังรายงานไม่ได้” พร้อมค่ารายงานเดิม “ชั่วคราว” ไม่พูดว่า API ล้มเหลวเพียงเพราะ scientific completeness refused จุดที่ใช้วิเคราะห์/source count แสดงเท่าที่มีหลักฐานเท่านั้น

### แก้ข้อความ allometric ปัจจุบัน

`CARBON_VALIDATION_NOTE` ใน `allometric.py` ยอมรับว่ามี harvested AGB comparison จาก Cameroon แล้ว และจำกัด scope ว่าเป็น isolated leaf-stripped trees ไม่ครอบคลุม full plot, segmentation, ไทย, BGB หรือ carbon fraction Density bands เป็น sensitivity ไม่ใช่ 95% CI

รอบนี้แก้ note/comments/docstrings ไม่เปลี่ยนสูตร ค่าคงที่ numerical หรือ calibration ผู้ implement ตรวจ AST ของส่วนคำนวณเทียบ HEAD แล้วเหมือนเดิม Frozen reports ยังคงข้อความและ bytes ของเดิม ต้องออก evidence release ใหม่หลัง commit pipeline changes ก่อนเผยแพร่เป็นผลรุ่นใหม่

## 5. ผลตรวจที่ได้จริง

ดูรายการคำสั่งเต็มใน [M1 implementation report](../audits/2026-09-13-m1-implementation-report.md) และ test commands ในแผนต่อ ตัวเลขต่อไปนี้มี scope ซ้อนกัน **ห้ามบวกเป็น test count ทั้งโปรเจกต์**

| การตรวจ | ผล | ขอบเขต/ข้อจำกัด |
|---|---|---|
| Web integrated M1a/b + affected M0 consumers, 13 ก.ย. 10:07:38 ไทย | 202 passed / 15 files, 4.05 s | Vitest fixtures, SSR และ mocked hook/I/O; ไม่ใช่ Chrome E2E |
| `tsc --noEmit` และ `npm run lint` หลังรอบนั้น | ผ่าน; ESLint ไม่มี warnings/errors | ไม่ใช่ `next build`; Vite แจ้ง CJS API deprecation ระหว่าง tests |
| API integrated focused suite | 156 passed, 0.73 s | HTTP tests mock ML subprocess ไม่ได้วัดต้นไม้จริง |
| API `mypy app` | ผ่าน 27 source files | static typing ของ API |
| exporter `--check` และ exporter tests | stale `[]`; 9 passed, 0.11 s | generated schema ตรง canonical model |
| Ruff ของ API contract/adapter/upload/tests/exporter | ผ่าน | รายการไฟล์เฉพาะในรายงาน |
| ML allometric/note targeted tests | ผู้ implement รายงาน 29 passed, 0.06 s | root อ่าน diff/review; ไม่ได้รัน full suite ซ้ำ |
| M0 spatial tests ก่อนหน้า | ผู้ implement รายงาน 59 passed | tiny allocation/refusal cases ไม่ใช่ full-pipeline accuracy |

ช่วง integration เคยพบ lifecycle tests ใช้ metadata mock ที่ไม่มี `n_input_points`; แก้ให้ใช้ shared valid fixture ผ่าน generated schema แล้ว 6 lifecycle cases ผ่าน ไม่ใส่ fallback ใน product เพื่อซ่อน mandatory input ที่ขาด

ยังไม่ได้ทำหลัง patch: production build, browser E2E, Docker build, live API+web smoke, GitHub Actions บน diff นี้, full local ML suite, training หรือ scientific benchmark ใหม่ จึงห้ามนำผล CI/accuracy เก่ามารับรอง revision นี้โดยไม่อธิบาย scope

## 6. จุดเสี่ยงที่งานต่อจำเป็นต้องจัดการ

| จุดจริงในโค้ด | ผลต่อการออกแบบต่อ |
|---|---|
| `pipeline_runner.py` เรียก `pipeline.main process` เสมอ, timeout default 600 s | การมี single_tree.py ไม่เท่ากับมี isolated-tree product; เพิ่ม dispatch ใหม่ที่ตรวจ request/report identity |
| `measure_single_tree` ไม่มี units/datum/convention input | ห้ามติดชื่อ protocol ใหม่ให้ helper เดิมโดยไม่เปลี่ยน orchestration |
| helper ประเมิน datum เอง, ใช้ wood height, gate DBH/H ร่วม และคำนวณ carbon ทันที | แยก quantities, datum source, observed extent/total height และ dependencies ก่อนเปิด AGB |
| `qsm.measure_dbh` clip diameter เป็น 0–120 cm | ต้องคืน un-clipped candidate/diagnostic ในเส้นทางใหม่; ห้ามรายงาน clipped 120 ว่าเป็นค่าที่วัดได้ |
| `field_eval.load_point_cloud_with_source_count` อ่านเต็มก่อน sampling, seed 0, ไม่คืน sampled indices/labels/CRS | ทำ reader ใหม่สำหรับ protocol ใหม่ ไม่เปลี่ยน historical evaluator พร้อมกัน |
| legacy `input_sha256` = sampled XYZ float64 little-endian ก่อน height normalization | ต้องแยก original bytes digest/analysed points digest/transform lineage ใน v2 |
| `biomass_kg` legacy = AGB+BGB | ห้าม map เป็น AGB; v2 ระบุ pool, route และ assumptions ชัดเจน |
| `DBH_BIAS_NOTE` เดิมยังมีข้อความต้อง review; T-VER/volume note propagation ต่างจาก Chave | ตรวจ claims ของทุก route ก่อนเปิด v2 biomass ไม่แก้ frozen text ย้อนหลัง |
| Docker รัน Uvicorn 2 workers; in-process admission ไม่รวมทุก worker | อย่าบอก concurrency รวมเป็น 1 จน runtime/config ถูกต้องและทดสอบจริง |
| artifact store มี expiry/cap แต่ไม่มี durable ownership model | ไม่ใช้เป็น research archive/idempotency store หรืออ้าง multi-user isolation ครบ |
| `judge_demo_manifest.py check` ตรวจ committed revisions ไม่เห็น uncommitted pipeline edits | การผ่านวันนี้ไม่รับรอง demo ตรง working tree; หลัง commit ต้องทำ evidence release ตาม protocol |

## 7. หลักฐานวิทยาศาสตร์ที่ต้องอ้างอย่างระมัดระวัง

แหล่งตัวเลขคือ committed artifacts เดิม ไม่ใช่ fixture ของ contract หรือข้อความในหน้าเว็บ เอกสารชุดนี้ไม่ได้สร้างผลวัดใหม่ หากจะเผยแพร่ตัวเลขให้เปิด artifact และตรวจ denominator/protocol ทุกครั้ง

- [Demol result](../evidence/demol_65/result.json): isolated-tree geometry; มีประวัติ calibration บน cohort จึงไม่ใช่ untouched independent final test ของ protocol ใหม่ และไม่ใช่ carbon validation
- [Cameroon result](../evidence/cameroon_61/result.json) และ [evidence chain](../ml/CAMEROON_EVIDENCE_CHAIN.md): 61 cohort, 60 measurable, geometry gate รับ 27/ปฏิเสธ 33 ใน 60; DBH MAE 1.369868 cm เป็น accepted 27 เท่านั้น ต้องรายงาน coverage/refusals ประกอบ ผล cloud-route AGB อีกชุดใช้ denominator 60 ไม่ใช่ 27
- Chave field-geometry AGB median APE 13.999223% และ T-VER 20.850468% เป็น historical Cameroon comparison ไม่ใช่ full-pipeline tropical/Thai validation หรือการตรวจ BGB/chemical carbon
- [PointNet independent result](../evidence/pointnet_independent_eval/result.json): verdict `FAIL_METRICS` ยังห้าม promote; Wan held-out ถูกใช้เลือก epoch ด้วยจึงห้ามเรียก untouched test
- ค่า fit quality เป็น diagnostic ของการ fit ไม่ใช่ probability ว่าต้นนี้วัดถูก และ density/method sensitivity ไม่ใช่ confidence interval รวม
- การเทียบ volume × density กับ Chave ที่ใช้ inputs ร่วมกันไม่ใช่ independent validation; pool ของไม้กับ whole-tree AGB ก็ต้องแยก

เอกสาร design อ้างแหล่ง primary ของ Chave/TGO/IPCC และ dataset research ไว้แล้ว หากรายละเอียด paper/license/version มีผลกับงานใหม่ต้องเปิด primary source ตรวจอีกครั้ง สถานะ “พบ dataset” ไม่เท่ากับ “downloaded/licensed/independent/เหมาะกับ target”

## 8. กติกาต่อรอบการพัฒนา

เลือก slice เดียวที่มี producer/consumer และ acceptance criteria ชัดเจน → เพิ่ม focused failing case สำหรับ defect/semantic behavior → implement → ตรวจเฉพาะที่เกี่ยวข้อง → review → อัปเดต ledger ว่าอะไรผ่านจริง หลีกเลี่ยงเพิ่ม layers/queue/database ก่อนมีผู้ใช้และเหตุผลวัดได้

ห้ามรัน full local ML suite เพราะมีประวัติ scratch 93 GB และเวลารันยาว ใช้ tests เล็กที่เกี่ยวข้องในเครื่องนี้ งาน full benchmark/training ให้ runtime ที่เหมาะสมพร้อมงบและ resource cap ห้ามเปลี่ยน defaults/calibration เพื่อให้ evidence เดิมดูดี

Python ที่เพิ่มใหม่ใช้ ASCII source lines; Thai ใช้ใน Markdown/UI ได้ ดู policy ใน CLAUDE.md ห้ามพิมพ์ secrets หรืออ่าน env ทั้งไฟล์เพื่อทำเอกสาร เมื่อ Python sandbox เข้าถึง base interpreter ไม่ได้ให้รายงาน/ใช้ approval ตามระบบ ไม่ติดตั้ง environment ใหม่ทั้งชุดโดยไม่จำเป็น

## 9. Prompt พร้อมส่งให้ Claude

> ทำงานต่อใน D:\Project_Carbon อ่าน CLAUDE.md, docs/handoffs/2026-09-13-claude-continuation.md และ docs/superpowers/plans/2026-09-13-treeq-next-implementation.md ก่อนแก้ไฟล์ ตรวจ git status/diff และเก็บงานที่ยังไม่ commit ทั้งหมด เริ่ม S1 ของแผน: versioned RunRequest/RunReport package ที่ติดตั้งใช้ได้จริง พร้อม strict semantic rules, generated browser contracts และ shared fixtures อย่าแก้ legacy reports/สูตร/calibration หรือ promote PointNet++ อธิบายสิ่งที่ทำจริง/ผลทดสอบ/ข้อจำกัดเป็นภาษาไทย ห้าม full local ML suite และอย่าสรุปว่า v2 หรือ production เสร็จจาก contract tests เมื่อ S1 ผ่าน acceptance criteria แล้วทำ S2 ตามลำดับและอัปเดตเอกสารส่งต่อเป็นฉบับใหม่

เอกสารนี้เป็น checkpoint ให้เริ่มต่อ ไม่ใช่คำสั่งให้รันทุก milestone พร้อมกัน ถ้ามีสิ่งเปลี่ยนจากสถานะนี้ให้ทำ follow-up ใหม่พร้อมระบุหลักฐาน ห้ามแก้ประวัติรายงานเก่าให้เหมือนผลใหม่
