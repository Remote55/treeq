# ส่งต่อ TreeQ ให้ Claude — checkpoint 7 ตุลาคม 2026

## เริ่มตรงนี้

**S1–S4 มี implementation และ S5 Web UI มี first implementation ใน working tree; S5 ยังไม่ verified/complete** อย่าสร้าง contract/reader/producer/CLI/API ซ้ำ และอย่าเข้าใจว่า v2 เปิดใช้งานบน deployment หรือเก็บ report ถาวรแล้ว Legacy API ยัง dispatch plot `pipeline.main process`

อ่านก่อนแก้:

1. [Runtime follow-up ล่าสุด](../audits/2026-10-07-s5-runtime-follow-up.md), [hashes ปัจจุบัน](../audits/2026-10-07-s5-runtime-follow-up.json) แล้วอ่าน [Implementation/test/review S3](../audits/2026-10-07-s3-implementation-report.md)
2. [S4 discovery, status และ request-size guard](../audits/2026-10-07-s4-status-and-guard.md)
3. [S3 criteria](../ml/ISOLATED_TREE_PROTOCOL_V1.md), [S3 ledger](../audits/2026-10-05-s3-ledger.md), [checkpoint hashes](../audits/2026-10-07-s3-verification.json)
4. [S5 browser-boundary verification checkpoint](../audits/2026-10-07-s5-browser-boundary-verification.json)
5. [Run v2 contract](../../contracts/RUN_V2.md), [bounded input policy](../ml/POINT_CLOUD_INPUT_V2.md)
6. [แผน S1–S6/M5](../superpowers/plans/2026-09-13-treeq-next-implementation.md), [architecture/scientific policy](../superpowers/specs/2026-09-11-treeq-evidence-workbench-design.md)
7. [PROJECT_SPEC](../PROJECT_SPEC.md) สำหรับระบบเดิม; master spec เก่า โดยเฉพาะ database/queue/deployment ให้ตรวจโค้ดและ checkpoint ปัจจุบันเมื่อขัดกัน

Historical plans/reports ไม่เขียนทับเพื่อแก้วันย้อนหลัง รายงาน 4 ต.ค. ที่บอก S3 ยังไม่เริ่มเป็นสถานะขณะนั้น; S4/S5 checkpoint ก่อน follow-up เป็นหลักฐานช่วงก่อนเพิ่ม multipart integration/HTTP checks/mobile fix ใช้ follow-up ใหม่สำหรับ current hashes/status

## Working tree และ Claude branch

`D:\Project_Carbon`, branch `fix/publish-the-tropical-cohort`, HEAD `6ae2e4816afe80071d1b60f032d1677facfacee6` เป็น dirty checkout มี M0/M1/S1/S2/S3 และ API/web fixes **ยังไม่ commit/push/deploy** ดู `git status --short`/diff และเทียบ checkpoint ก่อนแก้ ห้าม reset/clean/pull/checkout ทับงานค้าง

GitHub ที่อ่านจริง 7 ต.ค.: main `a7808f1816fd513e4355abe8374118a86b889864`, ไม่มี open PR Remote Claude branch `claude/kind-noether-syenrm` head `165b80482aa4ca6d05bbefe1f6a64a91971afbfe` diverged ahead 5 / behind 7; เป็น alternate S1 เมื่อ 13 ก.ย. ใช้ `packages/run-contract` ที่ไม่ตรง local `contracts/python/treeq_contracts` และยังไม่ wired

Codex อ่าน handoff/models ของ branch นั้นแล้ว **ไม่ merge incompatible schemas** และไม่ใช้ old Claude test counts เป็นหลักฐานของ local checkout เก็บ remote branch เดิม อย่า cherry-pick ทั้ง branch โดยเดาว่าสอง package คืออันเดียวกัน

Original checkout ยังไม่ integrate main ทุก patch Cleanup worktree `.worktrees/github-pr-cleanup-20260921` เป็นคนละงาน CI ของ cleanup ไม่รับรอง current dirty implementation ถ้าจะ publish ให้ preserve งานสองฝั่งและตรวจ final integrated revision ใหม่ตาม [cleanup report](../audits/2026-09-21-github-cleanup.md)

## สิ่งที่มีจริง

- `contracts/python/treeq_contracts`: request/report models, canonical digests, scalar/browser parity, publication validation, requested dependency closure; shared corpus 62 cases
- `pipeline/io/point_cloud.py`: bounded ASCII PLY, float64 metres, request axes/datum, source-row mapping, rejected counts, deterministic sampling/lineage
- `pipeline/protocols/isolated_tree.py`: `analyze_isolated_tree(cloud, request, run_id=..., runtime=..., config=...)` คืน `IsolatedTreeResult(report, snapshot, labels, source_indices)`
- `qsm.measure_dbh_candidate`: raw un-clipped candidate/fit diagnostic; old wrappers/fitter/allometric numbers ไม่เปลี่ยน
- Legacy API worker permit ownership และ readiness single-flight/backoff แก้แล้ว; web invalid-successful-payload copy ตรงสาเหตุ

**S3 status ceiling:** DBH/observed extent provisional เท่านั้น; total-tree height refused; density/AGB/BGB/C/CO2 unsupported/null พร้อม dependency reasons ไม่มี aggregate สำเร็จ Snapshot อยู่ใน memory พร้อม `persisted=false`; hash reference เป็น identity ไม่ใช่ retrieval URL RuntimeIdentity ที่ unknown ต้อง null+reason ไม่แต่ง revision/digest

S3 tests ใช้ analytic cloud เล็ก ตรวจ software behavior ไม่ใช่ field accuracy ไม่ใช้ Demol/Cameroon/Wan development evidence แทน validation protocol ใหม่

## S4 ที่มีอยู่จริงและขอบเขต

มี `services/ml/pipeline/run_cli.py`, `services/api/app/api/v1/runs.py`, `services/api/app/services/run_v2.py` และ `services/api/app/services/owned_process.py` อยู่แล้ว CLI ใช้ RunRequest จริง เรียก S2/S3 และ bind bundle กับ run/input/runtime; API เรียก executable ด้วย argv, รับรอง output ก่อนตอบ และหยุด/รอ process ที่เป็นเจ้าของก่อน cleanup/คืน slot

การทดสอบก่อนการแก้ raw-body guard: ML `tests/test_run_cli.py`, `tests/test_isolated_tree_protocol.py`, `tests/test_point_cloud_input.py` รวม **46 passed**; API `tests/test_run_v2.py`, `tests/test_owned_process.py`, `tests/test_public_deployment_limits.py` รวม **28 passed** มีกรณี tiny real CLI scientific refusal วิ่งผ่าน API เป็น bound bundle ที่สมบูรณ์ (scientific refusal ไม่ใช่ HTTP failure) Counts มี overlap กับ test groups อื่น ห้ามบวกเป็นจำนวนรวม

ข้อจำกัดของ v2 ที่ต้องแสดงใน UI: `TREEQ_RUN_V2_ENABLED` และ `TREEQ_DEMO_MODE` default false; route ใช้ demo token, ส่ง bundle กลับ inline และลบ staging เมื่อ request จบ ไม่มี user-owned durable store/GET retrieval, ไม่มี capacity หรือ deployment evidence และ legacy route ยังไม่เปลี่ยน หน้า `/dashboard/run-v2` เพิ่มแล้ว; test/build/browser evidence และขอบเขตที่ยังไม่ได้ตรวจอยู่ใน S5 ด้านล่าง

ระหว่างต่อพบ multipart ถูก parse/spool ก่อน route `UploadFile` จะตรวจ file limit จึงเพิ่ม middleware guard ก่อน parser: endpoint ที่ปิดคืน 404 โดยไม่อ่าน body, `Content-Length` ซ้ำ/ผิดรูป reject, oversize ปฏิเสธก่อน parser และ body แบบไม่มี length ถูกนับตาม chunks; cap รวมมี multipart overhead allowance 128 KiB ส่วน file cap จริงยัง enforce ที่ service ชั้นในด้วย Follow-up เพิ่ม real FastAPI multipart parser test สองกรณีปิด reviewer gap แล้ว API focused **47 passed**, guard file มี19 tests และ full API suite หลัง temporary-path fix **251 passed/3.70s** นอก sandbox. แก้ temporary-root failure ที่ทิ้ง slot และ staging resolve failure ที่ทิ้ง scratch ด้วย RED→GREEN; raw stage ถูก assign ก่อน await และ cancellation test คืน slot/cleanup แล้ว. Full Ruff/mypy30 ผ่าน. Root ตรวจ Uvicorn/main.app จริงด้วย generated streamed oversize ได้413 พร้อม CORS; reviewer ไม่ได้รันเอง ดูคำสั่ง/scopeในรายงานใหม่

## S5 Web first implementation และข้อจำกัดตรวจ

มี client foundation และหน้าใช้งานแรกแล้ว: `apps/web/src/lib/run-contract.ts` เพิ่ม `parseRunBundle` ที่ตรวจ report + expected request/file identity + snapshot/protocol/source refs + labels/source-index mapping + runtime manifest; `digestBytes` ใช้ raw bytes SHA-256 แยกจาก canonical JSON digest ส่วน `apps/web/src/lib/api.ts` เพิ่ม `analyzeIsolatedTree` ที่ใช้ `api.upload` เส้นทาง trusted-origin/demo-token เดิมและ validate ก่อนคืนผล

เพิ่ม synthetic refusal fixture tests ใน `run-contract.test.ts` และ API transport tests ใน `api.test.ts`; full web test suite ปัจจุบันผ่าน **496 tests / 39 files** เมื่อตรวจนอก sandbox

แก้ exact-key edge ด้วย `Object.hasOwn` และเพิ่ม contract regression test. เพิ่ม `src/lib/run-v2-request.ts` สำหรับประกอบ request จาก declaration เท่านั้น และ route `/dashboard/run-v2` แยกจาก legacy viewer: ต้องยืนยัน units, XYZ/Z-up, ต้นไม้เดี่ยว และ datum; เลือก quantity ได้; result แสดง execution/completeness/status/reasons/diagnostics/provenance และดาวน์โหลด validated bundle เดียวกับที่ render. เปิด route เป็น public exact-match เพื่อให้ demo launcher ส่ง runtime handoff เข้าได้; routes ลูกยัง protected. หน้าแจ้งชัดว่าไม่มี durable storage และ biomass/density/carbon ยัง unsupported; ไม่มี preview ที่ทำให้เข้าใจว่าเป็นผล segmentation

Standalone TypeScript/lint ผ่านใน S5 checkpoint ก่อนหน้า; follow-up หลังแก้ mobile navigation รัน full web suite **496 tests/39 files/9.50s** และ `npm run build` exit0 ใหม่ รวม Next lint/type checks. ใน sandbox Node async `realpath` คืน `EPERM` แม้ source file; นอก sandboxทำงานได้โดยไม่ติดตั้ง/แก้lockfile. Chromeยืนยัน public route, no-API disabled, fresh local handoff scrub/enabled และ missing-file error. Formที่320/390/640pxไม่ล้นแนวนอนและnavigationอ่านได้หลังแก้. Rootส่ง synthetic cylinder240points ผ่าน HTTPไปlocalAPIจริง เก็บ [actual RunBundle](../audits/2026-10-07-s5-local-synthetic-run-bundle.json), ตรวจPythonbindingและTypeScriptvalidatorแล้ว: DBH/extent provisional, total height refused/null; alteredsnapshotถูกreject. **ไม่ได้ upload/render/export จาก Chrome**: automationติดextensionที่ไม่ได้เปิดAllow access to file URLs. ขอpermissionก่อนเพิ่มlocal-file accessแล้ว ยังไม่มีคำตอบ/ยังไม่เปลี่ยนสิทธิ์. API/Nodechecksไม่ใช้แทนbrowserflowหรือempiricalaccuracy

งานต่อคือปิด verification ของหน้า/flow v2 ที่เพิ่มแล้ว โดยอ่าน helper `apps/web/src/lib/api.ts`, validator `apps/web/src/lib/run-contract.ts` และ `apps/web/src/components/run-v2/run-workbench.tsx` ก่อน ห้ามสร้างหน้า/API ซ้ำ ห้ามใช้ legacy `analyzePointCloud` เพื่อแสดงเป็น Run v2 และห้ามเชื่อ response เพียงเพราะ HTTP 200

- รับเฉพาะ `.ply` ตาม bounded reader ปัจจุบัน; ให้ผู้ใช้ระบุ units, axis/datum policy และ quantity ที่ขอ ห้ามเดาหน่วยหรือ datum
- ส่ง request ด้วย `analyzeIsolatedTree`; อย่าสร้าง transport/token/origin logic ซ้ำ ตัว helper คืนเฉพาะ `RunBundle` ที่ `parseRunBundle` ผูกกับ request digest, original file hash, run ID, snapshot/protocol/runtime refs แล้ว
- render status/reason จาก allowlist: DBH/observed extent provisional; total-tree height refused; AGB/BGB/C/CO2 unsupported/null; ไม่มี accepted biological totals, carbon credits หรือผลจากข้อมูล fixture
- JSON export ต้องเป็น bundle เดียวกับที่ตรวจและแสดง พร้อมเตือนว่าการตอบกลับนี้ยังไม่ถูกเก็บถาวรบน server และไม่มีการกู้ report หลัง request
- ถ้า backend flag ปิด/ตอบ 404 ให้บอกว่า demo endpoint ยังไม่เปิด ห้ามตกไปเรียก legacy carbon endpoint แบบเงียบ ๆ
- ใช้ผล full suite, typecheck, lint และ build ที่ผ่านแล้วเป็น baseline; เพิ่ม/รัน browser interaction tests สำหรับ form validation, API-disabled, refusal response และ export identity โดยใช้ synthetic fixture กับ test API เท่านั้น ห้ามอ้าง browser E2E จาก unit tests
- มี read-only review ยืนยันว่า exact public route `/dashboard/run-v2` แก้ demo launcher handoff ได้ โดย nested routes ยัง protected; full web suite ที่มี middleware/runtime regression ผ่านแล้ว
- หน้า/form mobile ตรวจแล้ว แต่ยังต้อง verify browser file selection/request/refusal/export และ mobile result layout กับ local API. ใช้ [synthetic fixture](../audits/fixtures/2026-10-07-s5-synthetic-cylinder.ply) เท่านั้นและขอ explicit browser permission หากยังไม่มี; อย่าส่งไฟล์ผู้ใช้หรือใช้ production endpoint ห้ามเพิ่มช่องทางปลอมใน product UI เพื่อข้าม tool permission

หลัง S5 ค่อยวาง S6 สำหรับ user ownership/durable retrieval และวัด target capacity/restart/failure lifecycle ถ้าต้องแก้ API persist ต้องเลือก storage หลังยืนยันงบของนักศึกษาและ retention policy; ห้ามใช้ segmented TTL artifact store เป็นรายงานถาวรหรือเปิด DB/queue โดยไม่มี design รองรับ M5 ต้อง freeze independent split ก่อน final validation; Demol/Cameroon/Wan เป็น development evidence แล้ว

## คำสั่งตรวจแบบเบาที่รันจริง

ใช้ env ที่มีอยู่ ไม่ติดตั้ง dependencies จาก network เพียงเพื่อให้ test ดูผ่าน และอย่าตั้ง global environment ทับค่าเดิม

```powershell
# D:\Project_Carbon
git status --short
git diff --check
services/api/.venv/Scripts/python.exe -m pytest -q -o addopts='' scripts/tests/test_export_analysis_contract.py scripts/tests/test_run_contract.py scripts/tests/test_export_run_contract.py
services/api/.venv/Scripts/python.exe scripts/export_analysis_contract.py --check
services/api/.venv/Scripts/python.exe -m scripts.export_run_contract --check
services/ml/.venv/Scripts/python.exe -m pytest -q -o addopts='' scripts/tests/test_run_contract.py scripts/tests/test_export_run_contract.py

# D:\Project_Carbon\services\ml -- targeted synthetic tests only
.venv/Scripts/python.exe -m pytest -q -o addopts='' tests/test_isolated_tree_protocol.py tests/test_point_cloud_input.py tests/test_single_tree.py tests/test_canopy_height_model.py tests/test_carbon_validation_note.py
.venv/Scripts/ruff.exe check pipeline/ training/ scripts/ tests/ ../../scripts/*.py ../../scripts/tests/ ../../contracts/python/treeq_contracts/
.venv/Scripts/ruff.exe format --check pipeline/protocols/isolated_tree.py tests/test_isolated_tree_protocol.py

# D:\Project_Carbon\services\api
.venv/Scripts/python.exe -m pytest -q -o addopts='' tests/test_legacy_assessment.py tests/test_legacy_analysis_contract.py tests/test_analyze_schema_tracks_pipeline.py tests/test_upload_analyze.py tests/test_species_selection.py tests/test_analysis_concurrency.py tests/test_segmented_cloud_store.py tests/test_segmented_cloud_endpoint.py tests/test_pipeline_readiness.py
.venv/Scripts/mypy.exe app
.venv/Scripts/ruff.exe check .

# D:\Project_Carbon\apps\web
npm run test -- --run --maxWorkers=1 --minWorkers=1
npx tsc --noEmit
npm run lint
```

ผล checkpoint S3 ก่อน follow-up: web476/38files, APIfocused171/9files+mypy27, APIcontract/exporters89, MLinstalled-wheel80, MLcombined106/5filesรวมS3alone17 TypeScript/lint/Ruff/driftผ่าน. ผลใหม่ API251/Web496/build/localruntime/mobileform อยู่ในfollow-upข้างต้น **ห้ามบวกcountsเป็นยอดโปรเจกต์** ยังไม่ได้browserupload/export/fullML/cohort/train/Docker/remoteCIใหม่

ML ใช้ normal wheel ใหม่ `scratch/s3-wheels/treeq_contracts-2.0.0-py3-none-any.whl` SHA `3baffe099a0d84326c01346ff0c9d3463ef1b659aabe2d243b328b670fa99382` และ installed module hashes ตรง source API ใช้ editable source ถ้าแก้ package ให้ rebuild/install wheel ใน ML แล้วตรวจ parity/import อีกครั้ง อย่าทับ old S1 wheel/report

## Review และขอบเขตที่ยังไม่รับรอง

Fresh reviewer: APPROVE_WITH_MINOR, ไม่มี Critical/Important ใน declared scope พบหนึ่ง config lower-bound mismatch ที่ root แก้พร้อม RED→GREEN + focused GREEN suiteแล้ว Review ไม่รับรอง scientific accuracy/thresholds/capacity/persistence/production behavior ไม่ใช่ review ทุกบรรทัดของ historical repo

คำสั่งตรวจรอบแรกบางอันผิด working directory หรือ Vitest watch mode; rerunถูกscopeผ่านตามรายงาน ไม่ใช้ invocation fail เป็นหลักฐาน success Automatic approval review รอบก่อนติด account limit; รอบ7ต.ค. ผ่าน normalapprovalแล้ว ไม่ bypass policy

## Prompt ให้ Claude ทำต่อ

> ทำต่อ TreeQ ใน D:\Project_Carbon ตาม CLAUDE.md, docs/handoffs/2026-10-07-claude-continuation.md และ docs/audits/2026-10-07-s5-runtime-follow-up.md/JSON อ่านPROJECT_SPEC ตรวจgitstatus/diff/hashและรักษางานdirtyทั้งหมด S1–S5มีimplementationจริงแล้ว ไม่สร้างซ้ำ. API full 251 / focused ก่อน temporary-path fix 47, Web496/39และproductionbuildผ่าน; multipartreviewgapปิดแล้ว. LocalHTTP→API→ML CLIและTypeScriptbundlevalidatorตรวจผ่าน แต่Chromeยังไม่ได้file/upload/refusal/exportเพราะextensionขาดAllow access to file URLs; ต้องมีexplicitpermissionก่อนเพิ่มสิทธิ์ ห้ามbypass. เริ่มverifybrowserflowด้วยdocs/audits/fixtures/2026-10-07-s5-synthetic-cylinder.plyและlocaltestAPI รวมmissingdeclarations/exportidentity/staleresult/mobile result. Formmobile320/390/640ตรวจแล้ว. ห้ามmergealternateClaudecontractโดยไม่เทียบ ห้ามเดาmetadata/fakeacceptedcarbon; numericalallometry/frozenevidence/reportเดิมห้ามทับ. ใช้SubAgentได้กับตรวจอิสระและread-onlyfinalreview ไม่fullML/train/cohort/Dockerbuildโดยไม่มีเหตุผล. บันทึกผลจริงเพิ่มรายงานใหม่ อัปเดตCLAUDE.md S6durableownership/retention/capacityและM5independentvalidationยังไม่มีหลักฐาน ห้ามอ้างproduction-ready
