# API

รับไฟล์ point cloud เรียกตัววัดใน `services/ml` แล้วคืนผลในคำขอเดียว ไม่มีฐานข้อมูล ไม่มีคิว และไม่เก็บไฟล์ไว้หลังตอบ ใช้ Supabase แค่ตรวจการเข้าสู่ระบบ

## ใช้งาน

ต้องติดตั้ง `services/ml` ก่อน เพราะ API เรียกมันเป็นโปรแกรมแยก

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install ../../contracts/python
pip install -e ".[dev]"
copy .env.example .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## เส้นทาง

ทุกเส้นทางขึ้นต้นด้วย `/api/v1`

| เส้นทาง | ทำอะไร |
|---|---|
| `POST /upload/analyze` | วิเคราะห์ไฟล์ ส่ง `input_mode` เป็น `plot` หรือ `single_tree` และ `species` ถ้ารู้ |
| `GET /upload/segmented/{id}` | point cloud ที่แยกไม้กับใบแล้ว หมดอายุเอง |
| `GET /upload/species` | ชนิดไม้ที่ระบบรู้ความหนาแน่น |
| `GET /health` และ `/health/pipeline` | เซิร์ฟเวอร์เปิดอยู่ไหม และตัววัดใช้ได้จริงไหม |
| `GET /auth/me` | ผู้ใช้ที่เข้าสู่ระบบ |
| `POST /runs/analyze` | Run v2 ปิดไว้ ตอบ 404 จนกว่าจะเปิดใน `.env` |

`POST /upload/las` ยังไม่ได้ทำ ตอบ 501

รูปแบบผลลัพธ์อยู่ใน `contracts/` ใช้ร่วมกับเว็บ แก้แล้วให้รัน `python scripts/export_analysis_contract.py` จากโฟลเดอร์หลัก

## ข้อจำกัดที่ตั้งไว้

- ตัดไฟล์ที่ใหญ่เกินตั้งแต่ยังรับไม่หมด
- วิเคราะห์พร้อมกันได้จำกัด ถ้าเต็มตอบ 503 ให้ลองใหม่
- เส้นทางวิเคราะห์ไม่ต้องเข้าสู่ระบบ จึงจำกัดจำนวนครั้งต่อผู้เรียก
- ข้อจำกัดนับแยกแต่ละ process ถ้าเปิดหลาย worker ต้องคูณเอง

ค่าทั้งหมดอยู่ใน `app/core/config.py`

## เทสต์

```powershell
pytest -q
mypy app
ruff check .
```

## เอาขึ้นเซิร์ฟเวอร์

ยังไม่มี API สาธารณะ `Dockerfile` รวมตัววัดไว้ด้วย และ CI ทดสอบว่าวิเคราะห์ไฟล์ได้จริง คำสั่ง build อยู่ที่หัวไฟล์ [`Dockerfile`](Dockerfile) ต้องส่งเลข commit เข้าไปด้วย ไม่งั้นผลจะบอกไม่ได้ว่ามาจากโค้ดชุดไหน
