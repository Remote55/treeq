<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/hero-still.webp">
  <img src="assets/readme/hero.webp" width="100%" alt="TreeQ แปลงยางพาราจากสแกนเลเซอร์สามมิติ หมุนช้าๆ">
</picture>

# TreeQ

TreeQ รับไฟล์สแกนเลเซอร์ของป่า (`.las` `.laz` `.ply`) แยกออกเป็นต้นๆ วัดขนาดลำต้นกับความสูง แล้วประมาณว่าแต่ละต้นมีชีวมวลและคาร์บอนเท่าไร ทุกผลลัพธ์บอกได้ว่ามาจากไฟล์ไหน โค้ด commit ไหน และใช้อัลกอริทึมอะไร

ลองดูหน้าเว็บได้ที่ [treeqcarbon.vercel.app](https://treeqcarbon.vercel.app) ส่วน API ยังไม่มีเซิร์ฟเวอร์ถาวร การวิเคราะห์ไฟล์จริงต้องรันในเครื่อง

ตัวเลขที่ได้เป็นค่าประมาณ ไม่ใช่คาร์บอนเครดิตที่ผ่านการรับรองและซื้อขายไม่ได้

[![ML](https://github.com/Remote55/treeq/actions/workflows/ci-ml.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-ml.yml)
[![API](https://github.com/Remote55/treeq/actions/workflows/ci-api.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-api.yml)
[![Web](https://github.com/Remote55/treeq/actions/workflows/ci-web.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-web.yml)

## วัดแม่นแค่ไหน

ตรวจกับต้นไม้ที่ถูกโค่นลงมาวัดจริง 126 ต้น จากงานวิจัยที่เปิดข้อมูลไว้สองชุด

| ชุดข้อมูล | จำนวนต้น | สิ่งที่วัด | ค่าที่ได้ |
|---|---:|---|---:|
| เบลเยียม (Demol 2021) | 65 | DBH MAE | 0.898318 cm |
| | | Height MAE | 0.543323 m |
| | | Volume MAPE | 11.520556% |
| แคเมอรูน (Momo Takoudjou 2018) | 27 | DBH MAE เฉพาะต้นที่ระบบยอมรายงาน | 1.369868 cm |
| | 31 | DBH MAE ต้นที่เล็กกว่า 50 ซม. | 1.683709 cm |
| | 60 | DBH MAE ถ้าบังคับให้ตอบทุกต้น | 11.254575 cm |

DBH คือเส้นผ่านศูนย์กลางลำต้นที่ความสูง 1.30 ม.

สามแถวของแคเมอรูนต่างกันมากเพราะต้นไม้เขตร้อนใหญ่ๆ มีพูพอน หน้าตัดจึงไม่เป็นวงกลม ต้นไหนที่ระบบวัดได้ไม่ดีพอจะได้ `QSM_LOW_FIT_QUALITY` แทนตัวเลข ในชุดนี้ถูกปฏิเสธ 33 จาก 60 ต้น

ชุดแคเมอรูนชั่งน้ำหนักจริงไว้ด้วย จึงเทียบสมการชีวมวลได้

| สมการ | median APE | ใกล้ค่าจริงกว่า |
|---|---:|---:|
| Chave 2014 | 13.999223% | 37 ต้น |
| T-VER `mixed_deciduous` | 20.850468% | 24 ต้น |

ตารางนี้คิดจากขนาดที่วัดด้วยเทป ถ้าเริ่มจาก point cloud ทั้งเส้น Chave จะได้ 27.302615% และส่วนที่มาจากการวัดคือ 5.800567% แปลว่าความคลาดเคลื่อนส่วนใหญ่มาจากตัวสมการ

ที่มาของทุกตัวเลขอยู่ใน [CAMEROON_EVIDENCE_CHAIN.md](docs/ml/CAMEROON_EVIDENCE_CHAIN.md) และ [core_demo_manifest.json](docs/evidence/core_demo_manifest.json)

### สิ่งที่ตัวเลขชุดนี้ยังไม่ได้พิสูจน์

- ทั้งสองชุดเป็นต้นไม้เดี่ยว จึงยังไม่ได้ทดสอบการแยกต้นในแปลงจริง
- ชุดแคเมอรูนลอกใบออกแล้ว จึงยังไม่ได้ทดสอบการแยกเนื้อไม้กับใบในเขตร้อน
- ยังไม่เคยทดสอบกับต้นไม้ในไทย และ T-VER ซึ่งเป็นวิธีของไทยถูกตรวจกับต้นไม้แอฟริกา

## ทำงานอย่างไร

1. แยกพื้นดินออกด้วย percentile grid
2. ปรับความสูงให้เทียบกับพื้นด้วย KNN-IDW
3. สร้างแผนที่ความสูงเรือนยอด
4. แยกเป็นรายต้นด้วย watershed
5. แยกเนื้อไม้ออกจากใบด้วย `tlsep`
6. วัดเส้นผ่านศูนย์กลาง ความสูง และปริมาตรลำต้น
7. รับชนิดไม้จากผู้ใช้ เพราะตัวจำแนกชนิดไม้ยังไม่ได้เทรน
8. คำนวณชีวมวล คาร์บอน และ CO₂e ด้วย Chave 2014 หรือค่าใน `species_db.csv`

รายละเอียดแต่ละขั้นอยู่ใน [PIPELINE.md](docs/ml/PIPELINE.md)

### เรื่อง PointNet++

เราเทรน PointNet++ มาแทน `tlsep` ในขั้นที่ 5 ด้วย แต่ยังไม่เปิดใช้ บนชุด Wan 2021 ได้ Wood IoU 0.418, Leaf IoU 0.808, Mean IoU 0.613 และ Accuracy 0.831 ปัญหาคือข้อมูลชุดเดียวกันถูกใช้เลือก epoch ที่ดีที่สุดด้วย ตัวเลขจึงเชื่อเต็มที่ไม่ได้

จะเปลี่ยนมาใช้ก็ต่อเมื่อชนะ `tlsep` บนข้อมูลอิสระโดยที่ค่าการวัดอื่นไม่แย่ลง เงื่อนไขนี้เขียนเป็นโค้ดไว้ใน `services/ml/pipeline/provenance.py` และบันทึกผลทั้งหมดอยู่ใน [WOODLEAF_RESULTS.md](docs/ml/WOODLEAF_RESULTS.md)

## อะไรใช้ได้แล้วบ้าง

| ส่วน | สถานะ |
|---|---|
| ประมวลผล point cloud ด้วย `tlsep` | ใช้ได้ รันซ้ำแล้วได้ผลเดิม |
| คำนวณชีวมวลด้วย Chave 2014 | ใช้ได้ |
| ตาราง T-VER ของ อบก. | ถอดครบแล้ว แต่แถวป่าสนสองใบให้มวลเกินจริง |
| API `/upload/analyze` | ใช้ได้ คืนผลในคำตอบเดียว |
| หน้าเว็บดูผลสามมิติ | ใช้ได้ |
| PointNet++ | อยู่ในขั้นทดลอง |
| จำแนกชนิดไม้ และสมการรายชนิด | ยังใช้ไม่ได้ |
| แผนที่ GIS, ตลาดซื้อขาย, ใบรับรอง | เป็นแผน ยังไม่ได้ทำ |

ตารางฉบับเต็มอยู่ใน [CAPABILITY_MATRIX.md](docs/CAPABILITY_MATRIX.md)

## รันในเครื่อง

ตัวประมวลผล

```powershell
cd services/ml
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pipeline.main process --input plot.las --output result.json --backend tlsep
```

API

```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

หน้าเว็บ

```powershell
cd apps/web
npm install
npm run dev
```

ถ้าอยากเช็กว่าเครื่องคุณได้ผลตรงกับเรา ให้รันชุดตัวอย่าง ควรได้ 3 ต้น, 1036.09 kg C และ 3798.99 kg CO₂e ข้อมูลชุดนี้สังเคราะห์ขึ้น ใช้ดูว่ารันซ้ำได้ผลเดิมเท่านั้น

```powershell
cd services/ml
python scripts/run_core_demo.py --output-dir ../../temp/core-demo --repo-root ../..
cd ../..
python scripts/sync_truth.py --check
```

## โค้ดอยู่ตรงไหน

```text
apps/web/        หน้าเว็บและตัวดูสามมิติ (Next.js)
services/api/    API (FastAPI)
services/ml/     ตัวประมวลผล point cloud การเทรน และการวัดผล
docs/            สเปก หลักฐานของตัวเลข และบันทึกการตัดสินใจ
proposal/        ข้อเสนอโครงการฉบับเดิม เก็บไว้ดูย้อนหลัง
scripts/         ตัวตรวจว่าเอกสารตรงกับหลักฐาน
```

จะแก้โค้ดให้อ่าน [AGENTS.md](AGENTS.md) ก่อน ส่วน [DOCUMENT_STATUS.md](docs/DOCUMENT_STATUS.md) บอกว่าเอกสารไหนเป็นปัจจุบันและเอกสารไหนเก่าแล้ว

## กำลังทำอะไรต่อ

1. วัดลำต้นที่มีพูพอนให้ได้ ลองเพิ่มเพดานรัศมีแล้วผลไม่นิ่ง ต้องเปลี่ยนไปใช้รูปทรงที่ไม่ใช่วงกลม หรือวัดเหนือพูพอน
2. ทดสอบการแยกเนื้อไม้กับใบในป่าเขตร้อน
3. เทรนตัวจำแนกชนิดไม้
4. หาที่วาง API แบบถาวร
5. ตรวจสมการรายชนิดกับงานวิจัยต้นทาง

## License

[MIT](LICENSE)

ภาพด้านบนเรนเดอร์จาก [`RUBBER_plot_1.ply`](apps/web/public/demo/RUBBER_plot_1.ply) ใน repo นี้
