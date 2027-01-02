# งานวิจัยและชุดข้อมูลที่ควรใช้ต่อ — 11 กันยายน 2026

นี่เป็นคำแนะนำจากการตรวจ TreeQ ที่ commit `6ae2e4816afe80071d1b60f032d1677facfacee6` และอ่านแหล่งปฐมภูมิในวันที่ตรวจ ไม่ใช่ผลทดลองใหม่ ไม่ได้ดาวน์โหลด cohort ใหญ่ ไม่ได้ตรวจไฟล์ทุกไฟล์ และไม่ได้ยืนยันว่า dataset ใดเป็น independent final test ให้ TreeQ โดยอัตโนมัติ ต้องเทียบกับ training/evaluation manifests เดิมก่อน

## คำถามวิจัยที่เหมาะกับสถานะจริง

ข้อเสนอหลัก: **การประเมินโครงสร้างและชีวมวลจาก TLS ด้วย CPU ภายใต้ข้อจำกัดจำนวนจุด โดยรายงานทั้งความคลาดเคลื่อนและสัดส่วนต้นที่ระบบยอมให้ผล**

เหตุผลจากโครงการเอง: `tlsep` ทำงานโดยไม่ใช้ GPU, geometry มีหลักฐาน Demol และ Cameroon, ระบบมี refusal gate และ provenance แล้ว แต่ยังมีช่องว่างเรื่องการถ่ายโอนข้ามป่า/จำนวนจุด/พูพอน การตั้งโจทย์แบบนี้นำงานที่มีอยู่มาใช้ตรงที่สุด ยังไม่ใช่คำรับรองความใหม่หรือโอกาสรับตีพิมพ์ ต้องเทียบวรรณกรรมและทำการทดลองใหม่

อย่าใช้เพียง Wood IoU เป็นตัวตัดสินว่าจะเปลี่ยน backend งาน RSE 2025 ศึกษา 11 วิธีและประเมินผลต่อ AGB โดยตรง จึงเป็นงานอ้างอิงที่ตรงสำหรับออกแบบ downstream evaluation ดู [บทคัดย่อจาก UCL ของ Chen et al.](https://discovery.ucl.ac.uk/id/eprint/10209178/)

## ชุดข้อมูลแต่ละชุดตอบคำถามใด

| ชุด | ตรวจยืนยันจากแหล่งต้นทาง | ใช้ต่อกับ TreeQ อย่างไร | ข้อจำกัดที่ต้องรักษา |
|---|---|---|---|
| Tropical TLS 148 trees | งาน ISPRS 2023 ระบุ 148 individual tropical trees พร้อม manual leaf/wood annotations; repository ผู้เขียนเชื่อมงานฉบับ 2025 และข้อมูล | candidate สำหรับ wood/leaf benchmark ที่ตรง sensor และภูมิอากาศ ก่อนพิจารณาเทรนโมเดลใหม่ | หน้าข้อมูล Zenodo เปิดไม่สำเร็จในรอบนี้ จึงยังไม่ยืนยัน version/license/file completeness จาก archive เอง; ต้องเช็กต้นซ้ำกับ external cohort เดิม |
| Shivalik, India | TLS 674 ต้นจาก 12 plots; มี DBH วัดด้วยเทปและชนิดไม้สำหรับ 342 ต้น DBH >10 cm; มี raw tree และ manually leaf-filtered cloud | candidate สำหรับ tropical/subtropical DBH transfer และ wood/leaf test หลังจับคู่ points ให้ตรวจสอบได้ | ความสูงมาจาก point cloud; paper ระบุไม่มี ground-truth height จึงไม่ใช้เป็น independent height accuracy; full plot/raw scans ระบุ available upon request |
| Paracou ULS | 4 flights บนแปลง 1 ha; labels ถ่ายโอนจาก TLS ที่ใช้ LeWoS + manual correction; zip 1.1 GB | ชุดศึกษาผลจากการเปลี่ยน sensor/ความหนาแน่นในระยะหลัง | เป็น UAV-LS ไม่ใช่ TLS; labels ที่ถ่ายโอนไม่เท่ากับ manual annotation ของ ULS ทุกจุด; แยกไฟล์ SOUL predictions ออกจาก reference labels |
| ForestScan 2026 | TLS/UAV/ALS + census ของ Paracou, Lopé และ Kabili-Sepilok; datasets เปิดให้เข้าถึง | candidate ระดับแปลงสำหรับขั้น 1–4 และเชื่อมต้นกับ census; Kabili-Sepilok ช่วยศึกษาป่าเอเชียตะวันออกเฉียงใต้ | leaf/wood และ tree/QSM products ผ่าน pipeline ของผู้เขียน จึงไม่ใช้ model-derived outputs เป็น ground truth ชั่งมวล; เวลา scan/census บาง site ไม่ตรงกัน; ข้อมูลใหญ่มากควรเลือก tiles |

แหล่งปฐมภูมิ:

- [ISPRS 2023: Three-dimensional deep learning for leaf-wood segmentation of tropical tree point clouds](https://isprs-archives.copernicus.org/articles/XLVIII-1-W2-2023/765/2023/)
- [Q-ForestLab code ของผู้เขียน](https://github.com/qforestlab/leaf-wood-segmentation-with-deep-learning)
- [Shivalik — Scientific Data 2026](https://www.nature.com/articles/s41597-026-06674-w)
- [Paracou ULS — Zenodo version 8398853](https://zenodo.org/records/8398853)
- [ForestScan — ESSD 2026](https://essd.copernicus.org/articles/18/1243/2026/)

จุดที่ต้องระวังตั้งแต่เขียน loader: **repository Q-ForestLab ใช้ `0=leaf, 1=wood` ซึ่งกลับด้านกับ TreeQ (`0=wood, 1=leaf`)** ต้องมี fixture ตรวจ mapping จากตัวอย่างที่รู้เฉลยก่อนคำนวณ IoU ไม่ใช่อาศัยว่าทั้งคู่เป็น binary labels แล้วนำมาใช้ตรง ๆ

Shivalik ควรตรวจ mapping ของ tree IDs และ metadata จากไฟล์ก่อนสรุปจำนวนต่อ species; อย่านำจำนวนทั้งหมด 674 ไปอ้างว่าเป็นจำนวน field DBH references ทั้งหมด ส่วนการจับคู่ wood-only กับ raw cloud ต้องรายงาน tolerance, unmatched points และ ambiguous duplicates ห้ามถือทุกจุดที่จับคู่ไม่เจอเป็น leaf โดยไม่ตรวจ

## แผนทดลองที่ควร freeze ก่อนเปิดผล

1. ระบุ use case สองแบบแยกกัน: isolated tree และ plot อย่ารวมคะแนนเป็นชุดเดียว เพราะต้นเดี่ยวข้าม ground/ITD ส่วนใหญ่
2. ทำ data manifest: DOI/version/license, file hash, tree/site/plot IDs, scanner/date, units, label meanings, reference measurement method และ role ของแต่ละไฟล์
3. แบ่งตามต้นและพื้นที่ก่อน tile/augment; point จากต้นเดียวกันและ scan ซ้ำของต้นเดียวกันต้องไม่ข้าม split
4. ข้อมูลที่เปิดผลและใช้ตัดสินใจแล้วเป็น development/history; final cohort ต้องไม่ถูกใช้ tune threshold, sampling, hyperparameters หรือเลือก checkpoint
5. ทดสอบ sampling budgets แบบกำหนดไว้ล่วงหน้า เช่น 4k/12k/20k/200k ต่อ isolated tree และงบรวมต่อ plot แยกกัน เก็บ seeds เดิมทุกวิธี การเลือกงบเหล่านี้เป็น protocol proposal ไม่ใช่หลักฐานว่าทั้งหมดเหมาะแล้ว
6. เริ่ม CPU baseline เดิมและ candidate จำนวนจำกัด ไม่เพิ่ม model zoo ก่อนมี metric pipeline ที่เชื่อถือได้
7. รายงาน errors ของคู่ต้นเดียวกัน พร้อม coverage ของทุกวิธี ไม่ประเมิน candidate เฉพาะต้นที่วัดง่ายจนดูชนะ
8. เก็บผลต่อ tree แม้ run ล้มเหลว, failure code, runtime, peak memory และ hash/version เพื่อให้ผู้อื่นตรวจซ้ำ

## Metrics และเกณฑ์จบงาน

| คำถาม | Metrics ที่ควรมี | เกณฑ์จบที่ตรวจได้ |
|---|---|---|
| แยก wood/leaf ดีแค่ไหน | Wood/Leaf IoU, macro per tree และ pooled confusion matrix | label mapping ถูก, tree leakage audit ผ่าน, artifacts re-derive metrics ได้ |
| วัด DBH/H ได้จริงไหม | MAE, RMSE, signed bias, tail errors แบ่งตามขนาด/สภาพต้น | รายงานทุกต้นใน denominator และ reasons ของต้นที่ไม่มีผล |
| ปฏิเสธแล้วดีขึ้นจริงไหม | error-versus-coverage curve; retained/refused counts | threshold freeze ก่อน final test; เทียบกับ always-answer และ baseline เดิม |
| ข้อมูลน้อยกระทบอย่างไร | error/coverage/runtime/memory ตาม budget และ seed | same tree pairs, same input versions, comparable settings |
| คำนวณมวลถูกไหม | AGB error เทียบ harvested dry AGB; field D/H route และ cloud D/H route แยก | ไม่ใช้ QSM-derived mass หรือ Chave-derived reference มายืนยัน Chave เอง |
| ใช้บน plot ได้ไหม | detection precision/recall, split/merge errors, DBH ของต้นที่ match, omitted trees | ใช้ plot จริงกับ reference ที่มี provenance; ไม่เรียก real trees placed synthetically ว่า real plot |

Confidence intervals ของ metric ควร resample หน่วยอิสระระดับ tree/site ตามการออกแบบ ห้าม bootstrap จุดหลายล้านจุดเหมือนเป็นตัวอย่างต้นไม้อิสระหลายล้านตัว หาก dataset เล็กต้องรายงานความกว้างของช่วงและข้อจำกัด ห้ามลด denominator โดยเงียบ ๆ

## คาร์บอนและบริบทไทย

แหล่งทางการปัจจุบันที่ตรวจพบแสดง **T-VER-S-TOOL-01-01 version 2** และ PDF ระบุวันที่บังคับใช้ 26 มีนาคม 2568 จึงควรเลิกใช้คำสั่งกว้าง ๆ ว่า "ไปตรวจ TGO 2017" เป็นรายการงานทั้งหมด: โครงการมี `tver.py` และเอกสารการถอดสมการอยู่แล้ว สิ่งที่ยังค้างคือ trace รายแถวของ species coefficients, domain ของสมการ, density provenance และการยืนยันบนข้อมูลที่เหมาะสม ดู [ทะเบียนเครื่องมือ TGO](https://tver.tgo.or.th/database/public/tools/1) และ [PDF version 02](https://tver.tgo.or.th/database/Uploads/Tool/c575f516-1f3c-4dbc-83ec-2ab65e1d76dc.pdf)

Cameroon ช่วยประเมิน transfer ไปยังต้นไม้เขตร้อน แต่ไม่แทนการตรวจต้นไม้ไทย การที่ Chave ชนะ T-VER บน cohort นี้ไม่แปลว่า Chave ชนะทุกป่าไทยหรือว่า T-VER ใช้ไม่ได้ ส่วนกรณีแถวสมการที่ให้ค่าผิดปกติต้องแยกการถอดสูตร, domain และ hypothesis ทางกายภาพให้ตรวจได้ ไม่เขียนเป็นคำตัดสินมาตรฐานทั้งระบบ

ผลที่ชั่งเหนือดินรองรับ AGB โดยตรง ส่วน BGB, carbon fraction และ C × 44/12 ยังเป็นขั้นคำนวณตามสมมติฐาน ไม่มีหลักฐานว่าชุดเดียวนี้วัดราก คาร์บอนทางเคมี และเครดิตครบ การคำนวณ stock ครั้งเดียวก็ยังไม่ใช่การวัด annual sequestration

## ลำดับที่เหมาะกับทรัพยากรปัจจุบัน

เริ่มตรวจ manifest และดาวน์โหลดตัวอย่างไม่กี่ต้นก่อนทั้งชุด ใช้ CPU สำหรับ baseline และ parser/geometry tests เก็บ raw data นอก Git พร้อม checksums ใช้ CI ชุดเล็กทุก PR และแยก workflow สำหรับ cohort ที่ต้องดึงข้อมูลจริง มี cache/disk budget และ fail เมื่อ validation ที่คาดว่าต้องรันถูก skip

ยังไม่มีเหตุผลจาก audit นี้ให้ซื้อ GPU หรือเพิ่มบริการหลายตัวพร้อมกัน การเทรนโมเดลใหม่ควรเกิดหลัง data split, baseline และ downstream gate พร้อม แล้วจึงเลือก compute ที่มีเพดานค่าใช้จ่ายตามงบจริง รายงานนี้ไม่ได้ตรวจราคา cloud หรือค่าตีพิมพ์ จึงไม่อ้างราคาหรือรับรองว่าใช้ฟรีได้ตลอด

ชิ้นงานสำหรับ paper ที่ควรทำให้ครบ: protocol ที่ freeze, cohort manifest, scripts สร้างตาราง/กราฟ, per-tree outputs พร้อม failures, ablation ที่ตอบ hypothesis เดียว, comparison กับวิธีอ้างอิงที่เหมาะ และข้อจำกัดที่แยก measurement/model/domain uncertainty ไม่ต้องรอ marketplace, mobile หรือ classifier ครบก่อนเริ่มงานวิจัยนี้
