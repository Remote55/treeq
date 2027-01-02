# แก้โค้ดใน TreeQ

วิธีตั้งเครื่องอยู่ใน [README](README.md#รันในเครื่อง) ถ้าสงสัยว่าทำไมระบบถึงเป็นแบบนี้ ลองหาใน [docs/decisions/](docs/decisions/) ก่อน

แตก branch จาก `main` ตั้งชื่อขึ้นต้นด้วย `feat/` `fix/` หรือ `docs/` แล้วเปิด pull request กลับเข้า `main`

หัว commit ให้บอกว่าอะไรผิด คนที่มาไล่ดูทีหลังจะได้รู้ว่าแก้ไปทำไม เช่น

```text
fix(ml): the wood densities were air-dry, and Chave takes basic
fix(web): the site still offered a backend that was removed two commits ago
```

## ก่อน push

รันในโฟลเดอร์ของส่วนที่แก้

| แก้ตรงไหน | รันอะไร |
|---|---|
| `apps/web` | `pnpm lint` และ `pnpm type-check` |
| `services/api` | `ruff check .` `mypy` และ `pytest` |
| `services/ml` | `ruff check pipeline/ tests/` และ `pytest` เฉพาะไฟล์ที่เกี่ยว |

อย่ารัน `pytest tests/` ของ `services/ml` ทั้งชุดในเครื่อง มันใช้เวลาเกือบครึ่งชั่วโมงและกินที่ดิสก์เยอะมาก ปล่อยให้ GitHub Actions รัน

Python ใช้บรรทัดละไม่เกิน 100 ตัวอักษร และห้ามมีภาษาไทยหรืออีโมจิในไฟล์ `.py` เพราะ console ของ Windows ภาษาไทยเป็น cp874 เจอตัวที่พิมพ์ไม่ได้แล้วโปรแกรมจะตาย

## ถ้าแตะตัวเลขในเอกสาร

ตัวเลขทุกตัวต้องคำนวณซ้ำได้จากไฟล์ที่ commit ไว้ เปิด venv ของ `services/ml` แล้วรันสองตัวนี้จากโฟลเดอร์หลักก่อนเปิด PR

```bash
python scripts/sync_truth.py --check
python -m pytest scripts/tests/ --no-cov
```

ผลที่ออกมาแย่ก็ให้ commit ด้วย และอย่าปรับค่าด้วยข้อมูลชุดเดียวกับที่ใช้วัดผล

## ถ้าเปลี่ยนเรื่องใหญ่

เขียนเหตุผลไว้ใน `docs/decisions/` ใช้เลขถัดจากไฟล์ล่าสุด แก้ API ก็อัปเดต [docs/API.md](docs/API.md) ด้วย
