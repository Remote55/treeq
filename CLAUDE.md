# TreeQ Carbon Platform — Working Memory

> โหลดเข้า context อัตโนมัติทุกครั้งที่เปิด project นี้
> เดิมชื่อ **CarbonScan AI** — ชื่อเก่ายังอยู่ในเอกสาร historical และใน GitHub repo slug

## Checkpoint ล่าสุด — 2 มกราคม 2027

อ่าน [ผลตรวจทั้งโปรเจกต์](docs/audits/2027-01-02-full-review.md) ก่อน มีข้อที่แก้ความเข้าใจของ checkpoint ด้านล่าง: mypy กับ ruff ไม่ผ่านตามคำสั่งของ CI, Run v2 วัด DBH แย่กว่าของเดิมและไม่รับไฟล์จริง, `measure_dbh` รายงานวงกลมที่ลากจาก 8 จุดได้ และไฟล์ต้นเดี่ยวที่ส่งเข้า API ไม่ได้ผลกลับมา งานค้างยังไม่ commit

## เริ่มต่อจาก Codex — checkpoint 7 ตุลาคม 2026

ผู้ใช้สั่งให้ปรับโครงสร้างโดยยึดความถูกต้องและเตรียมเอกสารให้ Claude ทำต่อ งาน repo ที่ reversible ในขอบเขตนี้ได้รับอนุญาตแล้ว ให้ลงมือทำต่อและตรวจผล ไม่หยุดเพียงเสนอแผนหรือถามอนุมัติซ้ำ

**อ่านตามลำดับก่อนแก้โค้ด:**

1. [สถานะส่งต่อล่าสุดและงาน S5 ที่ลงมือได้](docs/handoffs/2026-10-07-claude-continuation.md), [runtime follow-up ล่าสุด](docs/audits/2026-10-07-s5-runtime-follow-up.md) และ [hashes ปัจจุบัน](docs/audits/2026-10-07-s5-runtime-follow-up.json)
2. [ผล implementation/test/review S3 และ API/web fixes](docs/audits/2026-10-07-s3-implementation-report.md), [checkpoint hashes](docs/audits/2026-10-07-s3-verification.json) และ [S3 ledger](docs/audits/2026-10-05-s3-ledger.md)
3. [Run v2 contract](contracts/RUN_V2.md), [bounded reader policy](docs/ml/POINT_CLOUD_INPUT_V2.md) และ [isolated geometry criteria](docs/ml/ISOLATED_TREE_PROTOCOL_V1.md)
4. [แผนลงมือทำ S1–S6 และ M5](docs/superpowers/plans/2026-09-13-treeq-next-implementation.md) + [Architecture / scientific reporting policy](docs/superpowers/specs/2026-09-11-treeq-evidence-workbench-design.md)
5. [PROJECT_SPEC.md](docs/PROJECT_SPEC.md) สำหรับภาพระบบเดิม — บางส่วนเก่ากว่าสถานะนี้ โดยเฉพาะ database/queue/deployment; ตรวจโค้ดก่อนเชื่อข้อความที่ขัดกัน

**งานถัดไป: ปิด S5 browser file/response/export verification** อ่าน [runtime follow-up](docs/audits/2026-10-07-s5-runtime-follow-up.md) ก่อน **S1–S5 มี implementation จริงแล้ว**; ไม่สร้าง contract/reader/CLI/API/UI ซ้ำ. เพิ่ม real FastAPI multipart tests ปิด review gap แล้ว: API full suite **251 passed**, focused ก่อน temporary-path fix **47 passed**; web **496 passed/39 files** และ production build หลังแก้ mobile navigation ผ่าน. แก้ temporary-root/staging failure ที่ทำ slot/scratch leak พร้อม RED→GREEN และ cancellation cleanup test; Ruff ทั้ง API และ mypy30ผ่าน. Local synthetic HTTP→API→ML CLI คืน bound bundle จริง และ TypeScript validator รับคำตอบนั้น/ปฏิเสธ altered snapshot; เป็น software integration evidence ไม่ใช่ field accuracy. Chrome ยืนยัน handoff scrub, API-missing disabled, missing-file error และ form layout ที่ 320/390/640px แล้ว แต่ file selection/upload/refusal rendering/JSON export ผ่าน Chrome ยังไม่ตรวจเพราะ extension ขาด Allow access to file URLs. ขอ explicit permission แล้ว ยังไม่มีคำตอบและยังไม่เปลี่ยนสิทธิ์; ห้าม bypass หรืออ้างว่าปิด S5 แล้ว. ดู [fixture](docs/audits/fixtures/2026-10-07-s5-synthetic-cylinder.ply) และ [actual local RunBundle](docs/audits/2026-10-07-s5-local-synthetic-run-bundle.json). API opt-in/demo-token gated, คืน bundle inline แล้วลบ staging; ไม่มี durable user-owned retrieval/capacity evidence (S6). Geometry provisional, total height refused, biomass/density/carbon unsupported/null; ห้าม fake accepted biological totals

ฐาน HEAD คือ `6ae2e4816afe80071d1b60f032d1677facfacee6` มีงานหลายส่วนใน working tree **ยังไม่ commit/push/deploy** เริ่มด้วย `git status --short` และอ่าน diff; ห้าม reset/clean/checkout ทับงานเพื่อเริ่มใหม่ ถ้าสถานะเปลี่ยนให้ประเมินหลักฐานใหม่

GitHub ที่ตรวจ 7 ต.ค. main อยู่ที่ `a7808f1816fd513e4355abe8374118a86b889864`, ไม่มี open PR; cleanup เดิม merge แล้ว แต่ original checkout ยังไม่ได้ integrate main ทั้งหมด Remote Claude branch `claude/kind-noether-syenrm` ที่ `165b80482aa4ca6d05bbefe1f6a64a91971afbfe` diverged ahead5/behind7 เป็น alternate unwired S1 จาก13ก.ย. อ่านและ compare แล้ว ไม่ merge incompatible schemas ต้อง preserve งานทั้งสองฝั่งและตรวจ CI ของ final revision ใหม่ ก่อน publish ดู [รายงาน cleanup](docs/audits/2026-09-21-github-cleanup.md)

ผล checkpoint S3 ก่อน follow-up S4/S5: contract/exporters ใน API89 tests, installed ML wheel80 tests, tiny ML reader/S3/legacy geometry106 tests (รวม S3alone17); web476 tests/38files, APIfocused171 tests/9files และ mypy27 sourcefilesผ่าน TypeScript/lint/Ruff/drift checks ผ่าน ช่วงนั้นยังไม่รัน production build/browser ใหม่; ผลใหม่อ่าน runtime follow-up ข้างต้น Counts overlap ห้ามบวกเป็นยอดทั้งโปรเจกต์ ยังไม่รัน Docker/remote CI ใหม่/full ML/train/cohort และไม่มี capacity/accuracy claim ใหม่

## Project

ประเมินชีวมวล คาร์บอน และ CO₂e ของต้นไม้จาก 3D point cloud (`.ply` / `.las` / `.laz`)
เป้าหมายคือ provenance ที่ตรวจสอบย้อนกลับได้ ปัจจุบัน legacy ยังไม่บันทึก units/datum/protocol ครบทุก field จึงต้องแสดงค่าที่รายงานไว้เป็น provisional

**ผลลัพธ์ไม่ใช่คาร์บอนเครดิตที่ผ่านการรับรอง** — เป็นค่าประมาณที่บอกที่มาได้

## บริบทผู้ใช้ (บันทึกเดิม 23 ส.ค. 2569)

- **NSC 2026 ไม่ผ่าน** — ไม่ใช่กรอบการทำงานอีกต่อไป
- **ทำคนเดียว** ไม่มีอาจารย์ ไม่มีสถาบัน ไม่มี TLS scanner ไม่มี GPU
- ใช้ได้แต่ **open data** เท่านั้น
- เป้าหมายใหม่: **ถูกวิทยาศาสตร์ + ตีพิมพ์ได้ + ใช้งานได้จริง**

## Tech Stack (เฉพาะที่ใช้จริง)

- **Web:** Next.js 14 + TypeScript + Tailwind + Three.js — deploy บน Vercel
- **API:** FastAPI synchronous · **ไม่มี database layer** (ถอดออกแล้ว ดู `docs/DATABASE_TEARDOWN.md`)
- **ML:** numpy + scipy + scikit-image + laspy · **ไม่มี GPU ไม่มี torch ในเส้นทาง production**
- **Auth/Storage:** Supabase

## Key Architecture Decisions

1. **รับ point cloud จากเครื่องสแกนเท่านั้น** — เส้นทางถ่ายภาพด้วยมือถือและแอป Flutter
   ถูกลบทิ้ง 9 ส.ค. 2569 ([ADR 0007](docs/decisions/0007-drop-the-photo-path.md))
   gate ไม่เคยผ่านเพราะไม่เคยรัน และเรื่อง scale ไม่เคยถูกแก้
2. **`tlsep` เป็น wood/leaf backend ที่ใช้จริง** — PointNet++ เป็น Experimental และถูก
   evidence gate บล็อกอยู่ (verdict `FAIL_METRICS`)
3. **Chave 2014 เป็นสมการหลัก** — T-VER เป็น opt-in และยังไม่เปลี่ยนค่า default
4. **Open-source ทั้งหมด** และข้อมูล validation ต้องเป็น open data
5. **ขอบเขตพัฒนาต่อ: isolated-tree evidence workbench** — API ปัจจุบันยังเรียก plot `pipeline.main process`; การมี `single_tree.py` ไม่ได้แปลว่า isolated API เชื่อมแล้ว
6. **ไม่รื้อเทคโนโลยีที่ใช้ได้เพื่อความสวยงาม** — เก็บ Next/FastAPI/CPU tlsep และ historical wrappers; สร้าง protocol ใหม่ขนานกับ legacy โดยมี contract/version ชัดเจน ไม่ฟื้น queue/database/GPU โดยไม่มีงานจริงรองรับ

## สิ่งที่แก้จริงใน working tree (10–13 ก.ย. 2026)

- **M0:** credential/redirect boundary, bounded browser PLY parser, stale async viewer results, CHM/ground allocation guards, persisted segmented artifact expiry/restart cleanup
- **M1a:** canonical legacy Pydantic → generated JSON Schema/Zod, shared fixtures, API/fetch/XHR runtime validation, null ไม่กลายเป็นศูนย์, count/hash/ID semantics
- **M1b:** deterministic `LegacyAssessment`; execution completed อยู่ร่วมกับ completeness refused ได้ เพราะยังไม่มีหลักฐานพอเป็นผลหลัก ค่าที่รายงานไว้เป็น provisional; primary carbon/CO2 null; ไม่มี accepted ใน policy นี้
- แก้ current allometric scope note ให้ยอมรับ Cameroon harvested AGB comparison และบอกสิ่งที่ยังไม่ validate; ไม่เปลี่ยน numerical formulas/calibration และไม่แก้ frozen reports

ผลตรวจล่าสุด: web **202 tests/15 files ผ่าน**, TypeScript/lint ผ่าน; API focused **156 tests ผ่าน**, mypy 27 files ผ่าน; exporter **9 tests ผ่าน** และ generated drift check ผ่าน ดูคำสั่ง/scope/ข้อจำกัดใน [M1 implementation report](docs/audits/2026-09-13-m1-implementation-report.md) ตัวเลขแต่ละชุด overlap ห้ามบวกเป็นยอด tests ทั้งโปรเจกต์

**ณ checkpoint 13 ก.ย. ยังไม่มี:** RunRequest/RunReport v2 และส่วนต่อไปนี้ ปัจจุบันมี S1–S4 contract/reader/geometry/CLI/API และ S5 UI แล้วตาม follow-up ข้างต้น; owner-bound durable reports, reviewed biomass policy, measured pilot resource policy และ independent final evaluation ยังไม่มี Contract dependency validation ไม่ใช่การรัน scientific derivations จริง ยังไม่ใช่ production-ready

## กติกาที่สำคัญที่สุดของโปรเจกต์นี้

> **ตัวเลขทุกตัวที่เผยแพร่ ต้อง re-derive ได้จาก artefact ที่ commit ไว้**

- `sync_truth.py --check` ผูกเอกสารเข้ากับ manifest — เอกสาร drift จากหลักฐานไม่ได้
- `judge_demo_manifest.py check` เปรียบเทียบ committed revisions; **ไม่เห็น uncommitted pipeline edits** ผลผ่านจึงไม่รับรอง working tree หลัง commit pipeline changes ต้องสร้าง evidence release ใหม่ตาม protocol และเก็บรายงานเดิม
- evidence gate ใน `provenance.py` เป็น fail-closed
- **ผลลัพธ์ที่ออกมาแย่ก็ commit** — `pointnet_independent_eval/result.json` commit ไว้ทั้งที่เป็น `FAIL_METRICS`
- **ห้าม recalibrate บน cohort ที่ใช้วัดผล** — เป็น defect เดียวกับที่ PointNet++ ถูกบล็อก
- แยก software correctness, protocol applicability และ empirical accuracy ห้ามใช้ test ผ่าน/hash ตรง/fit quality สูงเป็น accuracy claim
- Legacy `input_sha256` คือ analysed XYZ little-endian float64 **ก่อน height normalization** ไม่ใช่ original file bytes; `biomass_kg` เดิมคือ AGB+BGB ไม่ใช่ AGB
- ห้ามเติม units/datum/CRS/run identity/registry provenance ย้อนหลังให้ historical reports Missing คือ unknown ไม่ใช่ศูนย์หรือค่า default ที่ verified
- ดูค่าจาก artifact ก่อนเผยแพร่ ข้อความที่แก้ปัจจุบันไม่สร้างผล validation ใหม่ และ CI เก่าไม่รับรอง uncommitted diff

## Validation ที่มีอยู่

| cohort | n | ครอบคลุม |
|---|---:|---|
| Demol 2021 (เบลเยียม เขตอบอุ่น) | 65 | isolated geometry; มี calibration บน cohort ไม่ใช่ untouched final test |
| Momo Takoudjou 2018 (แคเมอรูน เขตร้อน) | 61 | isolated leaf-stripped geometry + harvested AGB comparison |

DBH MAE **1.369868 ซม.** เป็นผลเฉพาะ **27 ต้นที่ผ่าน gate** จาก 60 measurable ใน cohort 61 ต้องรายงาน coverage/refusals ประกอบ ไม่อ้างแทนทั้ง cohort · รายละเอียดใน
[`docs/ml/CAMEROON_EVIDENCE_CHAIN.md`](docs/ml/CAMEROON_EVIDENCE_CHAIN.md)

หลักฐานข้างต้นไม่ validate full plot stages 1–5, performance ในไทย, BGB หรือ carbon fraction; ขั้น 7 species classifier ยังเป็น Stub Dataset ที่ใช้พัฒนา/เลือก thresholds แล้วไม่เป็น independent final set ของ protocol ใหม่ Density/method ranges ไม่ใช่ 95% confidence intervals

Known next blockers: `qsm.measure_dbh` clip ค่าที่ 120 cm; single-tree helper ประเมิน datum เอง/ใช้ wood height/gate D-H ร่วม; loader อ่านเต็มก่อน sampling และทิ้ง labels/CRS; Docker 2 workers ไม่ได้มี quota รวม; transient store ไม่ใช่ durable archive ดูรายละเอียดและวิธีแก้ในแผนก่อนแตะส่วนเหล่านี้

## ⚠️ ข้อจำกัดของเครื่องผู้ใช้

**โน้ตบุ๊ก Acer Predator PHN16-71 ค้างตายสนิท 19 ครั้ง** (15 ครั้งใน 3 วัน 21-23 ส.ค.)
ไม่มี bugcheck ไม่มี dump ไม่มี WHEA

**บันทึกการตรวจ 23 ส.ค.: ไฟ AC หลุดเข้าหลุดออก + แบตเสื่อม 72% ที่ 53 cycles**
Event 105 บันทึก AC หลุด/กลับ 4 ครั้งใน 10 วินาที (20:00:01-20:00:11) แล้วเครื่องตาย 20:13:03
Memory Diagnostic 23 ส.ค. 13:24 รายงาน no errors — รายละเอียดใน memory `machine-freeze-root-cause` เป็นผลตรวจในอดีต รอบนี้ไม่ได้ตรวจ hardware ใหม่ จึงไม่สรุปว่าแก้ปัญหาเครื่องแล้วหรือระบุสาเหตุใหม่จากการเดา

- **ห้ามรัน full test suite บนเครื่องนี้** (`pytest tests/` ชุดเต็มใช้ ~29 นาที และเคยทิ้ง
  scratch ไว้ 93 GB จนเครื่องอืด) — ให้ GitHub Actions รับไป
- รันเฉพาะไฟล์ที่เกี่ยวข้องได้ (1–2 นาที) และบอกล่วงหน้าเสมอถ้าจะรันอะไรหนัก
- คู่มือแก้ปัญหา: artifact "Predator Freeze Triage"

## Glossary

| Term | Meaning |
|---|---|
| **DBH** | Diameter at Breast Height — เส้นผ่านศูนย์กลางลำต้นที่ 1.3 ม. |
| **QSM** | Quantitative Structure Model — โมเดลทรงกระบอกคำนวณปริมาตรไม้ |
| **CHM** | Canopy Height Model |
| **TLS** | Terrestrial Laser Scanning |
| **TGO / อบก.** | องค์การบริหารจัดการก๊าซเรือนกระจก |
| **T-VER** | โครงการลดก๊าซเรือนกระจกภาคสมัครใจของไทย · `T-VER-S-TOOL-01-01` คือคู่มือคำนวณคาร์บอนต้นไม้ |
| **Allometric** | สมการแปลง dimension ของต้นไม้ → biomass |
| **Chave 2014** | สมการ pantropical ที่ใช้เป็นเส้นทางหลัก |
| **ITD** | Individual Tree Detection |

## Preferences

- **ตอบเป็นภาษาไทย** (technical terms ใช้ EN ได้)
- **ความถูกต้องมาก่อนความน่าประทับใจ** — กรอบ "ทำให้กรรมการว้าว" เลิกใช้แล้ว
- ตัวเลขที่พูดต้องมาจากการวัด ไม่ใช่ความจำ — **รันแล้วดู อย่าอ่านแล้วเดา**
- commit message บอกว่า *อะไรผิด* ไม่ใช่ *เพิ่มอะไร*
- **ไม่มี non-ASCII ใน Python source** (console เป็น cp874 — UnicodeEncodeError ทำให้ process ตาย)
  เอกสาร markdown เป็นภาษาไทยได้ตามปกติ
- ห้ามทับ original audit/experiment reports สร้าง follow-up ใหม่เสมอ เมื่อจบรอบให้บันทึกสิ่งที่ทำจริง/ผลตรวจ/งานค้าง แล้วอัปเดต entry point นี้ให้ชี้ checkpoint ล่าสุด
- อนุญาต Chrome สำหรับการตรวจ แต่ต้องรายงานตามที่เปิด/ทดสอบจริง ไม่อ้าง browser verification จาก unit/SSR tests
