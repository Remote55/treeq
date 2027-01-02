# AGENTS.md — TreeQ

สำหรับ AI ทุกตัวที่เปิด repo นี้ ตอบผู้ใช้เป็นภาษาไทย

ไฟล์นี้มีแค่คำสั่งกับข้อควรระวังตอนแก้โค้ด เป้าหมาย สถานะ และกติกาหลักของโปรเจกต์อยู่ใน [`CLAUDE.md`](CLAUDE.md) อ่านอันนั้นก่อน

ถ้าเอกสารขัดกับโค้ดให้เชื่อโค้ด ถ้าตัวเลขขัดกันให้เชื่อไฟล์ใน `docs/evidence/`

## อะไรอยู่ตรงไหน

```
services/ml/    ตัววัดต้นไม้ numpy กับ scipy ไม่ใช้ GPU
services/api/   FastAPI ตอบผลในคำขอเดียว ไม่มีฐานข้อมูลและไม่มีคิว
apps/web/       Next.js หน้าแรก หน้าสาธิต และหน้าดูโมเดล 3 มิติ
contracts/      รูปแบบผลวิเคราะห์ที่ API กับเว็บใช้ร่วมกัน
docs/evidence/  ผลวัดที่เผยแพร่ แก้ด้วยสคริปต์เท่านั้น
scripts/        ตัวตรวจว่าเอกสารตรงกับหลักฐาน
```

`docs/learning/`, `docs/superpowers/`, `docs/handoffs/`, `proposal/` กับ `memory/` เป็นบันทึกเก่า ไม่ใช่สถานะปัจจุบัน

## คำสั่ง

ทุกส่วนต้องลง `contracts` ก่อน

```powershell
# services/ml
pip install ../../contracts/python
pip install -e ".[dev]"
pytest tests/test_qsm_volume.py -q -o addopts=''     # รันเฉพาะไฟล์ที่เกี่ยว ชุดเต็มใช้ราว 29 นาที
ruff check pipeline/ training/ scripts/ tests/

# services/api
pip install ../../contracts/python
pip install -e ".[dev]"
pytest -q
mypy app
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# โฟลเดอร์หลัก
pnpm install
pnpm web:dev
python scripts/sync_truth.py --check            # เอกสารตรงกับหลักฐานไหม
python scripts/judge_demo_manifest.py check     # ชุดสาธิตตรงกับ pipeline ที่ commit แล้วไหม
```

แก้ไฟล์ใน `services/ml/pipeline/` แล้วต้องสร้างชุดสาธิตใหม่หลัง commit ไม่งั้น CI จะแดง

## ข้อควรระวัง

1. Python ห้ามมีตัวอักษรนอก ASCII หน้าจอ Windows เป็น cp874 แล้วโปรแกรมจะล้ม
2. หน้าแรกของเว็บใช้ server component กับ Tailwind ห้าม styled-jsx เพราะเคยขึ้นเว็บจริงแล้วไม่มีสไตล์
3. สีจุดใน 3D viewer ต้องแปลง sRGB เป็น linear ด้วย `THREE.Color`
4. ไฟล์ใน `generated/` สร้างจากสคริปต์ ห้ามแก้เอง
5. ไฟล์ใน `apps/web/public/demo/` ผูก hash ไว้ ห้ามแก้
6. ตั้งค่า env บน Vercel ด้วย `vercel env add NAME production --value "<v>" --no-sensitive --force --yes` ส่งผ่าน pipe แล้วได้ค่าว่าง
7. รายงานและผลทดลองเดิมห้ามเขียนทับ ทำไฟล์ใหม่

## ตัวเลขที่ต้องพูดให้ครบ

- ไฟล์ต้นเดี่ยวที่ผู้ใช้อัปโหลด (200,000 จุด): DBH MAE `1.00102 cm` บน 61 จาก 65 ต้นของเบลเยียม และ `1.465556 cm` บน 27 จาก 61 ต้นของแคเมอรูน ที่เหลือไม่ได้ค่า
- การทดสอบที่ 20,000 จุดต่อต้น ซึ่งไม่ใช่สิ่งที่ผู้ใช้ได้: Demol 65 ต้น DBH MAE `1.261823 cm` เมื่อบังคับให้ตอบทุกต้น และ `0.970622 cm` บน 61 ต้นที่ระบบยอมตอบ, Height MAE `0.543323 m`, Volume MAPE `12.709844%` ไม่ใช่ผลของทั้งแปลงและไม่ใช่ผลของคาร์บอน
- ผลบนแปลงป่าจริงอยู่ใน [`PLOT_EVALUATION_PROTOCOL.md`](docs/ml/PLOT_EVALUATION_PROTOCOL.md) แย่กว่าต้นเดี่ยวมาก ห้ามยกตัวเลขต้นเดี่ยวไปอ้างแทน
- แยกไม้กับใบใช้ `tlsep` ส่วน PointNet++ เป็น Experimental และไม่ผ่านการทดสอบอิสระ ค่า Wood IoU `0.418` ของมันมาจากชุดที่ใช้เลือกโมเดลด้วย
- ตัวจำแนกชนิดไม้ยังเป็น Stub ผู้ใช้ต้องบอกชนิดเอง
- ผลเป็นค่าประมาณ ไม่ใช่คาร์บอนเครดิต
