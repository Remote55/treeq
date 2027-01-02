# Isolated geometry protocol v1 — เกณฑ์ prototype S3

สถานะ 5 ตุลาคม 2026: scientific producer สำหรับ Python ในเครื่อง คืน validated `RunReport` พร้อม snapshot ในหน่วยความจำ ยังไม่เชื่อม CLI/API/web v2 และยังไม่มี durable snapshot/report store ไม่มี empirical accuracy ใหม่หรือ accepted biological quantities จาก protocol นี้

แก้ไข 2 มกราคม 2027 (`isolated-geometry.v2`): เปลี่ยนวิธีประเมิน datum และปฏิเสธวงกลมที่มีหลักฐานรองรับน้อยเกินไป ผลที่บันทึก `producer_version` เป็น `isolated-geometry.v1` มาจากเกณฑ์เดิม ห้ามนำมาเทียบกันเหมือนเป็นวิธีเดียวกัน

## นิยามและ applicability

รับ `PointCloudInput` จาก bounded reader S2 เท่านั้น พิกัด measurement ต้องเป็น float64 หน่วยเมตร คง source origin, original byte/XYZ hashes และ retained source-row mapping ไม่แปลงหน่วยหรือ sample ซ้ำ ตรวจ analysed XYZ/index digests, mapping order และ request unit/datum consistency ก่อนประมวลผล ไม่ใช้ RGB เป็น reference labels

**Observed vertical extent** คือ `max(Z)-min(Z)` ของ **retained analysed points** ไม่ใช่ source cloud ทั้งหมดเมื่อ sampling และไม่ใช่ total-tree height จริง แม้ extent เท่ากับศูนย์ต้องรายงานศูนย์ได้โดยไม่เปลี่ยนเป็น missing ค่า extent ใน prototype นี้เป็น provisional เพื่อคงขอบเขตของ declared input และ analysed sample

**DBH candidate** เป็นเส้นผ่านศูนย์กลางวงกลมจาก horizontal slice ที่ 1.3 m เหนือ datum ที่ประกาศ/ประเมิน โดยความหนา slice default 0.3 m ไม่เท่ากับ field measurement ทุกลักษณะต้นไม้ คู่มือ [FAO National forest inventory, §6.2](https://www.fao.org/4/ae578e/ae578e06.htm) อธิบายตำแหน่ง 1.3 m และข้อยกเว้นสำหรับพูพอน ความลาดชัน ลำต้นแตก/ไม่สม่ำเสมอและเอียง Protocol นี้ยังไม่ตรวจ/จัดการข้อยกเว้นเหล่านั้นครบ จึงไม่ให้ผล accepted และไม่เลื่อน slice ไปจุดที่ fit ดีแล้วเรียก DBH ตามนิยามเดิม

**Total-tree height** ถูก refused (`TOP_COMPLETENESS_UNVERIFIED`) เพราะ request ปัจจุบันยังไม่มีหลักฐานว่าจับยอด/ฐานครบ รายงาน highest observed Z relative to datum เป็น diagnostic เท่านั้น ไม่ใช้ max ของ wood mask แทน H ในสมการชีวมวล

## Datum และ segmentation

Explicit datum: reader แปลง source_z เป็นเมตรแล้ว แต่ยังไม่ลบจากพิกัด source reference เป็น declaration ไม่ใช่ independent survey ที่ producer ตรวจแล้ว Snapshot ใช้ `surveyed=false` ในความหมายว่า **ไม่ได้ verify surveyed datum** ไม่ได้วินิจฉัยว่าข้อมูลต้นทางไม่มีการสำรวจ

Estimate opt-in: `lowest-populated-bin.v1` คือ `pipeline.single_tree.estimate_ground_datum` แบ่ง retained analysed Z เป็นช่วงละ 0.05 m แล้วใช้จุดต่ำสุดของช่วงล่างสุดที่มีจุดพอ (อย่างน้อย 5 จุด และอย่างน้อย 0.05% ของจุดทั้งหมด) ถ้าไม่มีช่วงไหนพอ ใช้ค่าต่ำสุด Snapshot บันทึกชื่อวิธี ค่าพารามิเตอร์ basis และค่า datum จริง ถ้าช่วงความสูงกว้างเกินที่ estimator รับ จะเป็น producer error `INVALID_DATUM` ไม่อ้างว่า estimator พื้นถูกต้องเมื่อ cloud ถูกตัดฐานหรือ sample แล้ว

**ทำไมเลิกใช้ percentile 1:** ต้นไม้เดี่ยวมีจุดส่วนใหญ่อยู่ที่เรือนยอด จุดล่างสุด 1% จึงกินขึ้นไปตามลำต้น ค่ากลาง 0.42 m บนต้นไม้เบลเยียม 16 ต้น ทำให้ตัดระดับอกสูงเกินและวัดได้เล็กเกิน ([ผลตรวจ 2 มกราคม 2027](../audits/2027-01-02-full-review.md)) Fixture เดิมจับไม่ได้เพราะเป็นทรงกระบอกตรงที่ตัดตรงไหนก็ได้ขนาดเท่ากัน ตอนนี้มี fixture ที่โคนผายและลำต้นเรียวแล้ว

**ชื่อใน request ยังไม่ตรงกับวิธีที่รัน:** contract ให้ request ระบุได้เฉพาะ `lower-percentile.v1` Snapshot จึงบันทึกแยกกันเป็น `datum.requested_estimator` (ที่ request ระบุ) และ `datum.method` (ที่รันจริง) จนกว่า contract จะแก้ชื่อ

เรียก `segment_wood_leaf` หนึ่งครั้ง เป็น TLSeparation-inspired PCA heuristic ใน repo นี้ ไม่ใช่ implementation เต็มของงานตีพิมพ์ Parameters default: k=20, linearity≥0.45, planarity≤0.50, verticality≥0.55; ไม่มี RNG ภายใน Labels ต้องเป็น integer `(N,)` และอยู่ใน `0=wood, 1=leaf` เท่านั้น ตรวจ shape/codes ก่อนสร้าง mask ข้อมูลน้อยกว่า k เข้าสาขา all-wood ของ primitive เดิม บันทึก fallback และไม่ยอมให้ DBH ผ่านเป็นค่าจาก segmentation ที่เชื่อถือได้

## Raw fitting, QC และสถานะผล

New `qsm.measure_dbh_candidate` ไม่แก้ historical `measure_dbh`/`compute_qsm` เดิม ใช้ RANSAC+consensus circle fitting primitive ที่มีอยู่, center XY ภายในเพื่อช่วย numerical conditioning, seed/200 iterations/inlier tolerance 0.02 m เป็น defaults บันทึก raw candidate, fit quality, support count, median residual, circle center และ source-row slice IDs ไม่มี automatic cluster selection หรือตัด diameter เป็น 120

Fit quality คือสัดส่วนจุดที่อยู่บนวงกลม หรือ **0 เมื่อหลักฐานรองรับวงกลมน้อยเกินไป** คือจำนวนจุดน้อยจนจุดกระจัดกระจายก็ทำได้ หรือจุดครอบคลุมส่วนโค้งสั้นจนไม้ท่อนตรงก็เข้าได้ ใช้เกณฑ์เดียวกับ `measure_dbh` ดู [DBH_SUPPORT.md](DBH_SUPPORT.md)

- น้อยกว่า 5 wood points ใน breast-height slice → refused `INSUFFICIENT_BREAST_HEIGHT_SUPPORT`
- ไม่มี circle model ใน fitting bounds → refused `NO_CIRCLE_MODEL`
- Candidate fit quality ต่ำกว่า 0.8 → refused `CIRCLE_FIT_QC_REFUSED` รวมกรณีหลักฐานน้อยเกินไปซึ่ง quality เป็น 0
- Candidate DBH เกิน reporting cap 120 cm → refused `DBH_OUTSIDE_REPORTING_POLICY` และเก็บค่า candidate เดิมใน diagnostics
- ถ้าได้ candidate ผ่าน prototype QC → **provisional** พร้อม declared/estimated datum และ stem-convention limitations

Numerical search radius default สูงสุด 2 m และ reporting cap 120 cm เป็น **operational prototype policy** ไม่ใช่ universal maximum ของต้นไม้ Quality floor 0.8 ยืมจาก historical development gate ที่เคยเลือกจาก cohort เดิม ไม่ใช่ threshold ที่ผ่าน independent final validation ของ protocol นี้ Fit quality สูงไม่ใช่หลักฐาน accuracy รายต้น

พิกัดเกิน safe numerical range ของ contract หรือ measurement arrays ถูกลด precision/mapping/hash เปลี่ยน → controlled producer error ไม่คืน completed report ถ้า segmentation ผิด shape/codes หรือ numerical operation ไม่รองรับ จะปฏิเสธ producer run ตาม machine code ไม่ปลอมผลสำเร็จ

AGB/BGB/C/CO2 และ wood density ในเส้นทางนี้ยัง unsupported ตามเหตุจริง กราฟ mandatory dependencies ถูกเก็บครบและ propagate unavailable upstream IDs ไม่มี primary aggregate Request CO2 ในเส้นทาง geometry-only สำรอง aboveground pool แต่ **ไม่คำนวณค่า** ต้องมี reviewed pool/domain/density policy S3b ก่อนเปิด derivation

Execution completed อยู่ร่วมกับ completeness refused ได้: ทุกค่าที่มีใน prototype นี้เป็น provisional และ contract นับ accepted requested quantities เท่านั้น ความหมายนี้ไม่ใช่ server crash และไม่ทำให้ค่าที่แสดง provisional กลายเป็นศูนย์

## Snapshot และขอบเขต reproducibility

Snapshot มี exact protocol/config, request digest, lineage, all reader byte/header/line/point limits, rejected/discarded properties, parsed-index hash, retained source IDs, labels/convention/hash/counts, datum และ slice source IDs Protocol digest ผูก canonical protocol snapshot; report source refs ผูก analysed XYZ และ snapshot digest มี criteria reference กลับไฟล์นี้

**Snapshot ยังอยู่ในหน่วยความจำ** source ref แบบ hash เป็น identity ไม่ใช่ download URL Caller ต้อง persist/bind snapshot/report และเก็บ input/source/environment ที่ใช้จริงใน S4/S6 ก่อนอ้างว่า export สามารถ replay ได้ RuntimeIdentity ถูก caller ส่งมาและ revalidate; S3 ไม่แต่ง commit/environment/source hashes เมื่อ unknown

Tiny analytic tests ตรวจหน่วย/translation, raw DBH, refusal independence, masks/source mapping และ contract behavior ไม่ validate scanner accuracy, segmentation/geometry บน cohort จริง, memory/time capacity หรือ cloud→carbon ไม่ใช้ผล Demol/Cameroon เดิมแทน validation รุ่นใหม่นี้ Frozen reports/legacy algorithms ไม่ถูกปรับให้เข้ากับ prototype
