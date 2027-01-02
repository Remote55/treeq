# TreeQ Carbon Platform — Working Memory

> โหลดเข้า context อัตโนมัติทุกครั้งที่เปิด project นี้
> เดิมชื่อ **CarbonScan AI** — ชื่อเก่ายังอยู่ในเอกสาร historical และใน GitHub repo slug

## เริ่มตรงนี้

- ผลตรวจทั้งโปรเจกต์ล่าสุด: [2 ม.ค. 2027](docs/audits/2027-01-02-full-review.md)
- Run v2 (ต้นไม้เดี่ยว) ปิดไว้เป็นค่าเริ่มต้น สัญญาอยู่ที่ [RUN_V2.md](contracts/RUN_V2.md)
  รูปแบบผลวิเคราะห์แก้ที่ `contracts/` แล้วสร้างใหม่ด้วย `scripts/export_*_contract.py` ห้ามแก้ไฟล์ใน `generated/` เอง
- บันทึกส่งต่อเก่าอยู่ใน `docs/handoffs/` ใช้ดูที่มา ไม่ใช่สถานะปัจจุบัน

## Project

ประเมินชีวมวล คาร์บอน และ CO₂e ของต้นไม้จาก 3D point cloud (`.ply` / `.las` / `.laz`)
พร้อม provenance ที่ตรวจสอบย้อนกลับได้ทุกตัวเลข

**ผลลัพธ์ไม่ใช่คาร์บอนเครดิตที่ผ่านการรับรอง** — เป็นค่าประมาณที่บอกที่มาได้

## สถานะจริง (23 ส.ค. 2569)

- NSC 2026 จบไปแล้ว ไม่ใช่กรอบการทำงานอีกต่อไป
- ไม่มี TLS scanner ไม่มี GPU ใช้ได้แต่ **open data** เท่านั้น
- เป้าหมายใหม่: **ถูกวิทยาศาสตร์ + ตีพิมพ์ได้ + ใช้งานได้จริง**

## Tech Stack (เฉพาะที่ใช้จริง)

- **Web:** Next.js 15 + React 19 + TypeScript + Tailwind 3 + Three.js — deploy บน Vercel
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

## กติกาที่สำคัญที่สุดของโปรเจกต์นี้

> **ตัวเลขทุกตัวที่เผยแพร่ ต้อง re-derive ได้จาก artefact ที่ commit ไว้**

- `sync_truth.py --check` ผูกเอกสารเข้ากับ manifest — เอกสาร drift จากหลักฐานไม่ได้
- `judge_demo_manifest.py check` ตรวจว่า artefact ที่เผยแพร่ยังตรงกับ pipeline ปัจจุบัน
- evidence gate ใน `provenance.py` เป็น fail-closed
- **ผลลัพธ์ที่ออกมาแย่ก็ commit** — `pointnet_independent_eval/result.json` commit ไว้ทั้งที่เป็น `FAIL_METRICS`
- **ห้าม recalibrate บน cohort ที่ใช้วัดผล** — เป็น defect เดียวกับที่ PointNet++ ถูกบล็อก

## Validation ที่มีอยู่

| cohort | n | ครอบคลุม |
|---|---:|---|
| Demol 2021 (เบลเยียม เขตอบอุ่น) | 65 | geometry เท่านั้น |
| Momo Takoudjou 2018 (แคเมอรูน เขตร้อน) | 61 | geometry + **allometric กับมวลที่ชั่งจริง** |
| FOR-instance V2 (แปลงป่า 29 แปลง) | 1,654 | แยกพื้น แยกต้น แยกไม้กับใบ · **ไม่มีค่า DBH จริงให้เทียบ** |

ตัวเลขที่ผู้ใช้ได้รับ: **DBH MAE 1.47 ซม.** (แคเมอรูน 27 ต้นที่ผ่าน gate) และ **1.00 ซม.** (เบลเยียม 61 ต้น)
วัดผ่าน `process_points` ที่ 200,000 จุดด้วย `derive_upload_evidence.py` · ค่า 1.26 กับ 0.97 ในเอกสารอื่นเป็น
การทดสอบที่ 20,000 จุด ไม่ใช่สิ่งที่ผู้ใช้ได้ · รายละเอียดใน
[`docs/ml/CAMEROON_EVIDENCE_CHAIN.md`](docs/ml/CAMEROON_EVIDENCE_CHAIN.md)

**แยกต้นในแปลง:** เจอ 815 จาก 1,654 ต้น F1 เฉลี่ย 0.61 แต่ชุดเขตร้อนได้แค่ 0.29 ·
ชุดสอบนี้เปิดดูแล้ว **ห้ามใช้ปรับหรือเลือกวิธีอีก** ([เกณฑ์](docs/ml/PLOT_EVALUATION_PROTOCOL.md))

**ยังไม่ validate:** DBH ในแปลงจริง · ขั้น 5 แทบไม่ชนะการเดาว่าเป็นไม้ทั้งหมด ·
ขั้น 7 species classifier ยังเป็น Stub · และยังไม่เคยทดสอบกับต้นไม้ในไทย

## รันเทสต์ในเครื่อง

- **ห้ามรัน full test suite ในเครื่อง** (`pytest tests/` ชุดเต็มใช้ ~29 นาที และเคยทิ้ง
  scratch ไว้ 93 GB) ให้ GitHub Actions รับไป
- รันเฉพาะไฟล์ที่เกี่ยวข้องได้ (1–2 นาที) และบอกล่วงหน้าเสมอถ้าจะรันอะไรหนัก
- บันทึกเฉพาะเครื่องของแต่ละคนให้เขียนใน `CLAUDE.local.md` ไฟล์นี้ไม่ถูก commit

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
