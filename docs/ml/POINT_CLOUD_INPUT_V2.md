# Bounded PLY reader สำหรับ isolated protocol v2

เขียนครั้งแรก 4 ตุลาคม 2026 (S2) แก้ล่าสุด 2 มกราคม 2027: อ่าน binary PLY และข้ามคอลัมน์ที่ไม่ใช้ได้ ตอนนี้ CLI (`pipeline.run_cli`) และ `POST /api/v1/runs/analyze` เรียกใช้ reader นี้ แต่ไม่ได้แทน loader ของ historical evaluation ดู [contract](../../contracts/RUN_V2.md) และ [ledger](../audits/2026-10-04-s2-ledger.md)

## รูปแบบที่รองรับจริง

`pipeline.io.point_cloud.read_point_cloud` รับ `Path`, validated `RunRequest`, service-owned `ReadLimits` และ seed รองรับ PLY 1.0 สามแบบ: `ascii`, `binary_little_endian` (ค่าเริ่มต้นของ CloudCompare) และ `binary_big_endian`

| ส่วนของไฟล์ | สิ่งที่ reader ทำ |
|---|---|
| `x/y/z` แบบ float/double (float32/float64) | อ่าน สลับลำดับกับคอลัมน์อื่นได้ ชนิดจำนวนเต็มถูกปฏิเสธ |
| คอลัมน์ scalar อื่นบน vertex ทุกชนิดมาตรฐานของ PLY เช่น สี, normals, `scalar_Intensity`, `scalar_treeID`, `class` | ข้ามทั้งคอลัมน์ บันทึกเฉพาะชื่อใน `discarded_properties` |
| `comment` / `obj_info` รวมบรรทัดที่ไม่มีข้อความ | ข้าม |
| element อื่นที่มี 0 records ไม่ว่าอยู่ก่อนหรือหลัง vertex เช่น `element face 0` | ข้าม |
| element หลัง vertex ที่มี records และมีแต่ scalar เช่น `element camera 1` ที่ PCL เขียนต่อท้ายเป็นค่าเริ่มต้น | ข้ามตามขนาดที่คำนวณได้พอดี บันทึกชื่อแบบ `camera.view_px` |
| element ก่อน vertex ที่มี records | ปฏิเสธ `UNSUPPORTED_LAYOUT` |
| list property บน vertex หรือบน element ที่มี records (mesh ที่มี faces) | ปฏิเสธ `UNSUPPORTED_LAYOUT` |
| ชนิดข้อมูลนอกมาตรฐาน เช่น `int64`, ชื่อ property หรือ element ซ้ำ, LAS/LAZ | ปฏิเสธ |

**คอลัมน์ที่ข้ามไม่มีผลต่ออะไรเลย** ไม่แปลเป็น wood/leaf หรือ reference labels ไม่เปลี่ยน hash ของพิกัด และไม่เปลี่ยนจุดที่ถูกสุ่ม ใน ASCII ตรวจแค่ว่าจำนวนคอลัมน์ครบ ไม่ตรวจค่าข้างใน ยกเว้น red/green/blue แบบ uchar ที่ยังต้องเป็น 0–255 เหมือนเดิม

**ทำไมไม่รับไฟล์ที่มี faces** ไฟล์แบบนั้นคือ mesh จุดยอดอาจถูกสร้างขึ้นใหม่จากผิว ไม่ใช่จุดที่เครื่องสแกนวัดได้ และในไฟล์ไม่มีอะไรบอกว่าเป็นแบบไหน ถ้าทิ้ง faces แล้ววัดต่อ รายงานจะเรียกจุดเหล่านั้นว่าเป็นผลสแกน อีกเหตุผลคือ list ไม่มีขนาดคงที่ จึงตรวจไฟล์ขาดหรือเกินได้ก็ต่อเมื่ออ่านข้อมูลที่ไม่ได้ใช้ทุกตัว

Reader ไม่เปลี่ยน format เองเมื่ออ่านไม่ผ่าน การเปิดใน legacy viewer ได้ไม่ได้หมายความว่า reader v2 รองรับไฟล์นั้น

พิกัด ASCII ถูก parse เป็น binary64 ไม่ว่าคำประกาศจะเป็น float หรือ double ส่วนพิกัด binary แบบ float ถูกขยายเป็น binary64 ตรงตัวก่อนคำนวณใด ๆ ไฟล์ ASCII กับ binary ที่เก็บ**ค่าเดียวกัน**จึงได้จุด, `normalized_xyz_sha256` และ sample ชุดเดียวกัน แต่ถ้าโปรแกรมปัดทศนิยมตอนเขียน ASCII ค่าในสองไฟล์ก็ต่างกันจริง และ hash จะต่างกัน คำประกาศ float/double ไม่ใช่หลักฐานความละเอียดของ scanner ต้องระบุ units `m`/`cm` และ axes `xyz_z_up` ผ่าน request ไม่เดาจากขนาดต้นไม้หรือชื่อไฟล์ แปลง centimetre ด้วยการคูณ `0.01` ครั้งเดียว โดยคง origin เดิมและ **ไม่ลบ datum** ค่า explicit datum ถูกแปลงเป็นเมตรแล้วส่งให้ S3 ตีความต่อ

## ขอบเขตทรัพยากรและไฟล์เสีย

ผู้เรียกกำหนดขอบเขต bytes ทั้งไฟล์/header/บรรทัด, source points และ analysed points ทุกค่าเป็น positive safe integer ไม่มี default capacity ที่อ้างว่าทดสอบ hardware แล้ว ตรวจ header point cap ก่อนสร้าง point arrays และจำกัด bytes ทั้งจากขนาดที่ตรวจเบื้องต้นและ bytes ที่อ่านจริง ASCII อ่านทีละบรรทัด binary อ่านทีละก้อนไม่เกิน 8,192 แถวหรือ 1 MiB (`BLOCK_ROWS`, `BLOCK_BYTES`) ขนาดก้อนมีผลต่อหน่วยความจำกับความเร็วเท่านั้น ไม่เปลี่ยนผลลัพธ์ เก็บ reservoir ไม่เกิน analysed cap ไม่อ่าน point cloud เต็มเข้า Open3D ขอบเขต bytes ต่อบรรทัดใช้กับ header ทุกแบบและ body แบบ ASCII

จำนวน rows ต้องตรง header หากขาด/เกิน, width ผิด, decimal spelling ผิด, RGB เกินช่วง หรือ record ถูกตัด จะได้ controlled `PointCloudInputError` พร้อม machine code ไม่เผย server path ไฟล์ binary ต้องยาวเท่าที่ header บอกพอดี ขาดหรือเกินหนึ่ง byte ก็ถูกปฏิเสธ รวมถึงขึ้นบรรทัดใหม่ท้ายไฟล์ ซึ่งยอมให้เฉพาะ ASCII ชื่อ property ที่มีอักขระควบคุมถูกปฏิเสธ เพราะชื่อถูกคัดลอกลงรายงาน `NaN/Infinity` และ overflow ของ XYZ ถูกตัดออก โดยบันทึก `NONFINITE_XYZ`, actual rejected count และ source-row IDs ที่ยังมีช่องว่างตามตำแหน่งเดิม ถ้าไม่มี finite points จะได้ `NO_FINITE_POINTS`

Header count จะกลายเป็น `source_points` ของผลที่สำเร็จได้หลังอ่านครบและตรวจจำนวน records แล้วเท่านั้น ห้ามตีความว่าไฟล์ซึ่งล้มเหลวก่อน EOF มี full-file digest ที่ยืนยันแล้ว

## Identity และ mapping

- Original-file SHA-256 ครอบคลุมทุก bytes ที่อ่านสำเร็จ รวม header และ blank whitespace ท้ายไฟล์ หากผู้เรียกมี expected SHA จะตรวจตรงกันก่อนคืนผล
- Normalized XYZ SHA-256 ครอบคลุม finite points ทุกจุดใน source-row order หลังแปลงหน่วย เก็บ XYZ แบบ little-endian float64 และ normalize signed zero
- Sampling ทำครั้งเดียวด้วย Algorithm R และ `random.Random(seed)` หลังตัด nonfinite records สุ่มหนึ่งครั้งต่อหนึ่งแถวตามลำดับเดิมแม้อ่านเป็นก้อน จึงเลือกแถวเดียวกับ reader รุ่นแรก ผลถูกเรียงตาม source-row ID ก่อนสร้าง analysed XYZ/index digests ต้องเก็บ seed, method และ runtime เพื่อ replay
- `source_indices` เป็น retained original vertex-row IDs แบบ uint64 และ `parsed_source_indices_sha256` บอก identity ของ finite source-row sequence ก่อน sampling arrays ถูกตั้ง read-only แต่ไม่ใช่ durable immutable archive
- `source_points = parsed_points + rejected_points` และ analysed ไม่เกิน parsed เมื่อไม่ sample normalized/analysed XYZ hashes ต้องตรงกัน

**Hash ผูกกับ binary64 bytes จริง ไม่ใช่ semantic dedup ของ geometry ข้ามหน่วย** ตัวอย่าง `0.35 m` กับ `35 cm` หลัง parse/คูณหน่วยต่างกัน 1 ULP และได้ normalized hash ต่างกัน เปรียบเทียบ geometry ด้วย numerical tolerance ที่ประกาศ ไม่ใช้ hash ต่างกันสรุปว่าต้นไม้หรือ physical geometry ต่างกัน และไม่ปัดพิกัดเพื่อให้ hashes ตรงกันโดยเงียบ ๆ

## สิ่งที่ downstream ต้องเก็บและสิ่งที่ยังไม่ได้พิสูจน์

ผลภายในคืน all reader limits, rejected-record summary, discarded properties, source mapping และ datum ที่แปลงแล้ว แต่ `InputLineage.effective_limits` ใน S1 ยัง serialize เฉพาะ source/analysed point caps **S3/S4 ต้องเก็บ byte/header/line limits และ mapping/configuration ที่ใช้จริงใน snapshot ที่ค้นคืนได้** หรือขยาย contract อย่างมี review ก่อนอ้างว่า JSON report มี provenance ครบ ห้ามส่งเพียง digest โดยไม่มี artifact ให้ตรวจซ้ำ

S3 ต้องใช้ points นี้โดยไม่ normalize/sampling ซ้ำ เก็บ mapping ตรงกับ masks/overlays, รัน segmentation ตาม parameters ที่บันทึก และออก quantity status ตาม scientific policy ไม่ใช้จำนวนจุด/สี/hash เป็นหลักฐานว่า DBH, total height หรือ carbon ถูกต้อง

[ชุดทดสอบ](../../services/ml/tests/test_point_cloud_input.py) เทียบ ASCII, binary และ reference แบบทีละแถว ทุกขนาดก้อนที่ลอง ตรวจว่า digest ของไฟล์ที่ reader รุ่นแรกรับไม่เปลี่ยน และอ่าน PLY ทุกไฟล์ใน `apps/web/public/demo` ได้

วัดบนเครื่องผู้พัฒนา 2 มกราคม 2027 เป็นเวลาอ่านอย่างเดียว ไม่ใช่ capacity ที่รับรอง:

| ไฟล์ | จุด | เวลา |
|---|---:|---:|
| `RUBBER_plot_1.ply` (binary, 12.4 MB) | 387,336 | 0.15 วินาที |
| synthetic binary double | 2,000,000 | 0.6 วินาที |
| synthetic ASCII double | 300,000 | 1.1 วินาที |

อ่านได้ไม่ได้แปลว่า service รับ: ค่าเริ่มต้นของ API คือไม่เกิน 10 MB และ 200,000 จุด `RUBBER_plot_1.ply` เกินทั้งสองข้อและเป็นแปลงหลายต้น จึงไม่ใช่ input ของ isolated protocol

สิ่งที่ยังไม่รับรอง: concurrent file mutation ทุกกรณี, scanner accuracy, labelled segmentation หรือความแม่นยำ geometry/carbon
