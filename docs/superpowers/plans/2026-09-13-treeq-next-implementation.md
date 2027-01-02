# TreeQ — แผนโครงสร้างและการพัฒนาต่อจาก checkpoint 13 กันยายน 2026

**สถานะ: แผนงาน ยังไม่ implement S1–S6** เอกสารนี้ต่อจาก M0/M1a/M1b ที่แก้ใน working tree แล้ว อ่าน [handoff](../../handoffs/2026-09-13-claude-continuation.md) เพื่อแยกสิ่งที่มีจริงออกจากสิ่งที่จะสร้าง และใช้ [architecture design](../specs/2026-09-11-treeq-evidence-workbench-design.md) เป็นรายละเอียดเชิงนโยบาย หากเสนอแก้ design ให้บันทึกเหตุผลและผลกระทบก่อน ไม่เปลี่ยนคำจำกัดความอย่างเงียบ ๆ

## 1. ผลส่งมอบที่ต้องการ

ผู้ใช้เปิด point cloud ของต้นเดียว ระบุหน่วย/แกน/ระดับพื้นและบริบทที่ทราบ ระบบแสดงข้อมูลที่ยังขาด ก่อนรันสามารถรู้ได้ว่า quantity ใดอยู่ในขอบเขต รองรับการปฏิเสธบาง quantity โดยยังคงผลที่ใช้ได้ รายงานบอก method, assumptions, diagnostics, input identity และสิ่งที่ตรวจไม่ได้ สามารถ export JSON โดยไม่ต้องมี database/queue ใหม่ในรอบแรก

ลำดับคุณค่าคือ **วัดถูกตามนิยาม → ตรวจย้อนกลับได้ → ปฏิเสธอย่างมีเหตุผล → ใช้งานเข้าใจง่าย → วัดประสิทธิภาพ → ขยายการรองรับ** ห้ามใช้จำนวน features หรือหน้าจอที่มี carbon ตัวเลขใหญ่เป็นเกณฑ์เสร็จ

### เก็บอะไร และปรับโครงสร้างอะไร

| เก็บใช้ | เหตุผล | ส่วนที่จะเปลี่ยน |
|---|---|---|
| Next.js/TypeScript/Tailwind/Three.js | UI/viewer ใช้ได้และมี tests | แยก viewer state, protocol form, report rendering ออกจาก page เมื่อเชื่อม v2 |
| FastAPI + subprocess CPU | เส้นแบ่ง runtime ชัด ไม่ต้อง import ML เข้า web service | versioned request/report dispatch, service errors และ request ownership |
| numpy/scipy/tlsep primitives | baseline จริงและไม่มี GPU dependency ใน production path | isolated protocol ที่บันทึก datum/units และแยก per-quantity gates |
| legacy endpoint/LegacyAssessment | เปิด frozen/history ได้โดยไม่แก้หลักฐาน | ไม่เพิ่ม scientific features ใหม่เข้า legacy DTO |
| committed evidence/results | อ้างอิงและตรวจซ้ำได้ | evidence release ใหม่เมื่อ protocol เปลี่ยน ไม่ overwrite |
| species catalogue + primary references | แยกค่าที่มีที่มาจากค่าประมาณได้ | versioned density/domain registry; ไม่ถือชื่อชนิดว่าตรวจ density แล้ว |

ยังไม่สร้าง marketplace, certification, mobile photogrammetry, species training, GPU service หรือ distributed job queue ในแผนนี้ การใช้งานที่ต้องใช้สิ่งเหล่านี้ต้องมี requirements และหลักฐานใหม่ก่อน

## 2. โครงสร้างเป้าหมาย

ทุก path ที่ระบุ **NEW** ด้านล่างเป็นข้อเสนอ ยังไม่มีใน checkpoint อย่าอ้างว่ารันได้จนผ่าน slice ที่เกี่ยวข้อง

```text
contracts/
  python/                         NEW: installable package, only Pydantic
    pyproject.toml
    treeq_contracts/
      __init__.py
      request.py                  RunRequest and declared input context
      report.py                   RunReport and quantity results
      semantics.py                dependency/completeness/identity rules
  schema/
    legacy-analysis-v1.schema.json EXISTING, generated
    run-request-v2.schema.json     NEW, generated
    run-report-v2.schema.json      NEW, generated
  fixtures/
    legacy-*.json                 EXISTING, synthetic parity fixtures
    run-*.json                    NEW, synthetic parity fixtures

services/ml/pipeline/
  io/point_cloud.py               NEW: bounded reader + exact lineage
  protocols/isolated_tree.py      NEW: orchestration under declared protocol
  main.py                        EXISTING: add explicit new CLI subcommand
  single_tree.py / qsm.py         EXISTING: retain historical wrappers
  allometric.py                  EXISTING: no silent changes to old routes

services/api/app/
  api/v1/upload.py                EXISTING: preserve legacy consumer
  api/v2/analysis.py              NEW: versioned analysis request
  services/pipeline_runner.py     EXISTING: explicit dispatch, output binding
  schemas/legacy_assessment.py    EXISTING: archival reporting policy only

apps/web/src/
  lib/generated/                 existing legacy + NEW v2 schema outputs
  lib/run-contract.ts             NEW: v2 runtime/semantic validation
  lib/run-api.ts                  NEW: typed transport adapter
  components/viewer/              input context form and quantity results
  app/(dashboard)/dashboard/viewer/page.tsx
```

ไม่เพิ่ม shared package สำหรับ UI ทั้ง monorepo หรือ repository abstraction ที่ยังไม่มีสอง consumers จริง Shared Python package มีเหตุผลเพราะ API และ ML ต้องรับ/ส่ง protocol เดียวกัน และ browser consume schema ที่ generate จากมัน

### เส้นทางข้อมูลเป้าหมาย

```mermaid
flowchart LR
    U[File + declared context] --> A[API validates request and admits work]
    A --> R[Bounded reader + units transform + hashes]
    R --> P[Isolated protocol: datum + segmentation]
    P --> D[DBH evaluation]
    P --> H[Height / observed extent evaluation]
    D --> G[Dependency and domain policy]
    H --> G
    G --> B[AGB / carbon only when supported]
    D --> V[RunReport validation]
    H --> V
    B --> V
    V --> A
    A --> W[Web quantity status + JSON export]
```

API ต้องตรวจ report ผูกกับ input/request ที่ตัวเองถืออยู่ ก่อนส่งให้ web หรือ publish artifacts ไม่มี client-supplied artifact URL ที่เชื่อโดยตรง และไม่มีการให้ UI ตัดสิน scientific status เอง

## 3. สัญญาความหมายที่ห้ามเปลี่ยนระหว่าง implementation

### Input และ identity

- เริ่ม `input_mode=isolated_tree`, format PLY และหน่วย `m`/`cm` เท่านั้น เปิด axis order/vertical direction เฉพาะ transform ที่ implement/test จริง ระบุค่าที่รองรับแบบ enum ไม่ยอมรับ arbitrary free-text ที่ระบบแปลเอง
- ต้องประกาศ units; preview อาจเปิดโดยยังไม่มี units แต่ measurement ไม่เดาหน่วยจากขนาดต้นไม้หรือชื่อไฟล์
- Datum: explicit value พร้อม source/reference หรือ opt-in ให้ estimate พร้อม algorithm/version/diagnostics คำยืนยันผู้ใช้เป็น declaration ไม่ใช่ independently surveyed ground
- แยก datum input convention และ datum หลัง transform ให้ชัด ค่า explicit datum ต้องอยู่ใน coordinate frame/units ที่ schema ระบุ ไม่บวกหรือลบซ้ำ
- บริบท acquisition, leaf state, isolated-tree declaration และ label provenance ต้อง unknown ได้อย่างชัดเจน ไม่เปลี่ยน unknown เป็น verified โดย default
- original file bytes hash, normalized/sampled XYZ hash, actual source/parsed/analysed counts, sampling seed/indices identity และ transform identity ต้องมีนิยาม canonical ที่เขียนไว้ก่อน generate hash
- API คุม resource policy ไม่เชื่อ budget จาก client; effective budget/seed ที่ใช้จริงต้องอยู่ใน report
- protocol/registry/runtime/request digests ระบุเท่าที่บันทึกจริง หากข้อมูลสำคัญไม่มีให้ null + reason และลด reporting status ตาม policy ไม่เติมค่าปลอมเพื่อผ่าน schema

### Quantity และ completeness

| สถานะ | ความหมายใน v2 |
|---|---|
| accepted | ผ่าน QC และ applicability ของ protocol ที่ระบุ ไม่ใช่ความแม่นยำที่ทราบต่อรายต้นหรือ certification |
| provisional | มีค่ารายงานพร้อมข้อจำกัดที่ policy อนุญาต ไม่ใช้เป็น primary accepted total |
| refused | คำขออยู่ในชนิดงานที่รองรับแต่หลักฐาน/input/QC ไม่พอ; value null และมี reason ที่ตรวจได้ |
| unsupported | method/domain/quantity นี้ยังไม่รองรับ; value null ไม่เรียกวิธีอื่นเงียบ ๆ |

`execution` แยก completed/failed/interrupted จาก `completeness`:

- complete: requested quantities ทั้งหมด accepted และ request ไม่ว่าง
- partial: อย่างน้อยหนึ่ง requested quantity accepted และมีอย่างอื่นไม่ accepted
- refused: ไม่มี accepted รวมกรณี provisional-only; ไม่เท่ากับ subprocess crash
- failed/interrupted: completeness null; ห้ามบอก complete เพราะไม่มี failed quantity ใน empty list

แต่ละ quantity มี ID, value/null, unit, status, machine reason codes, method/source refs, dependencies และ diagnostics ที่ทราบจริง ต้องตรวจ missing dependency, duplicate IDs, cycles, status/value contradictions และจำนวนรายการตาม request

Mandatory dependency ที่ refused/unsupported/missing ทำให้ derived quantity เป็น null พร้อม `DEPENDENCY_UNAVAILABLE` และ upstream reason/reference; dependency ที่ provisional จำกัด downstream ให้ได้ไม่เกิน provisional แม้สูตรคำนวณได้ ไม่มีทางยกระดับ AGB จาก D/H/rho ที่ยัง provisional เป็น accepted อย่านำ legacy archival exception มาใช้กับการคำนวณใหม่ การ aggregate ต้องตรวจ pool, unit, method/protocol compatibility และ coverage ห้ามรวม AGB กับ AGB+BGB หรือ total ที่ผสม independent/missing entities โดยไม่ประกาศนโยบาย

### Geometry และ biomass

- DBH วัดตาม breast-height convention ที่ประกาศ ไม่ใช่แค่ค่าจาก slice คงที่เมื่อ datum ยังผิด
- เก็บ raw candidate/diagnostic ไม่แอบ clip diameter เป็น 120 cm หาก method มี domain limit ให้แสดง out-of-domain refusal แยกจากค่าที่วัดได้
- `observed_vertical_extent` เป็นช่วงสูงของข้อมูลที่สังเกตได้ ไม่ใช่ total-tree height เมื่อยอด/ฐานไม่ครบ Whole-cloud max ก็ยังไม่ใช่หลักฐานว่าจับยอดครบ
- DBH และ height มี gates อิสระ ความล้มเหลวของ DBH ไม่ควรทำให้ observed extent ที่ตรวจได้หายไป แต่ AGB ที่ต้องใช้ D/H ต้อง propagate ข้อจำกัดเหล่านี้
- Chave ต้องใช้ density basis/units, D/H convention และ ecological/form domain ที่เหมาะสม ห้ามรองรับ bamboo ด้วย Chave เพียงเพราะมีชื่อใน CSV
- `AGB`, optional `BGB` และ `carbon stock` เป็นคนละ pool/derivation; root ratio และ carbon fraction เป็น assumptions มีที่มา ไม่ใช่ field measurements
- Density source ถูกต้องกับ density representativeness ต่อต้น/พื้นที่เป็นคนละคำถาม Regional mean 570 kg/m³ ไม่ใช่ density ที่ตรวจต้นนี้แล้ว
- Sensitivity scenarios ต้องบอกสิ่งที่เปลี่ยน/สิ่งที่คงที่ ห้ามเปลี่ยนชื่อเป็น 95% CI หรือรวมเป็น total uncertainty โดยไม่มีวิธีที่รองรับ

## 4. ลำดับ implementation เป็น slices ที่ review/ย้อนกลับได้

คำว่า commit ด้านล่างหมายถึงขอบเขต patch ที่ควรแยก review ไม่ใช่คำสั่งให้ commit/push อัตโนมัติ ณ ตอนนี้ `.git` มีข้อจำกัดการเขียนและงานก่อนหน้ายังไม่ commit ทุก slice ต้องอัปเดต ledger พร้อมผลตรวจจริงก่อนเดินต่อ

### S1 — M1c: package และ versioned request/report contract

**Depends on:** current M1a/M1b verified checkpoint. **เริ่มตรงนี้ก่อน**

แก้/สร้าง `contracts/python/*`, fixture/schema v2, generator entry point และ tests ใน `scripts/tests/`; เชื่อม dependency ใน API/ML development environments, CI และ `services/api/Dockerfile` ให้ติดตั้ง package จริง ไม่มี production `sys.path` workaround แบบเฉพาะเครื่อง

1. สร้าง minimal `RunRequest` ตาม input contract ด้านบน พร้อม schema/protocol version ที่ exact และ requested quantities ไม่ว่าง
2. สร้าง `RunReport` เฉพาะ fields ที่ producer รุ่นแรกจะมีได้จริง โดยเลือก nullable-with-reason สำหรับ unknown context ไม่ใส่ optional ทุก field จนมี empty report ที่ผ่าน
3. เขียน semantic validators สำหรับ per-quantity rules, dependency graph, completeness, identity consistency และ aggregate compatibility
4. ออก canonical serialization/digest specification พร้อม fixture ที่คำนวณข้ามภาษาได้ หลีกเลี่ยง hash ของ float JSON โดยไม่กำหนด normalization
5. Generate schema/Zod/TS; reuse subset exporter เท่าที่รองรับ ถ้าต้องขยาย keyword ให้มี refusal tests ไม่ทำ generic compiler ใหญ่
6. Python และ TypeScript ใช้ shared positive/negative fixtures; เพิ่ม explicit client parser ที่ปฏิเสธ payload ก่อน render
7. ตรวจ package import จริงในทั้งสอง runtime และ Docker install recipe/CI อย่าสรุปว่า installed ใน container จน build ผ่านจริง

**Acceptance:** unknown keys/version, NaN/Infinity/bool/string numbers, empty request, duplicate IDs, dependency cycle/missing dependency, failed+complete, provisional-only+complete และ mixed pools ถูกปฏิเสธตรงกัน; refused/unsupported dependency ไม่ให้ downstream มีค่า, provisional dependency ไม่ให้ downstream accepted; valid partial report ผ่านได้; generator `--check` ผ่านและ legacy fixtures ไม่ drift

**ผลส่งมอบ:** contract ที่ใช้ร่วมกันได้และตรวจ round trip จริง ยังไม่มี scientific producer/API route v2 ขณะจบ S1 รายงานอย่างนั้น ห้ามสร้าง demo accepted results แล้วอ้างว่า pipeline ทำได้

### S2 — M1c: bounded PLY reader พร้อม lineage

**Depends on:** S1 input/identity semantics.

สร้าง `services/ml/pipeline/io/point_cloud.py` และ `tests/test_point_cloud_input.py` ใช้เฉพาะ protocol ใหม่ก่อน ไม่เปลี่ยน `field_eval.py` หรือ historical evaluators พร้อมกัน

1. ตรวจ header, format/property types, actual finite record counts, declared counts และ budgets ก่อน allocation ที่โตตามข้อมูล นิยาม policy ของ malformed/truncated records อย่างชัดเจน; report actual processed count ไม่อ้าง declared count ว่าอ่านครบ
2. เริ่มรองรับ PLY layouts เท่าที่ทดสอบจริง Unsupported layouts ต้องมี controlled error ก่อนอ่านจนกินทรัพยากร ไม่ fallback เปลี่ยน format เอง
3. Hash bytes ของไฟล์ที่อ่านจริงและตรวจตรงกับ API; แปลง units/axes แบบ explicit เก็บ float64 สำหรับ measurement
4. คืน source row mapping, parsed/analysed counts, rejected records summary, transform, seed และ sampled indices/digest; ถ้า sampling ให้ทำครั้งเดียวเท่านั้น
5. ห้ามถือ RGB เป็น reference labels หรือสลับ wood/leaf label convention เงียบ ๆ Unknown/unsupported label provenance ไม่เป็น GT
6. หากเปิด LAS/LAZ ภายหลังต้องเพิ่ม scale/offset/CRS/units policy และ tests ก่อน ไม่เพียง reuse loader ที่ drop metadata

**Acceptance:** tiny m/cm fixtures normalize เป็น geometry เดียวกัน; bytes hashes ต่างกันได้แม้ normalized points เท่ากัน; deterministic sample และ mapping กลับ source ถูก; nonfinite/overflow/unsupported axes และ exaggerated header ถูกจัดการก่อน large allocation; ไม่มี second sampling ใน orchestration

**ขอบเขตหลักฐาน:** synthetic files ตรวจ software transformations ไม่ใช่ evidence ของ scanner accuracy หรือทรัพยากรสูงสุดที่ใช้ได้

### S3 — M2: isolated protocol ที่วัดและปฏิเสธแยก quantity

**Depends on:** S1/S2. สร้าง `pipeline/protocols/isolated_tree.py` และ `tests/test_isolated_tree_protocol.py`

1. ใช้ canonical normalized input จาก reader ไม่แปลงหน่วยซ้ำและไม่ sample ซ้ำ
2. ใช้ explicit datum หรือ estimate ตาม request พร้อม diagnostics; datum ที่ estimate ยังต้องแสดงว่า estimated
3. รัน `tlsep` ครั้งเดียวด้วย parameters/seed ที่บันทึก; จำนวนจุดและ label convention ต้องตรงกับ downstream
4. แยก DBH candidate/fitting QC ออกจาก total-tree height และ observed extent
5. เพิ่ม primitive ที่ให้ un-clipped DBH กับ diagnostic ใน `qsm.py` โดยคง wrapper เดิมสำหรับ historical evaluation ไว้ การเปลี่ยน shared primitive ต้องมี regression check ว่า wrapper เดิม behavior ไม่ถูกเปลี่ยนโดยไม่ตั้งใจ
6. สร้าง statuses/reasons จากสิ่งที่ตรวจได้จริง ไม่ให้ positive number กลายเป็น accepted อัตโนมัติ Document protocol/domain/QC rules ก่อนเปิด status นั้น
7. ยังไม่คำนวณ AGB/carbon อัตโนมัติ เปิด unsupported/refused ตามเหตุจริงจนผ่าน S3b ถ้าเปิด geometry ได้เพียง provisional-only ต้องยอมให้ completeness refused ตามกติกา

**Acceptance:** Z translation + translated explicit datum ไม่เปลี่ยน DBH; ไม่มี breast-height slice แต่ observed extent ยังรายงานได้; wood mask ไม่ถึงยอดไม่ถูกใช้แทน total height เงียบ ๆ; estimated datum ไม่ถูกตั้ง surveyed; diameter เกิน domain ไม่กลายเป็น accepted 120; segmentation เรียกครั้งเดียว; dependencies และ source hash ตรง report

เพิ่ม tiny synthetic regression สำหรับ behavior เท่านั้น การใช้ helper เดิมไม่ได้ทำให้ protocol ใหม่นี้ inherit Demol/Cameroon accuracy ต้องทำ empirical evaluation แยกหลัง freeze

### S3b — M2: biomass policy เมื่อ geometry contract พร้อม

**Depends on:** S3 และ review primary sources/registry ก่อนเปิดผลคาร์บอนหลัก สามารถเปิด geometry prototype ผ่าน S4/S5 ก่อน S3b โดยแสดง biomass unsupported ตามจริง

แยก adapter หรือ registry layer ใหม่สำหรับ v2 แทนแก้ legacy `calculate_carbon` จน historical outputs เปลี่ยน ปิดขอบเขตแรกให้แคบ: Chave AGB สำหรับ domain ที่ระบุและ inputs ที่ผ่าน policy เท่านั้น BGB/CF assumptions เป็น optional derivations ที่แสดงแยก

1. ตรวจสมการ/units จาก [Chave primary paper](https://stri-apps.si.edu/docs/publications/pdfs/Chave-et-al_2014_GlobChangeBio-new_biomass_equations.pdf) และ version/source ของ density registry; versioned registry digest ต้องผูกกับค่าที่ใช้จริง
2. แยก taxonomy identification source, density measurement/reference basis และความเหมาะสมกับต้น/พื้นที่; source verified ไม่ยกระดับ representativeness อัตโนมัติ
3. ใช้ typed dependencies ของ D/H/rho และ domain checks; ไม่คำนวณต่อเมื่อ mandatory inputs ถูก refuse
4. ปิด bamboo/unsupported growth forms สำหรับ Chave มี reason ชัดเจน ไม่ fallback สมการอื่นโดยไม่แจ้ง
5. แยก AGB/BGB/C/CO2 และ formula refs; ไม่อ่าน legacy `biomass_kg` ว่า AGB; ถ้า root ratio/CF เป็น assumption ให้ downstream status สะท้อนนโยบายนี้
6. ทบทวน `DBH_BIAS_NOTE` และ notes ของ T-VER/volume route ตาม cohort จริง สร้าง current notes ใหม่โดยไม่แก้ frozen reports
7. ถ้าจะเปิด T-VER v2 ต้องตรวจเอกสาร [TGO tools registry](https://tver.tgo.or.th/database/public/tools/1) รุ่นที่อ้างอิงพร้อม applicability/coefficients; อย่าเลือกสูตรเพราะ error ต่ำกว่าใน development cohort

**Acceptance:** known analytic unit cases ตรงสมการภายใต้ assumptions ที่กำหนด; kg/m³ ↔ g/cm³ conversion ถูก; bamboo/unknown domain/missing density/invalid D or H ไม่ได้ accepted AGB; D/H/rho ที่ unsupported/refused/missing ทำให้ downstream null พร้อม dependency reason และ upstream refs ส่วน provisional inputs จำกัด AGB/C/CO2 ได้ไม่เกิน provisional; BGB/CF ไม่ถูกซ่อนใน AGB; fixture sensitivity ไม่ติด 95% CI; mixed-pool totals ถูกปฏิเสธ

สิ่งนี้พิสูจน์ formula/software correctness และ policy propagation ยังไม่พิสูจน์ accuracy ของ cloud → carbon บนข้อมูลจริง

### S4 — M1c/M2: CLI และ API dispatch ที่ใช้ contract จริง

**Depends on:** S1–S3; S3b เฉพาะเมื่อเปิด biomass.

เพิ่ม CLI เช่น `analyze-run --request <json> --input <path> --output <path>` ใน `pipeline/main.py`; API v2 route ใหม่และ runner ที่ dispatch แบบ explicit ใช้ argument array ไม่มี shell interpolation ไม่ส่ง user path หรือ arbitrary executable ให้ subprocess

1. API validate multipart request metadata และ file boundary; สร้าง identity/digest จากข้อมูลที่รับเอง ใช้ staging path ภายใน scope ที่ service คุม
2. serialize validated RunRequest เป็นไฟล์ให้ CLI ไม่กระจาย protocol เป็น flags จำนวนมากที่ drift ระหว่าง runtimes
3. CLI validate ซ้ำ, เรียก reader/protocol, เขียน report ผ่าน validated schema โดย atomic publication เมื่อครบ
4. API validate report ทั้ง schema/semantic และ input/request/protocol binding ก่อน response/artifact commit
5. กำหนด HTTP mapping ใน tests: malformed input 422, resource admission/service unavailability ตามเหตุจริง, producer malformed 502, completed scientific refusal เป็น report ที่สำเร็จด้าน execution
6. ในรุ่น synchronous อย่าคืน `202 queued` ถ้ายังไม่มี executor/lifecycle ที่รันงานได้จริง; cancellation/timeout ต้องไม่ publish report ว่า completed ต้องหยุดและรอ process tree ที่ run นี้เป็นเจ้าของให้จบก่อนคืน admission slot/cleanup scratch การใช้ `subprocess.run(timeout=...)` อย่างเดียวไม่ได้รับรอง descendant cleanup
7. ให้ web อ่าน structured public reasons โดยไม่เผย absolute server paths/tokens หรือ raw subprocess stderr

**Acceptance:** mock subprocess tests ยืนยัน isolated request ไม่เรียก legacy `process`, ไม่มี shell interpolation, forged identity ถูก reject, failed report ไม่ publish artifacts, scientific refusal ไม่กลายเป็น 502 และ cleanup temp paths ทุกทาง เพิ่ม tiny fake parent/child-process case เพื่อตรวจ timeout/cancellation ไม่ทิ้ง descendants หรือคืน slot ก่อนหยุดครบ โดยไม่ใช้ ML workload

หลัง tests เบาผ่าน ให้ CI รัน CLI จริงกับ synthetic cloud ขนาดเล็กอย่างน้อยหนึ่งกรณีเพื่อตรวจ import/package/dispatch ที่ mocks มองไม่เห็น งาน local ต้องอยู่ในข้อจำกัดเครื่องและไม่ลาก full pipeline benchmark มาปะปน

### S5 — M2/M3: ฟอร์มและหน้ารายงานที่ใช้ v2 จริง

**Depends on:** S4 ที่เรียก CLI ได้จริง ห้ามสร้าง UI เสร็จด้วย fake accepted report แล้วจบงาน

เพิ่ม `run-api.ts`, `run-contract.ts` และ components สำหรับ input context/quantity results เชื่อม viewer page แยก hooks/components เท่าที่ช่วยให้ state ownership ชัดเจน ไม่ต้อง rewrite viewer rendering ทั้งหมด

1. ก่อนรันระบุ single-tree mode, units และ datum strategy ได้ โดย default ยังไม่ยืนยันข้อมูลแทนผู้ใช้ มี unknown/unsupported explanation ที่ตรงกับ protocol
2. แสดง file/source context และสิ่งที่ยังขาด ปุ่มวิเคราะห์ disabled พร้อมเหตุผลเมื่อ mandatory input ไม่ครบ Preview ไม่อ้างว่ามี metric scale แล้ว
3. ผลวัดแสดง DBH/H/observed extent ตามนิยามพร้อม status/reasons/source ก่อน carbon Primary total ใช้ accepted quantities ตาม aggregate policy เท่านั้น
4. provisional/refused/missing/real zero แสดงต่างกัน; mixed results render ได้ ไม่ซ่อนค่าที่ใช้ได้เพียงเพราะอีก quantity ไม่ผ่าน
5. คง generation/AbortController protections ของ M0; ใช้ run/input identity ตรวจ response และ artifact ทุกครั้ง ห้าม segmentation legend หากไม่ได้ labels จริง
6. Legacy/frozen reports เข้าผ่าน LegacyAssessment เดิม มี label ประวัติและ policy version ไม่ย้ายข้อมูลเก่ามาใส่ v2 โดยเดา context
7. เพิ่ม JSON export ของ validated report ที่ผู้ใช้รับแล้ว ต้อง export objects เดียวกับที่ render ไม่ rebuild numerical data จาก formatted UI strings

**Acceptance:** form ไม่เดาหน่วย/datum; partial/refused report render ถูก; DBH ที่ใช้ได้ยังอยู่เมื่อ H refused; source/seed/hash แสดงตาม payload; late response ไม่สลับไฟล์; corrupted payload ไม่ render; legacy fixture ยังเปิดได้; exported report ผ่าน validator เดิม

ตรวจ keyboard/focus, screen reader labels, mobile overflow และ real browser interaction หลัง code tests ไม่ใช้ SSR อย่างเดียวอ้างว่า UX ผ่านแล้ว ตรวจ production build ก่อนเสนอ deploy โดยบันทึก env/runtime ที่ใช้และสิ่งที่ไม่ได้ตรวจ

### S6 — M4: ความพร้อม pilot ที่มีผู้ใช้จริง

**Depends on:** S4/S5 + resource measurements; ไม่ผูกกับ GPU/queue/DB โดยอัตโนมัติ

1. วัด runtime CPU/wall time/peak process-tree memory/scratch/input-output bytes บนเครื่องเป้าหมาย ไม่ใช้ config ที่ตั้งได้เป็น capacity ที่พิสูจน์แล้ว
2. กำหนด admission ครอบคลุม upload/intermediate/output และทั้ง deployment หากเริ่ม workers=1/concurrency=1 ต้องให้ config/behavior/tests ตรง ไม่ใส่ in-process semaphore แล้วปล่อย 2 workers
3. เพิ่ม immutable report lifecycle: owner scope, idempotency ที่ผูก owner+request+input, atomic reservation/publication และ states ของ interrupted/failed run ตาม design
4. ถ้ายังไม่มี durable retrieval ให้ UI/report export บอกตามนั้น อย่าใช้ segmented store TTL 30 นาทีเป็น durable report database
5. ตรวจ owner mismatch, expiry/eviction, interrupted process, restart recovery, repeated same request และ cleanup ทรัพยากรรวม ไม่ให้คืน artifacts ต่างผู้ใช้
6. เปิด pilot จำนวนผู้ใช้/ขนาดงานที่วัดแล้ว มี health/readiness/structured errors และ rollback path; เลือก hosting หลังรู้ memory/time/budget ไม่ใส่ราคาที่ไม่ได้ตรวจ

**ตัวเลขที่เคยเสนอใน design ยังไม่ผ่าน benchmark:** 100 MiB input, 2M source points, 20k analysed isolated points, 100k preview, 120 s wall-clock compute deadline ต่อ run, 2 GiB process-tree memory, 1 GiB scratch, artifact 1 h/report 24 h ทั้งหมดเป็น candidate policy ไม่ใช่ความสามารถปัจจุบันหรือ SLA วัด CPU time แยกจาก wall-clock deadline บาง limits เดิมมีอยู่แล้วแต่ไม่ได้ทำให้ทั้ง policy สำเร็จ

**Acceptance:** มี resource measurement artifact ของ target runtime, enforced deployment-level limits, failure/restart tests, ownership checks และ live smoke จาก upload → report/export ที่อ่านแล้วตรง input วิธีที่ยังไม่วัดต้องถูกระบุเป็นข้อจำกัด ไม่เรียก production-ready เพียงเพราะ deploy ได้

## 5. M5 — แผนวิจัยที่แยกจากการทำ software

เริ่ม inventory/permission/license verification ขนานกับ S1–S6 ได้ แต่ **ห้ามเปิด independent final set เพื่อเลือก thresholds/models**

1. กำหนด intended use: input acquisition, leaf state, growth form, diameter range, datum/height convention และ requested pool
2. ทำ dataset register: primary URL/DOI, license, downloadable files, SHA-256, tree/site/scan IDs, label convention, ground-truth method และ known limitations ไม่มีข้อมูลช่องใดก็ระบุ missing
3. ทำ overlap audit ข้าม aliases/publications/sites/trees/scans รวม cohorts ที่ calibration หรือ allometry training เคยใช้ ห้ามเรียก “dataset คนละชื่อ” ว่า independent โดยไม่ตรวจ
4. แยก development/calibration, model selection และ final test ก่อนเปลี่ยน threshold จัด split ระดับ tree/site ให้ตรงคำถามวิจัย และ freeze protocol/config/checkpoints
5. รายงาน segmentation metrics แยก geometry/AGB; segmentation ดีขึ้นไม่ได้ยืนยัน downstream ดีขึ้น
6. Geometry รายงาน coverage/refusal reasons, accepted subset error และ forced/all-measurable diagnostic แยกกัน ห้าม cherry-pick retained rows เพื่ออ้าง cohort ทั้งหมด
7. AGB comparison ใช้ reference pool/measurement method ที่เทียบกันได้ และแยก field-geometry allometry error ออกจาก cloud-geometry route ห้ามเรียก paired error difference ว่า causal variance decomposition
8. Uncertainty วิธีใดใช้ bootstrap ต้องกำหนด resampling unit/site structure และ selection ให้ถูก อธิบาย interval ของ metric ต่างจาก uncertainty รายต้น
9. เผยแพร่ผลดีและผลไม่ผ่าน พร้อม exact revision, protocol/registry/input/split identities และ reproducible scripts; ไม่ overwrite reports เดิม

Demol/Cameroon/Wan ถูกใช้พัฒนา/วิเคราะห์แล้ว จึงเป็น history/development context สำหรับ protocol ใหม่นี้ ไม่ใช่ final test ที่ยังไม่แตะ ต้องหาและตรวจ independent cohort ก่อน claim generalization หรือ publication readiness

## 6. คำสั่งตรวจแบบเบาและการส่งต่องาน

คำสั่งนี้ยืนยัน legacy checkpoint หลัง refactor; v2 เพิ่ม targeted files ตาม slice ไม่รันทุก ML test ในเครื่องผู้ใช้

```powershell
# From D:\Project_Carbon
git status --short
git diff --check
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py --check
services/api/.venv/Scripts/python.exe -m pytest scripts/tests/test_export_analysis_contract.py -q --no-cov --tb=short

# From D:\Project_Carbon\services\api
.venv/Scripts/python.exe -m pytest tests/test_legacy_assessment.py tests/test_legacy_analysis_contract.py tests/test_analyze_schema_tracks_pipeline.py tests/test_upload_analyze.py tests/test_species_selection.py tests/test_analysis_concurrency.py tests/test_segmented_cloud_store.py tests/test_segmented_cloud_endpoint.py -q --no-cov --tb=short
.venv/Scripts/mypy.exe app

# From D:\Project_Carbon\apps\web
node node_modules/vitest/vitest.mjs run src/lib/analysis-contract.test.ts src/lib/legacy-assessment.test.ts src/lib/api.test.ts src/lib/demo-api.test.ts src/lib/result-view-model.test.ts src/lib/frozen-demo.test.ts src/components/demo/legacy-assessment-notice.test.tsx src/components/demo/tree-result-table.test.tsx 'src/app/(dashboard)/dashboard/viewer/page.lifecycle.test.tsx' --maxWorkers=1 --minWorkers=1
node node_modules/typescript/bin/tsc --noEmit
npm run lint
```

Web command ด้านบนเป็นชุด focused สำหรับทำต่อ ไม่ใช่คำสั่ง 15 files ที่ให้ผล 202 ใน checkpoint อย่าใส่ count 202 ให้คำสั่ง subset นี้ ใช้ [implementation report](../../audits/2026-09-13-m1-implementation-report.md) สำหรับ exact recorded scope

ก่อนจบรอบ: บันทึกไฟล์ที่แก้จริง, test command/result, reviewer findings ที่แก้/ยังเหลือ, no-run limitations และ next executable task ลง follow-up ใหม่ จากนั้นอัปเดต entry point ใน CLAUDE.md ให้ชี้ล่าสุด ห้ามทับรายงาน audit/experiment เก่า

## 7. Ledger สำหรับ Claude

- [ ] S1 contract/package/parity/drift — ยังไม่เริ่ม
- [ ] S2 bounded reader/lineage — ยังไม่เริ่ม
- [ ] S3 isolated geometry protocol/QC — ยังไม่เริ่ม
- [ ] S3b biomass domain/dependencies — ยังไม่เริ่ม
- [ ] S4 real CLI/API dispatch — ยังไม่เริ่ม
- [ ] S5 UI + validated JSON export + browser verification — ยังไม่เริ่ม
- [ ] S6 measured resource policy + ownership/lifecycle + pilot — ยังไม่เริ่ม
- [ ] M5 independent dataset register/split/frozen evaluation — ยังไม่เริ่มตาม protocol ใหม่นี้

เกณฑ์ตัดสินความสำเร็จคือผู้ใช้ทำ intended workflow ได้และตรวจหลักฐานได้ภายใต้ scope ที่ประกาศ ไม่ใช่ความครบของ diagram หรือจำนวน checkboxes ที่ติ๊ก
