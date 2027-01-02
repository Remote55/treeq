# M0 implementation follow-up — 12 September 2026

รายงานใหม่ต่อจาก audit 10–11 กันยายน โดยเก็บรายงานและผลทดลองต้นฉบับไว้เหมือนเดิม ฐาน commit คือ `6ae2e4816afe80071d1b60f032d1677facfacee6`; การแก้ไขอยู่ใน working tree ยังไม่ deploy หรือ push

## สิ่งที่แก้จริง

| Boundary | พฤติกรรมหลังแก้ | ขอบเขตหลักฐาน |
|---|---|---|
| API credentials/auth redirects | อ่านและส่ง Supabase bearer เฉพาะ configured trusted origin; runtime demo handoff ไม่ได้สิทธิ์ session; callback/login จำกัด return path | fake session/fetch และ route tests ไม่มีการส่ง token จริงไปทดสอบ |
| Browser PLY | จำกัด bytes/header/count ก่อน allocation; ไม่สร้างพิกัดศูนย์จาก invalid/nonfinite data; class ที่ผิดรูปไม่ถูก wrap เป็น wood | allocation spies และ tiny ASCII/binary fixtures |
| CHM/ground histogram | ตรวจ finite values, dimensions และ grid/bin budget ก่อนสร้าง array; valid small-cloud algorithms เดิม | targeted Python tests ไม่มี training หรือ full pipeline benchmark |
| Viewer async state | file/species/reset/unmount ยกเลิกและ invalidate ผลเดิม; delayed completion ไม่ทับ input ใหม่ | actual page handlers ผ่าน hook harness; ไม่ใช่ browser E2E |
| Segmented artifact store | persisted wall-clock expiry ใช้ข้าม restart; refuse untracked/corrupt/orphan artifacts; reconcile disk entries | fake-clock/temp-directory tests รวม Windows locked-file cleanup |
| Visible claims | ไม่สัญญาว่าจะได้สี/segmentation ทุกครั้งที่กดวิเคราะห์; species คือ catalogue estimate ไม่ใช่ density ที่วัดจากต้นนี้ | source review และ existing stage render tests |

## ผลตรวจที่ได้จริง

- **Web integrated M0:** 178 tests / 13 files passed, 4.57 s, 11 กันยายน 22:45:58 เวลาไทย (`vitest run ... --maxWorkers=1 --minWorkers=1`). ครอบคลุม parser/upload/frozen/demo/client/auth/viewer lifecycle และ truth semantics
- **Viewer-stage follow-up:** 3 tests passed, 12 กันยายน 15:35; แก้คำอธิบายหลัง final source review
- **API:** `python -m pytest tests/test_segmented_cloud_store.py tests/test_segmented_cloud_endpoint.py tests/test_upload_analyze.py -q --no-cov` → **33 passed**, 0.46 s, 11 กันยายน หลัง approval quota reset; HTTP tests mock ML subprocess
- **ML:** implementer รันเฉพาะ CHM และ `TestGroundDatum`, `TestGroundDatumAllocation`, `TestRefusals` → **59 passed**, 6.75 s, `--no-cov --tb=short -q -W error`; root และ reviewer อ่าน diff เพิ่ม ไม่ได้รัน full ML suite ซ้ำ
- **12 กันยายน:** `tsc --noEmit`, `next lint`, Ruff เฉพาะ store/test และ `git diff --check` ผ่าน; `sync_truth.py --check` และ `judge_demo_manifest.py check` ตอบ `status: ok`

รอบย่อยก่อนหน้า overlap กับ integrated tests จึงไม่บวกเป็นยอด tests ใหม่ ทุก fixture เป็นข้อมูลทดสอบด้าน software correctness ไม่ใช่ต้นไม้ที่ใช้วัด scientific accuracy

หลักฐาน red ก่อนแก้มี auth/redirect, PLY, spatial allocation และ viewer lifecycle ส่วน store expiry ใช้ repro ที่บันทึกใน audit เดิม ไม่อ้างว่าทุก case ใหม่เคยรัน red แยกก่อนแก้

## Review และข้อจำกัด

root ตรวจ integration; reviewers ตรวจ API store และ ML spatial guards ข้อเสนอแก้ metadata overflow/Windows cleanup ถูกนำไปแก้แล้ว Final review อีกตัวตรวจได้บางส่วนก่อน usage limit และแจ้ง viewer-stage claim ที่แก้ใน follow-up นี้ จึงไม่อ้างว่าได้รับ independent review ครบทั้ง branch

สิ่งที่ **ยังไม่ใช่ผลสำเร็จของ M0**:

- ไม่ได้วัดความแม่นยำใหม่ ไม่ได้เปลี่ยน Chave/sampling หรือ promote PointNet++
- ไม่ได้รัน production build, browser E2E, Docker build หรือ deploy หลัง patch นี้
- ยังไม่มี full process memory/disk quota, streaming ingress admission, owner-bound artifacts หรือ durable RunReport
- Store ยังใช้ TTL 30 นาทีและ cap 32 entries; eviction ทำให้ไฟล์หายก่อน TTL ได้ ไม่ใช่ research archive และไม่ใช่ distributed atomic quota
- Spatial helper refusal ยังอาจเป็น pipeline error ผ่าน API; typed scientific refusal/input protocol เป็นงานถัดไป
- Endpoint ปัจจุบันยังเป็น plot pipeline; M2 isolated-tree dispatch ยังไม่เชื่อม
- `judge_demo_manifest.py check` เปรียบเทียบ committed revisions เท่านั้น จึงไม่ยืนยันว่า frozen demo ตรงกับ working-tree patch นี้ เมื่อ commit การเปลี่ยน pipeline ต้องสร้างหลักฐาน demo รุ่นใหม่ก่อนเผยแพร่ โดยเก็บรายงานเดิมไว้

งานถัดไปคือ M1a: ทำให้ transport contract เดิมไม่ drift ระหว่าง Python/TypeScript และไม่ตีความข้อมูลที่ขาดเป็นศูนย์ ก่อนเชื่อม RunReport/protocol ใหม่ตาม [design](../superpowers/specs/2026-09-11-treeq-evidence-workbench-design.md)
