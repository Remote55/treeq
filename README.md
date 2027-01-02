<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/hero-still.webp">
  <img src="assets/readme/hero.webp" width="100%" alt="TreeQ แปลงยางพาราจากสแกนเลเซอร์สามมิติ หมุนช้าๆ">
</picture>

# TreeQ

เอาไฟล์สแกนเลเซอร์ของป่า (`.las` `.laz` `.ply`) มาแยกเป็นรายต้น วัดลำต้นกับความสูง แล้วประมาณว่าแต่ละต้นหนักเท่าไรและเก็บคาร์บอนไว้แค่ไหน ผลที่ได้มี hash ของไฟล์ต้นทางกับเลข commit ติดไปด้วย เผื่อต้องย้อนดูว่าตัวเลขมาจากไหน

ดูตัวอย่างบนเว็บได้ที่ [treeqcarbon.vercel.app](https://treeqcarbon.vercel.app) ถ้าจะวิเคราะห์ไฟล์ของตัวเองต้องรันในเครื่อง เพราะ API ยังไม่มีที่วางถาวร

ตัวเลขเป็นค่าประมาณ เอาไปขายเป็นคาร์บอนเครดิตไม่ได้

[![ML](https://github.com/Remote55/treeq/actions/workflows/ci-ml.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-ml.yml)
[![API](https://github.com/Remote55/treeq/actions/workflows/ci-api.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-api.yml)
[![Web](https://github.com/Remote55/treeq/actions/workflows/ci-web.yml/badge.svg)](https://github.com/Remote55/treeq/actions/workflows/ci-web.yml)

## วัดแม่นแค่ไหน

เทียบกับต้นไม้ที่นักวิจัยโค่นลงมาวัดจริง 126 ต้น จากข้อมูลเปิดสองชุด มีหนึ่งต้นที่วัดไม่ออก

| ชุดข้อมูล | จำนวนต้น | เส้นผ่านศูนย์กลางลำต้นคลาดไปเฉลี่ย |
|---|---:|---:|
| เบลเยียม (Demol 2021) | 65 | 0.90 ซม. |
| แคเมอรูน (Momo Takoudjou 2018) เฉพาะต้นที่ระบบยอมตอบ | 27 | 1.37 ซม. |
| แคเมอรูน ถ้าบังคับให้ตอบทุกต้น | 60 | 11.25 ซม. |

วัดที่ความสูง 1.30 ม. จากพื้น ชุดเบลเยียมมีความสูงกับปริมาตรให้เทียบด้วย คลาดไปเฉลี่ย 0.54 ม. กับ 11.5%

ที่แคเมอรูนต่างกันขนาดนั้นเพราะต้นใหญ่ๆ ในเขตร้อนมีพูพอน หน้าตัดไม่กลม แต่โค้ดวัดด้วยการหาวงกลม ต้นไหนวัดแล้วดูไม่น่าเชื่อจะได้ `QSM_LOW_FIT_QUALITY` แทนตัวเลข ชุดนี้โดนไป 33 ต้น เคยลองขยายรัศมีสูงสุดให้รับต้นใหญ่ได้ ผลคือต้นที่ 99 ซึ่งเดิมวัดได้ตรง 108.5 ซม. กลายเป็น 256.8 ซม. เลยปล่อยไว้แบบเดิม

ตัวกรองนี้ก็ยังพลาดได้ ต้นที่ 95 ได้คะแนนเต็ม แต่วัดออกมา 11.5 ซม. ทั้งที่ของจริง 20.4 ซม.

### น้ำหนักกับคาร์บอน

ชุดแคเมอรูนชั่งน้ำหนักต้นไม้ไว้ด้วย เลยเอามาลองสมการได้ ใช้ Chave 2014 แล้วค่ากลางของความคลาดเคลื่อนอยู่ที่ 14.0% ใช้สมการป่าเบญจพรรณของ T-VER ได้ 20.9% สองตัวนี้คิดจากขนาดที่วัดด้วยเทป ถ้าให้ระบบวัดจาก point cloud เอง Chave จะแย่ลงเป็น 27.3%

ตัวเลขเต็มและวิธีวัดอยู่ใน [CAMEROON_EVIDENCE_CHAIN.md](docs/ml/CAMEROON_EVIDENCE_CHAIN.md) กับ [core_demo_manifest.json](docs/evidence/core_demo_manifest.json)

### ยังไม่ได้ลองกับอะไร

ต้นไม้ไทย ยังไม่เคยลองเลยสักต้น

ทั้งสองชุดเป็นไฟล์ต้นเดี่ยว เลยยังไม่รู้ว่าแยกต้นในแปลงจริงได้แม่นแค่ไหน และชุดแคเมอรูนลอกใบออกมาให้แล้ว การแยกไม้กับใบในป่าเขตร้อนก็ยังไม่ได้ทดสอบเหมือนกัน

## ทำงานอย่างไร

1. แยกพื้นดินออกจากจุดต่ำสุดของแต่ละช่อง 1 เมตร
2. ปรับความสูงให้เทียบกับพื้น (KNN-IDW)
3. หาตำแหน่งลำต้น
4. แยกเป็นรายต้น โดยให้แต่ละลำต้นรับเรือนยอดที่เชื่อมถึงกัน
5. แยกไม้ออกจากใบด้วย `tlsep`
6. วัดเส้นผ่านศูนย์กลาง ความสูง และปริมาตรลำต้น
7. รับชนิดไม้จากผู้ใช้ ถ้ารู้
8. คำนวณชีวมวล คาร์บอน และ CO₂e ด้วย Chave 2014

รายละเอียดอยู่ใน [PIPELINE.md](docs/ml/PIPELINE.md)

เคยเทรน PointNet++ มาแทน `tlsep` ในขั้นที่ 5 แต่ยังไม่ได้ใช้ ตอนลองกับต้นไม้ชุดเบลเยียมที่มันไม่เคยเห็น วัดต่อได้แค่ 49 จาก 65 ต้น ส่วน `tlsep` วัดได้ครบ โค้ดเลยล็อกไว้จนกว่าจะชนะได้จริง ผลทั้งหมดอยู่ใน [WOODLEAF_RESULTS.md](docs/ml/WOODLEAF_RESULTS.md)

## อะไรยังใช้ไม่ได้

ตัวจำแนกชนิดไม้ยังไม่ได้เทรน สมการรายชนิดปิดไว้จนกว่าจะตรวจกับงานวิจัยต้นทาง แผนที่ GIS ตลาดซื้อขาย และใบรับรองยังเป็นแค่แผน

ตาราง T-VER ของ อบก. ใส่ไว้ครบแล้ว แต่แถวป่าสนสองใบอย่าเพิ่งใช้ ต้นหนา 30 ซม. สูง 20 ม. มันให้มา 3,258 กก. ทั้งที่ไม้ตันขนาดเท่ากันหนักแค่ 1,414 กก. ([TVER_EQUATIONS.md](docs/ml/TVER_EQUATIONS.md))

สถานะของแต่ละส่วนดูได้ใน [CAPABILITY_MATRIX.md](docs/CAPABILITY_MATRIX.md)

## รันในเครื่อง

ต้องมี Python 3.11 ขึ้นไป ถ้าจะเปิดหน้าเว็บด้วยต้องมี Node.js 20 กับ pnpm

ตัวประมวลผล

```powershell
cd services/ml
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install ../../contracts/python
pip install -e ".[dev]"
python -m pipeline.main process --input plot.las --output result.json --backend tlsep
```

API เรียกตัวประมวลผลข้างบนอีกที ให้ติดตั้งอันนั้นก่อน

```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install ../../contracts/python
pip install -e .
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

หน้าเว็บ รันจากโฟลเดอร์หลัก

```powershell
pnpm install
pnpm web:dev
```

อยากเช็กว่าเครื่องคุณได้ผลตรงกันไหม ให้รันชุดตัวอย่าง ควรได้ 3 ต้น, 1036.09 kg C และ 3798.99 kg CO₂e ต้นไม้ชุดนี้สร้างขึ้นมาเอง ใช้ดูได้แค่ว่ารันซ้ำแล้วได้เท่าเดิม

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
docs/            สเปก ที่มาของตัวเลข และบันทึกการตัดสินใจ
proposal/        ข้อเสนอโครงการฉบับเดิม
scripts/         ตัวตรวจว่าเอกสารตรงกับผลที่วัดได้
```

จะแก้โค้ดอ่าน [CONTRIBUTING.md](CONTRIBUTING.md) ก่อน เอกสารใน `docs/` บางไฟล์เก่าแล้ว เช็กได้ที่ [DOCUMENT_STATUS.md](docs/DOCUMENT_STATUS.md)

## งานถัดไป

1. วัดต้นที่มีพูพอนให้ได้ ต้องเลิกหาวงกลม หรือไม่ก็วัดเหนือพูพอนแบบที่ทีมแคเมอรูนทำ
2. ลองแยกไม้กับใบในป่าเขตร้อน
3. เทรนตัวจำแนกชนิดไม้
4. หาที่วาง API
5. ตรวจสมการรายชนิดกับงานวิจัยต้นทาง

## License

[MIT](LICENSE)

ภาพบนสุดเรนเดอร์จาก [`RUBBER_plot_1.ply`](apps/web/public/demo/RUBBER_plot_1.ply) ใน repo นี้
