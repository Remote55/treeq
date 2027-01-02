# GitHub cleanup และบันทึกส่งต่อ — 21 กันยายน 2026

## ผลงานและขอบเขต

รวม PR ที่ค้างของ `Remote55/treeq` ครบ 2 รายการ โดยตรวจและแก้ข้อผิดพลาดก่อน merge ผ่าน authenticated GitHub CLI ใช้ expected head SHA ไม่ใช้ admin bypass หรือ force push

| PR | ผล | Merge commit |
| --- | --- | --- |
| [#75 — แก้ repository slug ในเอกสาร](https://github.com/Remote55/treeq/pull/75) | MERGED, 2026-09-20 18:12:09 UTC | `36185a702900fca974e6744617a37acd204bf591` |
| [#76 — รายงาน tropical cohort พร้อมขอบเขตหลักฐาน](https://github.com/Remote55/treeq/pull/76) | MERGED, 2026-09-21 02:03:17 UTC | `a7808f1816fd513e4355abe8374118a86b889864` |

ตรวจหลัง merge เวลา 09:03 น. Asia/Bangkok: ไม่พบ open PR หรือ open issue ใน repository นี้ ไม่ได้หมายความว่า roadmap เสร็จหรือไม่มีข้อบกพร่องอื่น

## สิ่งที่แก้ก่อนรวม #76

- แสดง Cameroon cohort ให้ครบ: harvested 61 ต้น, วัดได้ 60, ผ่าน gate 27, ถูกปฏิเสธ 33
- Ungated DBH MAE `11.254575 cm` เป็นค่าเฉลี่ยความคลาดเคลื่อนของ 60 ต้น ไม่ใช่ขอบเขตสูงสุดของความผิดพลาดรายต้น
- ส่วนต่าง `5.800567 percentage points` คือ median ของ paired APE difference ระหว่าง cloud geometry กับ field geometry ไม่ใช่การแยกสาเหตุของ error และไม่ใช่สัดส่วน measurement error
- ระบุขอบเขตการเปรียบเทียบ field-geometry Chave/TVER ว่าเป็น AGB; เอาข้อสรุปเรื่อง buttress ที่ไม่มี label รายต้นรองรับออก
- แก้ generator, generated evidence, controlled documentation และเพิ่ม regression tests สำหรับข้อความที่อาจอ้างเกินหลักฐาน
- แก้ข้อความ hardware ใน CLAUDE.md ฝั่ง PR ให้เป็นประวัติการวินิจฉัย ไม่กล่าวว่าได้ตัดสาเหตุ RAM/software ออกแล้ว
- CI พบ Open3D import ไม่ผ่านเพราะ `libEGL.so.1`; หลังเพิ่ม EGL พบ minimal API image ขาด `libusb-1.0.so.0` อีกตัว จึงเพิ่ม `libegl1` และ `libusb-1.0-0` ใน ML CI และ API Docker runtime พร้อม import probe ใน CI และตอน build image

เอกสารอ้างอิง dependency: [Open3D Docker documentation](https://www.open3d.org/docs/latest/docker.html) ส่วน libusb ยืนยันจาก error ของ image จริง ไม่ได้แก้โดยข้าม tests

Follow-up commits ของ PR #76:

1. `8a864b92f0896e8f453cc3065cdedd33d3d4642d` — แก้ขอบเขตคำอธิบายหลักฐาน
2. `0fb92e4521a3232609ab1907eaab69692f5a7cf0` — เพิ่ม EGL และ CI import probe
3. `66123c490250b5bb23e2b89748d0d65eda36ffd2` — เพิ่ม libusb และ Docker build import probe

## หลักฐานการตรวจ

ผลต่อไปนี้เป็นของ PR head `66123c490250b5bb23e2b89748d0d65eda36ffd2` ตรวจทุก check ว่า pass ก่อน merge:

| ขอบเขต | ผลที่อ่านจาก log | หลักฐาน |
| --- | --- | --- |
| ML full CPU suite | 732 passed, 66 skipped | [CI ML](https://github.com/Remote55/treeq/actions/runs/35528900683) |
| Repository script tests | 168 passed, 2 skipped | [ML job](https://github.com/Remote55/treeq/actions/runs/35528900683/job/106125859220) |
| API tests | 108 passed, 2 warnings | [CI API](https://github.com/Remote55/treeq/actions/runs/35528900656) |
| API Docker | build, readiness และ upload วิเคราะห์ PLY สำเร็จ HTTP 200 | [Docker job](https://github.com/Remote55/treeq/actions/runs/35528900656/job/106125858976) |
| Web unit tests | 215 passed / 31 files | [CI Web](https://github.com/Remote55/treeq/actions/runs/35528900558) |
| Browser tests | 72 passed | [Browser Gates](https://github.com/Remote55/treeq/actions/runs/35528900558/job/106125858926) |
| Web lint / TypeScript / build | passed | [Web build](https://github.com/Remote55/treeq/actions/runs/35528900558/job/106125858724) |
| CodeQL | Python และ JavaScript/TypeScript passed | [Security scan](https://github.com/Remote55/treeq/actions/runs/35528900613) |
| Vercel PR deployment | check passed | [PR deployment](https://vercel.com/remote55s-projects/treeqcarbon/6nHKi6s5395PpHWsU1yRKZ3Keg5H) |

Local isolated worktree: truth synchronizer 92 passed; landing 15 passed; TypeScript, ESLint, targeted Ruff, generated truth check และ git diff check ผ่าน ไม่ได้รัน full ML suite หรือ Docker build บนเครื่องผู้ใช้

ไม่รวมจำนวน tests ข้ามชุด เพราะอาจซ้ำกัน การ skipped บาง tests ไม่ใช่หลักฐาน accuracy ใหม่ และรอบนี้ไม่ได้ทำ independent scientific validation ใหม่

CI เคยล้มเหลวระหว่างแก้และเก็บประวัติไว้: [ML missing EGL](https://github.com/Remote55/treeq/actions/runs/35528347391) และ [Docker missing libusb](https://github.com/Remote55/treeq/actions/runs/35528650846)

### CI บน main หลัง merge

ตรวจซ้ำหลัง merge วันที่ 21 กันยายน 2026: workflows ที่ commit `a7808f1816fd513e4355abe8374118a86b889864` **completed / success ครบทั้ง 4 workflows**: [ML](https://github.com/Remote55/treeq/actions/runs/35552874269), [API](https://github.com/Remote55/treeq/actions/runs/35552874340), [Web](https://github.com/Remote55/treeq/actions/runs/35552874263), [CodeQL](https://github.com/Remote55/treeq/actions/runs/35552874289) และ [Vercel check ของ merge commit](https://vercel.com/remote55s-projects/treeqcarbon/HcBpNoYu3vgytgFds97A6thR2jTH) เป็น success การตรวจ deployment check ไม่ใช่การทดสอบทุก flow บน production ด้วยผู้ใช้จริง

## การรักษางานในเครื่องและขั้นตอนให้ Claude ทำต่อ

- Original checkout `D:\Project_Carbon` ยังอยู่ที่ `6ae2e4816afe80071d1b60f032d1677facfacee6` บน branch `fix/publish-the-tropical-cohort` มีงาน M0/M1a/M1b ที่ยังไม่ commit/push
- ตรวจ SHA-256 ทั้ง 64 ไฟล์ใน [checkpoint เดิม](2026-09-13-handoff-verification.json) เวลา 09:04:13 Asia/Bangkok: ตรงครบ ไม่แก้ CLAUDE.md หรือไฟล์งานเดิมใน checkout นี้
- งานแก้ GitHub ทำที่ `D:\Project_Carbon\.worktrees\github-pr-cleanup-20260921` เป็น detached worktree ที่ final PR head และ clean หลังตรวจ งานเดิมที่ยังไม่ commit ไม่ได้ถูกส่งขึ้นไปด้วย
- เปรียบเทียบ `6ae2e48..66123c4` ยืนยันว่า `services/ml`, `docs/evidence` และ `apps/web/public/demo` ไม่มี diff ตัวเลขและ frozen artifacts ไม่ถูกแก้เพื่อให้ผลดูดีขึ้น
- อย่า pull/reset/clean/checkout ทับ original checkout เพื่อให้ตรง main และอย่าลบ branches ที่หลักฐานอ้างอิงอยู่
- งานถัดไป: อ่าน [handoff เดิม](../handoffs/2026-09-13-claude-continuation.md) และ [แผน S1–S6](../superpowers/plans/2026-09-13-treeq-next-implementation.md); เก็บและตรวจ diff งาน M0/M1 ก่อนนำมารวมกับ main ล่าสุดอย่างระมัดระวัง โดยเฉพาะ CLAUDE.md และ CI workflows ที่ต่างฝ่ายมีการแก้
- CI ที่รายงานข้างต้นครอบคลุม PR ที่ merge ไม่ได้รับรองงาน M0/M1 ที่ยังอยู่ในเครื่อง ต้องตรวจ integration ใหม่เมื่อรวมงานสองฝั่ง

ไฟล์นี้เป็นรายงานส่งต่อใหม่ ไม่เขียนทับรายงานหรือ checkpoint เดิม
