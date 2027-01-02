# ส่งต่อ TreeQ ให้ Claude — checkpoint 4 ตุลาคม 2026

## สถานะเริ่มทำต่อ

**S1 และ S2 implement/test/review ในเครื่องแล้ว; งานถัดไปคือ S3 isolated geometry protocol** ไม่เริ่มสร้าง contract/reader ซ้ำ และยังไม่แสดง carbon ใหม่บนหน้าเว็บ Current legacy API ยัง dispatch `pipeline.main process`; การมี contract/reader ใหม่ไม่ได้หมายความว่า v2 เชื่อมใช้งานแล้ว

อ่านตามลำดับ:

1. [Implementation report ปัจจุบัน](../audits/2026-10-04-s1-s2-implementation-report.md)
2. [Run v2 contract](../../contracts/RUN_V2.md) และ [bounded reader policy](../ml/POINT_CLOUD_INPUT_V2.md)
3. [S1 ledger](../audits/2026-10-04-s1-ledger.md), [S2 ledger](../audits/2026-10-04-s2-ledger.md) และ [checkpoint hashes](../audits/2026-10-04-s1-s2-verification.json)
4. [แผน S1–S6](../superpowers/plans/2026-09-13-treeq-next-implementation.md) และ [architecture/scientific policy](../superpowers/specs/2026-09-11-treeq-evidence-workbench-design.md)
5. [PROJECT_SPEC](../PROJECT_SPEC.md) เพื่อเข้าใจระบบเดิม: วันที่และบางสถานะเก่า ให้โค้ดปัจจุบัน/รายงานใหม่นี้มาก่อนเมื่อขัดกัน

แผน 13 ก.ย. เป็น historical target ที่เขียนก่อน implement S1/S2 จึงยังมี checkbox ว่าไม่เริ่ม ไม่เขียนทับแผน/รายงานเดิมเพื่อทำให้เหมือนว่ามีโค้ดนี้อยู่ตั้งแต่อดีต

## Working tree และ GitHub

Original checkout: `D:\Project_Carbon`, branch `fix/publish-the-tropical-cohort`, HEAD `6ae2e4816afe80071d1b60f032d1677facfacee6` งาน M0/M1 + S1/S2 ยังไม่ commit/push/deploy ก่อนแตะโค้ดให้ดู `git status --short` และ diff **ห้าม pull/reset/clean/checkout ทับงานค้าง**

GitHub main ที่ตรวจ 4 ต.ค. คือ `a7808f1816fd513e4355abe8374118a86b889864`, ไม่มี open PR รายละเอียด cleanup เดิมอยู่ใน [รายงาน 21 ก.ย.](../audits/2026-09-21-github-cleanup.md) worktree `.worktrees/github-pr-cleanup-20260921` เป็นงาน cleanup คนละชุด อย่าเอา CI ของชุดนั้นมายืนยัน M0/M1/S1/S2 ใน original checkout

รอบนี้นำ EGL/USB Open3D dependencies มาใส่ Docker/CI recipes ใน root แล้ว แต่ **ไม่ได้รวม main ทุก patch** โดยเฉพาะ docs/CLAUDE/CI และ web tests อาจมีความต่าง ก่อน publish ให้เก็บ current diff, ทำ integration ที่ preserve งานทั้งสองฝั่ง และรัน gates ของ final integrated revision ใหม่

## สิ่งที่มีจริงและสิ่งที่ยังขาด

| Slice | สถานะ |
| --- | --- |
| M0/M1a/M1b | implementation เดิมยังอยู่; regression focused ผ่าน ไม่ใช่การ audit ใหม่ทุกบรรทัด |
| S1 package/schema/semantic parity/consumer binding | implement ในเครื่อง; Python/browser tests และ drift checks ผ่าน |
| S2 bounded ASCII PLY reader | implement ในเครื่อง; 20 targeted tests ผ่าน; ยังไม่ถูกเรียกโดย v2 producer |
| S3 datum/segmentation/independent geometry gates | ยังไม่เริ่ม |
| S3b reviewed biomass/density/domain/dependencies | ยังไม่เริ่ม; เปิด unsupported ตามจริงได้ระหว่างทำ geometry |
| S4 CLI/API dispatch | ยังไม่เริ่ม |
| S5 real web form/report/export | ยังไม่เริ่ม |
| S6 measured resource/ownership/lifecycle/pilot | ยังไม่เริ่ม |
| M5 independent final split/frozen evaluation | ยังไม่เริ่มสำหรับ protocol ใหม่ |

Shared package ต้อง install จริงก่อน API/ML ไม่มี production `sys.path` workaround Package ยังไม่ publish บน PyPI; `treeq-contracts==2.0.0` ใน service dependencies ต้องติดตั้งจาก local source/wheel ก่อน ดูคำสั่งด้านล่าง

## งานต่อที่ลงมือได้ทันที: S3

สร้าง `services/ml/pipeline/protocols/isolated_tree.py` กับ `services/ml/tests/test_isolated_tree_protocol.py` ตามแผน S3 และ ledger ใหม่ แยก raw measurement, fitting/QC และ reporting status ก่อนสร้าง accepted output บันทึก protocol/config digest และ actual runtime/source identities ไม่แต่ง SHA/commit/env เพื่อให้ schema ผ่าน

1. Consume `PointCloudInput` โดยไม่แปลงหน่วย/sample ซ้ำ Preserve retained source IDs ให้ตรง masks/overlays เก็บ byte/point limits, rejected records, parsed-index hash และ exact config เป็น artifact ที่ค้นคืนได้ ไม่ถือว่ามีครบใน InputLineage แล้ว
2. Datum explicit อยู่ใน normalized coordinate units แล้ว **reader ไม่ลบ datum** ให้ downstream ตีความครั้งเดียว ส่วน estimator `lower-percentile.v1` ต้องกำหนด percentile/algorithm/version/diagnostics ชัดเจนและรายงาน estimated ไม่ใช่ surveyed ค่าพื้นที่ผู้ใช้ประกาศยังไม่ใช่ independent survey
3. เรียก `tlsep` ครั้งเดียวด้วย parameters/seed ที่บันทึก ตรวจจำนวน labels และ label convention กับ point mapping ไม่ใช้ RGB เป็น GT ไม่เลื่อน PointNet++ ให้เป็น default
4. เพิ่ม primitive DBH ที่คืน raw candidate/diagnostic โดยไม่ clip 120 cm และคง historical wrapper behavior พร้อม tiny regression ไม่ให้ quantity gate ของ DBH บังคับ observed extent หายไป
5. แยก observed vertical extent ของ cloud จาก total-tree height ความสูง wood mask/max Z ไม่พิสูจน์ว่ามียอดครบ Explicit datum อย่างเดียวไม่พิสูจน์ crown completeness Document applicability/QC ก่อนให้ accepted; ถ้าข้อมูลรองรับเพียง provisional ให้ completeness refused ตาม contractโดยไม่แต่ง accepted total
6. AGB/BGB/C/CO2 ใหม่ยัง unsupported/refused ตามเหตุจริงจนทำ S3b และ verify primary references/domain/density basis ห้ามเพิ่ม carbon ตัวเลขจากสูตรเดิมเพื่อให้ demo ดูครบ
7. Tiny acceptance cases: translated Z + translated explicit datum ไม่เปลี่ยน DBH, missing breast-height support ยังรายงาน observed extent ได้, wood ไม่ถึงยอดไม่กลายเป็น total H, estimated datum ไม่เป็น surveyed, DBH เกิน domain ไม่ถูก report เป็น accepted 120, segmentation ครั้งเดียว, no second sample และ request/file/dependency identities ตรง

Tiny synthetic tests ตรวจ software behavior ไม่ทำให้ protocol ใหม่ inherit Demol/Cameroon accuracy cohorts เดิมถูกใช้พัฒนาแล้ว ไม่ใช่ untouched independent final set หา final cohort พร้อม overlap/license audit แล้ว freeze protocol ก่อนเปิดผล

## คำสั่ง repeat แบบเบา

เปิด PowerShell ใน `D:\Project_Carbon`; ใช้ environment เดิม ไม่ติดตั้ง ML/GPU dependencies ใหม่ทั้งก้อนโดยไม่มีเหตุจำเป็น:

```powershell
services/api/.venv/Scripts/python.exe -m pip install -e contracts/python
# ML ปัจจุบันติดตั้ง normal wheel แล้ว; เมื่อแก้ package ให้ build/install ใหม่จริง
services/api/.venv/Scripts/python.exe -m pip wheel --no-deps contracts/python -w scratch/s1-wheels
services/ml/.venv/Scripts/python.exe -m pip install --no-deps --force-reinstall scratch/s1-wheels/treeq_contracts-2.0.0-py3-none-any.whl

services/api/.venv/Scripts/python.exe -m pytest scripts/tests/test_run_contract.py scripts/tests/test_export_run_contract.py scripts/tests/test_export_analysis_contract.py -q --no-cov --tb=short
services/api/.venv/Scripts/python.exe -m scripts.export_run_contract --check
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py --check
services/ml/.venv/Scripts/python.exe -m pytest scripts/tests/test_run_contract.py scripts/tests/test_export_run_contract.py -q --no-cov --tb=short
```

จาก `D:\Project_Carbon\services\ml`:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_point_cloud_input.py -q --no-cov --tb=short
.venv/Scripts/ruff.exe check pipeline/io tests/test_point_cloud_input.py
```

จาก `D:\Project_Carbon\services\api`:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_legacy_assessment.py tests/test_legacy_analysis_contract.py tests/test_analyze_schema_tracks_pipeline.py tests/test_upload_analyze.py tests/test_species_selection.py tests/test_analysis_concurrency.py tests/test_segmented_cloud_store.py tests/test_segmented_cloud_endpoint.py -q --no-cov --tb=short
.venv/Scripts/mypy.exe app
```

จาก `D:\Project_Carbon\apps\web`:

```powershell
node node_modules/vitest/vitest.mjs run --maxWorkers=1 --minWorkers=1
node node_modules/typescript/bin/tsc --noEmit
npm run lint
```

ผลที่ตรวจรอบนี้: API contract/exporters 81, ML wheel contract/exporter 72, reader 20, web 463/38 files, API legacy focused 156; TypeScript/lint/mypy ผ่าน Counts overlap ห้ามบวกเป็นยอดทั้งโปรเจกต์ Full local ML suite/training/large cohorts ไม่รันเพราะข้อจำกัดเครื่องตาม CLAUDE.md

ยังไม่ได้ตรวจ production build/browser E2E/Docker/live deployment/remote CI ของ patch นี้ อย่ารายงาน production-ready หรือมี API v2 ทำงานแล้ว Runtime/environment hashes สำหรับรายงาน run จริงต้องได้จาก producer ไม่ใช้ checkpoint file hashes นี้แทนโดยไม่มีนิยาม

ก่อนจบรอบถัดไป บันทึก report/ledger ใหม่, actual commands/results, review findings, no-run limitations และ next executable task จากนั้นอัปเดต entry point ใน CLAUDE.md ห้ามทับรายงาน audit/experiment เดิม
