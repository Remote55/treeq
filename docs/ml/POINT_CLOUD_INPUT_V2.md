# Bounded PLY reader สำหรับ isolated protocol v2

สถานะ 4 ตุลาคม 2026: implement S2 ใน working tree และทดสอบด้วยไฟล์ synthetic ขนาดเล็กแล้ว ยังไม่ถูกเรียกโดย CLI/API/UI v2 และไม่แทน loader ของ historical evaluation ดู [contract](../../contracts/RUN_V2.md) และ [ledger](../audits/2026-10-04-s2-ledger.md)

## รูปแบบที่รองรับจริง

`pipeline.io.point_cloud.read_point_cloud` รับ `Path`, validated `RunRequest`, service-owned `ReadLimits` และ seed รองรับ **vertex-only ASCII PLY 1.0** ที่ประกาศ `x/y/z` เป็น float/double หรือ float32/float64, สลับลำดับ properties ได้ และมีสี red/green/blue แบบ uchar/uint8 ได้ แต่สีจะถูกทิ้งพร้อมชื่อ properties ที่ทิ้ง ไม่แปลเป็น wood/leaf หรือ reference labels

Binary PLY, list properties, face/element อื่น, arbitrary properties/labels และ LAS/LAZ ถูกปฏิเสธ รูปแบบเหล่านี้ต้องมี policy และ tests ใหม่ก่อนเปิดรองรับ ไม่เปลี่ยน format เองเมื่ออ่านไม่ผ่าน การเปิดใน legacy viewer ได้ไม่ได้หมายความว่า reader v2 รองรับไฟล์นั้น

พิกัด ASCII ถูก parse เป็น binary64 ไม่ว่าคำประกาศจะเป็น float หรือ double คำประกาศดังกล่าวไม่ใช่หลักฐานความละเอียดของ scanner ต้องระบุ units `m`/`cm` และ axes `xyz_z_up` ผ่าน request ไม่เดาจากขนาดต้นไม้หรือชื่อไฟล์ แปลง centimetre ด้วยการคูณ `0.01` ครั้งเดียว โดยคง origin เดิมและ **ไม่ลบ datum** ค่า explicit datum ถูกแปลงเป็นเมตรแล้วส่งให้ S3 ตีความต่อ

## ขอบเขตทรัพยากรและไฟล์เสีย

ผู้เรียกกำหนดขอบเขต bytes ทั้งไฟล์/header/บรรทัด, source points และ analysed points ทุกค่าเป็น positive safe integer ไม่มี default capacity ที่อ้างว่าทดสอบ hardware แล้ว ตรวจ header point cap ก่อนสร้าง point arrays และจำกัด bytes ทั้งจากขนาดที่ตรวจเบื้องต้นและ bytes ที่อ่านจริง ใช้ bounded reads ทีละบรรทัด เก็บ reservoir ไม่เกิน analysed cap ไม่อ่าน point cloud เต็มเข้า Open3D

จำนวน rows ต้องตรง header หากขาด/เกิน, width ผิด, decimal spelling ผิด, RGB เกินช่วง หรือ record ถูกตัด จะได้ controlled `PointCloudInputError` พร้อม machine code ไม่เผย server path `NaN/Infinity` และ overflow ของ XYZ ถูกตัดออก โดยบันทึก `NONFINITE_XYZ`, actual rejected count และ source-row IDs ที่ยังมีช่องว่างตามตำแหน่งเดิม ถ้าไม่มี finite points จะได้ `NO_FINITE_POINTS`

Header count จะกลายเป็น `source_points` ของผลที่สำเร็จได้หลังอ่านครบและตรวจจำนวน records แล้วเท่านั้น ห้ามตีความว่าไฟล์ซึ่งล้มเหลวก่อน EOF มี full-file digest ที่ยืนยันแล้ว

## Identity และ mapping

- Original-file SHA-256 ครอบคลุมทุก bytes ที่อ่านสำเร็จ รวม header และ blank whitespace ท้ายไฟล์ หากผู้เรียกมี expected SHA จะตรวจตรงกันก่อนคืนผล
- Normalized XYZ SHA-256 ครอบคลุม finite points ทุกจุดใน source-row order หลังแปลงหน่วย เก็บ XYZ แบบ little-endian float64 และ normalize signed zero
- Sampling ทำครั้งเดียวด้วย Algorithm R และ `random.Random(seed)` หลังตัด nonfinite records ผลถูกเรียงตาม source-row ID ก่อนสร้าง analysed XYZ/index digests ต้องเก็บ seed, method และ runtime เพื่อ replay
- `source_indices` เป็น retained original vertex-row IDs แบบ uint64 และ `parsed_source_indices_sha256` บอก identity ของ finite source-row sequence ก่อน sampling arrays ถูกตั้ง read-only แต่ไม่ใช่ durable immutable archive
- `source_points = parsed_points + rejected_points` และ analysed ไม่เกิน parsed เมื่อไม่ sample normalized/analysed XYZ hashes ต้องตรงกัน

**Hash ผูกกับ binary64 bytes จริง ไม่ใช่ semantic dedup ของ geometry ข้ามหน่วย** ตัวอย่าง `0.35 m` กับ `35 cm` หลัง parse/คูณหน่วยต่างกัน 1 ULP และได้ normalized hash ต่างกัน เปรียบเทียบ geometry ด้วย numerical tolerance ที่ประกาศ ไม่ใช้ hash ต่างกันสรุปว่าต้นไม้หรือ physical geometry ต่างกัน และไม่ปัดพิกัดเพื่อให้ hashes ตรงกันโดยเงียบ ๆ

## สิ่งที่ downstream ต้องเก็บและสิ่งที่ยังไม่ได้พิสูจน์

ผลภายในคืน all reader limits, rejected-record summary, discarded properties, source mapping และ datum ที่แปลงแล้ว แต่ `InputLineage.effective_limits` ใน S1 ยัง serialize เฉพาะ source/analysed point caps **S3/S4 ต้องเก็บ byte/header/line limits และ mapping/configuration ที่ใช้จริงใน snapshot ที่ค้นคืนได้** หรือขยาย contract อย่างมี review ก่อนอ้างว่า JSON report มี provenance ครบ ห้ามส่งเพียง digest โดยไม่มี artifact ให้ตรวจซ้ำ

S3 ต้องใช้ points นี้โดยไม่ normalize/sampling ซ้ำ เก็บ mapping ตรงกับ masks/overlays, รัน segmentation ตาม parameters ที่บันทึก และออก quantity status ตาม scientific policy ไม่ใช้จำนวนจุด/สี/hash เป็นหลักฐานว่า DBH, total height หรือ carbon ถูกต้อง

ชุดทดสอบ synthetic ใหญ่สุด 50 source rows ตรวจ behavior ที่ระบุ ไม่รับรอง peak memory/time, concurrent file mutation ทุกกรณี, scanner accuracy, labelled segmentation หรือความแม่นยำ geometry/carbon ไม่มี workload ขนาดใหญ่หรือ full ML suite ในรอบนี้
