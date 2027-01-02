# S5 runtime follow-up — 7 ตุลาคม 2026

รายงานนี้ต่อจาก S4/S5 checkpoint ก่อนหน้า และเก็บรายงานเดิมไว้เป็นหลักฐานของช่วงที่ตรวจ ไม่แก้ frozen scientific results หรือ calibration. ฐาน checkout คือ `6ae2e4816afe80071d1b60f032d1677facfacee6`, branch `fix/publish-the-tropical-cohort`; งานยังไม่ commit/push/deploy. หลักฐาน machine-readable และ hashes ปัจจุบันอยู่ใน [follow-up checkpoint](2026-10-07-s5-runtime-follow-up.json).

## สิ่งที่ตรวจและแก้เพิ่ม

เพิ่ม `test_run_v2_stream_limit_survives_fastapi_multipart_parsing` สองกรณีใน `services/api/tests/test_demo_security.py`: FastAPI endpoint จริงมี `UploadFile=File(...)` และ `request_json=Form(...)`, รับ multipart stream ที่ไม่มี `Content-Length`. Control ขนาดเล็กผ่าน parser/endpoint และอ่านไฟล์ได้; stream เกินเพดานคืน JSON 413 ก่อนเข้า endpoint และก่อนอ่าน closing chunk. ไม่เปลี่ยน middleware implementation เพราะพฤติกรรมเดิมผ่าน characterization test นี้แล้ว ไม่อ้าง RED→GREEN สำหรับการเพิ่ม coverage นี้.

Read-only reviewer ยืนยันว่าปิดข้อสังเกตเดิมเรื่อง synthetic downstream จับ exception เองได้ ไม่พบ blocker ในขอบเขตนี้. ตัว test ใช้ isolated FastAPI app จึงไม่พิสูจน์ outer middleware/proxy ทั้งหมด; root ตรวจ `main.app` ผ่าน Uvicorn local เพิ่มต่างหากตามหัวข้อด้านล่าง. Reviewer ไม่ได้รัน tests เอง.

Full API Ruff ต่อมาพบ ASYNC240 สองจุดใน `run_v2.py`. สืบต่อพบ lifecycle bugs จริงสองกรณี: temporary root ถูก resolve หลังจอง slot แต่ก่อน `try/finally`, ทำให้ failure ทิ้ง slot ค้าง; staging directory ถูกสร้างก่อน resolve สำเร็จ แต่ยังไม่ assign owner จึงทิ้ง scratch หาก resolve ล้มเหลว. เพิ่ม failure tests แล้วได้ RED สองกรณีตรงสาเหตุ (slot=1 แทน0; scratch เหลือหนึ่ง directory). แก้ root probe ให้อยู่ใน `try` ผ่าน `asyncio.to_thread` และ assign raw stage ก่อน cancellable resolution. Run v2 tests 9 ผ่านหลังแก้; เพิ่ม cancellation test ที่หยุด read-only probe, ยกเลิก coroutine และตรวจ scratch/slot ขณะ probe ยังรอ. Reviewer ไม่พบ blocker; แนะนำให้ยืนยัน worker กลับก่อน test จบ จึงเพิ่ม completion event/await ใน `finally` แล้วตรวจ full suiteใหม่. ลบเฉพาะ empty directory ที่ RED test สร้างหลังตรวจ absolute path อยู่ใน exact pytest test scope.

การ resolve ใน worker ที่ถูก cancel ทำเพียง read-only path probe; การสร้าง stage ยังทำ synchronously เพื่อบันทึก owner ก่อนมี cancellation boundary. Process stop/wait shielding และ cleanup-scope check เดิมยังอยู่. Formatter ปรับ source แล้วตรวจ Python AST เท่ากันก่อน/หลัง ไม่มีการเปลี่ยน allometry. Review นี้ไม่ใช่ adversarial filesystem race/deployment validation.

Chrome ที่ 390×844 พบ navigation เบียดชื่อ logo และตัดคำไม่เหมาะสม. แก้ dashboard layout ให้ mobile มีแถว logo/sign-in และแถวลิงก์ที่ wrap ได้; ตั้งแต่ `sm` กลับเป็นแถวเดียว. ตรวจภาพหลัง build จริงที่ requested viewport 320×844, 390×844 และ 640×900: document client/scroll widths เป็น 310/310, 380/380 และ 630/630 ตามลำดับ ไม่มี page overflow แนวนอนใน form ที่ยังไม่มีผลลัพธ์. ไม่มีหลักฐาน layout ของ result cards/long provenance ใน browser เพราะยังไม่ได้ upload จาก Chrome. คืน viewport override แล้ว.

![Run v2 form at 390px after navigation correction](2026-10-07-s5-mobile-390.jpg)

## ผลทดสอบจริง

ทุก test/build ด้านล่างใช้ dependencies เดิมและรันนอก restricted sandbox; ไม่ติดตั้ง package หรือแก้ lockfile. Sandbox ก่อนหน้าทำให้ Node async filesystem คืน EPERM และ async Python checks ค้าง; แยกเป็นข้อจำกัดการรัน ไม่เรียกว่า source bug.

| Scope | Command / observed result |
| --- | --- |
| API focused หลังเพิ่ม multipart tests | `.venv/Scripts/python.exe -m pytest tests/test_demo_security.py tests/test_run_v2.py tests/test_owned_process.py tests/test_public_deployment_limits.py -q` — 47 passed, 3.15s |
| API full suite ก่อน temporary-path fix | `.venv/Scripts/python.exe -m pytest -q` — 248 passed, 4.08s |
| API full suite สุดท้ายหลัง fix/cancellation test | `.venv/Scripts/python.exe -m pytest -q` — **251 passed, 3.70s** |
| API static checks หลัง fix | Full `ruff check .` ผ่าน; format check สำหรับ source/tests ที่แตะผ่าน; mypy 30 source files ผ่านด้วย `MYPYPATH=D:\Project_Carbon\contracts\python` |
| Web full unit suite หลังแก้ navigation | `npm run test -- --run --maxWorkers=1 --minWorkers=1` — 496 passed / 39 files, 9.50s |
| Web production build หลังแก้ navigation | `npm run build` — exit 0 รวม Next lint/type validation; `/dashboard/run-v2` 7.13 kB, first-load JS 180 kB |
| Prior standalone web TypeScript/lint | ผ่านตาม S5 checkpoint ก่อนหน้า; build รอบนี้ตรวจ type/lint ใหม่ด้วย ไม่อ้างว่า rerun standalone commands รอบนี้ |

Counts overlap ห้ามบวกเป็นจำนวนรวมทั้งโปรเจกต์. Tests เหล่านี้ไม่ใช่ empirical accuracy หรือ target capacity evidence. Vitest แจ้ง CJS Vite Node API deprecation advisory; prior build มี optional `sharp` advisory ไม่มีการติดตั้งเพื่อกลบข้อความเหล่านี้.

## Local HTTP → API → ML CLI → web validator

ใช้เฉพาะ loopback `127.0.0.1:8000` และ production-mode local web `127.0.0.1:3000`; ไม่มี production endpoint, Cloudflare tunnel, Supabase writes หรือไฟล์ผู้ใช้. API process ใช้ demo/Run v2 flags และ throwaway local token ใน environment ของ process เท่านั้น ไม่แก้ `.env`.

Budgets รอบนี้: file limit 1,048,576 bytes, source points 2,000, analysed points 1,000, timeout 30s, demo/general upload caps 5 MB. HTTP body guard ใช้ต่ำสุดของ file caps + 128 KiB overhead. ค่านี้เป็นงบทดสอบที่เลือกให้เล็ก ไม่ใช่ measured capacity.

สร้าง [synthetic cylinder](fixtures/2026-10-07-s5-synthetic-cylinder.ply) 240 points: radius 0.14m, 5 rings, 48 angles ต่อ ring, `z=0.2+0.35*ring`, ASCII PLY double XYZ. Fixture มี comment ว่า software integration fixture; explicit units/axes มาจากวิธีสร้าง ไม่ใช่ metadata ของต้นไม้ภาคสนาม. ไฟล์ 14,870 bytes, SHA-256 `a458e807cc54c1a6864e5037377e865b3692d07745507ba461f2cf5fb1b633d1`.

ส่ง `request_id=run-synthetic-local-check`, units m, XYZ/Z-up, isolated-tree declaration, acquisition/leaf state unknown, opted-in `lower-percentile.v1` datum; ขอ DBH, total height และ observed extent. HTTP 200; Python `parse_run_bundle` ตรวจ request/file/run/snapshot/runtime bindings ผ่าน. เก็บ response จริงไว้ใน [RunBundle](2026-10-07-s5-local-synthetic-run-bundle.json) เป็นไฟล์ใหม่ ไม่แทนผล historical.

| Quantity | Actual response | Scope |
| --- | --- | --- |
| DBH | `28.000000000000014 cm`, provisional | `ESTIMATED_DATUM`, `STEM_CONVENTION_UNVERIFIED` |
| Observed vertical extent | `1.4 m`, provisional | `ANALYSED_POINTS_ONLY` |
| Total height | null, refused | `TOP_COMPLETENESS_UNVERIFIED` |

Execution completed และ completeness refused อยู่ร่วมกันตาม contract เพราะไม่มี requested quantity ใด accepted. ไม่มี carbon/biomass quantity requested หรือ biological aggregate. ไม่ใช่ผล validation กับต้นไม้จริง และไม่ใช้ตัวเลขนี้เป็น marketing claim.

หลัง temporary-path fix restart API local แล้วส่ง fixture/request เดิมซ้ำ: HTTP200, Python binding ผ่าน และชื่อ/status/value ทุก quantity เท่ากับ response แรก. บันทึก [response หลัง fix](2026-10-07-s5-local-synthetic-run-bundle-after-temp-fix.json) แยกไว้ ไม่ทับต้นฉบับ. Run identity ใหม่ `run-7f25310b9ecf4f86aa99f7a04da3b3f4`; ไม่อ้าง repeated synthetic result เป็น non-regression ของ real cohort.

ใช้ `parseRunBundle` TypeScript จาก source เว็บผ่าน existing Vite runtime ตรวจ response นี้กับ request digest และ original fixture bytes ผ่าน; จากนั้นเปลี่ยนหนึ่ง segmentation label ของ copied bundle โดยไม่ rebind แล้ว validator ปฏิเสธตามคาด. เป็น one-off cross-language boundary check ใน Node ไม่ใช่ browser submit/render/export test หรือ browser WebCrypto performance measurement.

ตรวจ TypeScript แบบเดียวกันกับ response หลัง temporary-path fix อีกครั้ง ผ่านทั้ง original bundle และการปฏิเสธ modified snapshot; CLI process exit0. `git diff --check` ตาม configured Windows normalization ผ่าน (มี LF→CRLF advisory). การลอง override `core.autocrlf=false` ชั่วคราวใน command ก่อนหน้านั้นทำให้ CRLF ถูกตีความเป็น trailing whitespace จึงไม่ใช้ผล override เป็น gate; ไม่เปลี่ยน repo config หรือ normalize ทั้ง working tree.

HTTP checks เพิ่มผ่าน Uvicorn + `main.app` จริง:

- ไม่มี token → 401 `Unauthorized`.
- Multipart stream ไม่มี Content-Length, generated file chunks 19×65,536 bytes → 413 `Upload too large`; error response มี `Access-Control-Allow-Origin: http://127.0.0.1:3000`.
- CORS preflight สำหรับ POST/demo-token header จาก local web origin → 200 พร้อม allow-origin ที่ตรงกัน.

นี่พิสูจน์ wiring/error boundary ใน process local นี้ ไม่ใช่ proxy/deployment/load/timeout/memory benchmark. First attempt อ่าน fixture ใน temporary directory เดิมไม่พบและจบก่อนส่ง HTTP; หลังสร้าง fixture ใหม่ที่ path ข้างต้นจึงได้ success ที่รายงาน ไม่ใช้ failed attempt เป็นหลักฐานผ่าน.

## Chrome ที่ตรวจได้และส่วนที่ค้าง

Chrome render route ได้โดยไม่ redirect ไป sign-in; เมื่อไม่มี API config submit disabled. หลัง fresh load ด้วย local runtime handoff URL fragment ถูก scrub และ submit enabled. คลิก submit โดยไม่เลือกไฟล์แสดง `โปรดเลือกไฟล์ PLY`. การเปลี่ยน fragment ใน page ที่ mount อยู่แล้วไม่ได้ใช้แทน fresh page load ใน verification นี้.

File chooser automation รอบก่อนติด ChatGPT Chrome extension ที่ยังไม่เปิด **Allow access to file URLs**. ยังไม่มี file selection/upload, API response rendering หรือ JSON download จาก Chrome. การเปิดสิทธิ์นี้เพิ่ม local-file access ต้องได้รับ explicit confirmation ณ action time ตาม browser tool policy; ไม่ตีความ authorization ตรวจโปรเจกต์เป็น permission ข้อนี้. ขอ confirmation แล้ว แต่ยังไม่ได้รับคำตอบ/เปลี่ยน permission. วิธีเปิดเอง: chrome://extensions → Details ของ ChatGPT browser extension → Allow access to file URLs.

**S5 ยังไม่ complete.** งานค้างเฉพาะ browser file/response/export chain และ result layout/error flows; API/raw-body multipart review gap ปิดแล้ว. S6 durable user ownership/retrieval, retention/restart/capacity และ M5 independent final validation ยังแยกกันและยังไม่มีหลักฐานใหม่. ยังไม่ train/cohort/full ML/Docker/remote CI หรือ deploy ใน follow-up นี้.

ขั้นถัดไป: ใช้ fixture ข้างต้นกับ local test API, ตรวจ missing declarations → scientific refusal rendering → export bundle/request/file identity → clear stale result เมื่อเปลี่ยน input และตรวจ mobile result. หาก browser permission ยังไม่ได้รับ ให้รายงาน blocker โดยไม่สร้าง fake accepted result หรือเพิ่มช่องทางทดสอบลง product UI เพื่อข้ามข้อจำกัดเครื่องมือ.

เมื่อจบรอบหยุด local API/web process ที่เปิดทดสอบแล้ว; รอบถัดไปต้องเปิดใหม่ด้วย test flags/budgets ด้านบน. ไม่มี `.env`, extension permission หรือ production configuration ถูกเปลี่ยน.

Post-stop HTTP probe ครั้งแรกจบด้วย ConnectTimeout จึงไม่ใช้เป็นหลักฐานว่าไม่มี listener; ตรวจ Windows TCP listener enumeration นอก sandbox ต่อแล้วไม่มี listener ที่ port8000/3000.
