# S4 สถานะจริงและ request-body guard — 7 ตุลาคม 2026

## S4 มีอยู่แล้วใน checkout

การตรวจต่อจาก S3 พบว่ารายงานก่อนหน้าระบุว่า S4 ยังไม่มี ซึ่งไม่ตรงกับไฟล์ใน checkout: มี CLI ที่ `services/ml/pipeline/run_cli.py`, endpoint `POST /api/v1/runs/analyze`, service `services/api/app/services/run_v2.py` และ process owner ใน `services/api/app/services/owned_process.py` อยู่แล้ว

API ใช้ executable path ที่กำหนดไว้กับ argv โดยไม่ผ่าน shell, สร้าง staging directory ที่ service เป็นเจ้าของ, คำนวณ file hash/request binding เอง, parse และ validate `RunBundle` ก่อนตอบกลับ และหยุด/รอ owned process ก่อน cleanup หรือคืน analysis slot route ต้องเปิดทั้ง `TREEQ_RUN_V2_ENABLED` กับ demo mode และปิดโดย default

ผลลัพธ์เป็น bundle ใน response ของ request เดียวเท่านั้น หลังจบ request staging ถูกลบ ไม่มี authenticated user owner, durable run table/store หรือ `GET` สำหรับกู้รายงานภายหลัง จึงห้ามเรียกว่า persisted/replayable report และห้ามให้หน้าเว็บแสดงว่าผลถูกเก็บบน server S4 ที่มีอยู่ไม่เปลี่ยน legacy API ซึ่งยังวิเคราะห์ plot ผ่าน pipeline เดิม

ต่อมาเพิ่ม S5 foundation ใน `apps/web/src/lib/run-contract.ts` และ `apps/web/src/lib/api.ts`: `parseRunBundle` ตรวจ report/input binding, canonical snapshot/protocol/runtime identity, source refs, labels/source-index mapping และ manifest; `analyzeIsolatedTree` ส่ง multipart ผ่าน API transport เดิมแล้ว validate ก่อนคืนผล จากนั้นเพิ่ม `/dashboard/run-v2` แยกจาก legacy viewer มี declaration form, result/provenance view และ validated RunBundle JSON export; UI ยังไม่ผ่าน browser/runtime test จึงยังถือเป็น implementation ระหว่างตรวจ ไม่ใช่ production-ready

## ผลทดสอบ S4 ที่มีหลักฐานก่อน guard ล่าสุด

จาก tool output ของรอบก่อนใน checkout นี้:

| Scope | ผล | ขอบเขต |
| --- | --- | --- |
| ML CLI + isolated protocol + bounded reader (`tests/test_run_cli.py`, `tests/test_isolated_tree_protocol.py`, `tests/test_point_cloud_input.py`) | 46 passed | synthetic/software behavior; ไม่มี cohort/accuracy evidence |
| API run route + process owner + deployment limits (`tests/test_run_v2.py`, `tests/test_owned_process.py`, `tests/test_public_deployment_limits.py`) | 28 passed | รวม tiny real CLI → API; verified refusal ถูกส่งกลับเป็น bound bundle |

ตัวเลขนี้ overlap กับ S2/S3 และ regression ที่รายงานแยก ห้ามบวกเป็นยอดรวม และเป็นผลก่อน request-size guard ที่บันทึกด้านล่าง

## ปัญหาและ guard ที่เพิ่ม

`UploadFile`/`Form` ถูก parse โดย FastAPI ก่อนเข้า endpoint body ดังนั้น service ตรวจขนาดไฟล์หลัง multipart ถูกอ่าน/spool แล้ว เพดาน file เดิมจึงไม่ได้จำกัด request body ที่มาถึง parser การแก้ล่าสุดใน `services/api/app/core/demo_security.py` ทำสิ่งต่อไปนี้กับ `/api/v1/runs/analyze`:

- ตรวจ demo/Run v2 feature gates ก่อนอ่าน request body
- ปฏิเสธ `Content-Length` ที่ผิดรูปหรือซ้ำด้วย 400 และค่าที่เกินเพดานด้วย 413 ก่อนเรียกแอปด้านใน
- คำนวณ body limit จากเพดานไฟล์ที่ต่ำสุดของ Run v2/API/demo บวก multipart overhead 128 KiB
- ห่อ ASGI `receive` และนับ bytes จริงเมื่อไม่มีหรือไม่ตรง `Content-Length`; เมื่อเกินจะยก `HTTPException(413)` ซึ่ง middleware ภายใน FastAPI ควรแปลงเป็น response 413
- file-size check เดิมใน service ยังอยู่เป็น defense-in-depth

เพิ่ม tests สำหรับ endpoint ที่ปิด, declared oversize, malformed/duplicate `Content-Length` และ streaming body เกิน limit. เมื่อรันนอก sandbox `tests/test_demo_security.py` ผ่าน **17 tests** และชุด `test_demo_security.py`, `test_run_v2.py`, `test_owned_process.py`, `test_public_deployment_limits.py` ผ่าน **45 tests / 2.79s**. คำสั่งเดิมใน sandbox เคยค้างแม้ async liveness test และ `asyncio.sleep(0)`; ผลล่าสุดนี้มาจากการรันนอก sandbox ไม่ได้เปลี่ยนโค้ดหรือ dependencies

Static checks หลังจัดรูปแบบ API source: Ruff check/format ผ่านสำหรับ `demo_security.py`/`test_demo_security.py`, mypy ผ่าน 30 API source files เมื่อตั้ง `MYPYPATH=D:\Project_Carbon\contracts\python`, `git diff --check` ผ่าน (มี Git แจ้ง line-ending conversion ตาม Windows config) Default mypy command ก่อนตั้ง MYPYPATH หา `treeq_contracts` ไม่พบ; ห้ามสรุปเป็น source type error. S5 หลังรันนอก sandbox: web full TypeScript, `npm run lint`, `npm run build` ผ่าน และ full Vitest ผ่าน 496 tests/39 files; ใน sandbox Node async `realpath` คืน EPERM แม้กับ source path จึง test collection ไม่เริ่ม. Chrome route `/dashboard/run-v2` render ได้โดยไม่ login และแสดง submit disabled เมื่อไม่มี API config; ยังไม่มี API/browser submit, refusal/export หรือ responsive verification

Fresh read-only static review ไม่พบ blocking finding reviewer เห็นว่า feature gate/content-length/stream-count logic ถูกวางก่อน FastAPI multipart parsing อย่างถูกชั้น ข้อสังเกตระดับต่ำคือ streaming test ใช้ downstream จำลองที่จับ `HTTPException` เอง จึงควรเพิ่ม FastAPI multipart integration test ให้ยืนยัน response boundary จริง การรีวิวนี้ไม่ใช่ผลรัน test

## ขั้นถัดไป

1. เพิ่ม FastAPI multipart integration test ที่ผ่าน middleware จริงและตรวจว่า body เกินเพดานจบด้วย HTTP 413; ชุด unit ปัจจุบันผ่าน 45 tests แต่ยังมี downstream จำลอง
2. ปิด S5 ด้วยการคืน dependency/runtime สำหรับ browser tests, เปิดหน้า `/dashboard/run-v2` ด้วย backend ที่เปิด feature flag ใน environment ทดสอบ, ตรวจ form/refusal/export/disabled endpoint และแก้ผลจริงก่อนเรียก S5 complete
3. วาง S6 durable owner-bound retrieval, restart/retention และ measured target capacity แยกจาก demo route; ยังไม่มีต้นทุน/infra หรือข้อมูล capacity ที่รองรับ production claim
4. M5 ต้อง freeze independent final split ก่อน validation; Demol/Cameroon/Wan เป็น development evidence แล้ว

ไม่แก้ allometric coefficients, frozen evidence, historical reports, deploy หรือ GitHub ในรอบนี้
