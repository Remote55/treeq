# ตัววัดต้นไม้

รับ point cloud แล้วคืนขนาดลำต้น ความสูง ปริมาตร และคาร์บอนของแต่ละต้นเป็น JSON ใช้ numpy กับ scipy รันบน CPU

## ใช้งาน

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install ../../contracts/python
pip install -e ".[dev]"

python -m pipeline.main process --input plot.las --output result.json --input-mode plot
python -m pipeline.main process --input tree.ply --output result.json --input-mode single_tree
```

ต้องบอกเองว่าไฟล์เป็นต้นเดียวหรือทั้งแปลง ระบบไม่เดาให้ ส่งต้นเดียวเป็นแปลงจะวัดคลาดเคลื่อนกว่าหรือวัดไม่ได้ ส่งแปลงเป็นต้นเดียวอาจได้ตัวเลขผิดที่ดูน่าเชื่อ

อ่าน `.las` `.laz` `.ply` `.txt` `.xyz` และ `.csv` หน่วยเป็นเมตร ไฟล์ที่เกิน 200,000 จุดจะถูกสุ่มให้เหลือเท่านั้น และบันทึกจำนวนเดิมไว้ในผล

## ทำงานอย่างไร

| ขั้น | ไฟล์ | วิธี |
|---|---|---|
| 1 พื้นดิน | `ground_classification.py` | จุดล่างสุดในช่อง 1 ม. ตัดช่องที่ลอยสูงเกินความชันที่เป็นไปได้ |
| 2 ความสูงจากพื้น | `height_normalization.py` | เฉลี่ยพื้นรอบตัวถ่วงตามระยะ |
| 3–4 แยกต้น | `tree_segmentation.py` | หาลำต้นก่อน แล้วแบ่งเรือนยอดตามเส้นทางที่ใกล้ที่สุด |
| 5 แยกไม้กับใบ | `wood_leaf_separation.py` | `tlsep` ดูรูปทรงรอบแต่ละจุด ส่วน PointNet++ เป็น Experimental และไม่ได้ใช้ |
| 6 วัดขนาด | `qsm.py` | ลากวงกลมที่ 1.3 ม. แล้วไล่ลำต้นขึ้นไป |
| 7 ชนิดไม้ | `species_classifier.py` | Stub ผู้ใช้ต้องบอกเอง |
| 8 คาร์บอน | `allometric.py` | Chave 2014 หรือตาราง T-VER ใน `tver.py` |

ต้นเดียวข้ามขั้น 1–4 ไปใช้ `single_tree.py`

รายละเอียดอยู่ใน [PIPELINE.md](../../docs/ml/PIPELINE.md)

## แม่นแค่ไหน

| ทดสอบกับ | อ่านที่ |
|---|---|
| ต้นเดี่ยวที่โค่นวัดจริง | [Demol](../../docs/ml/DEMOL_EVIDENCE_CHAIN.md), [Cameroon](../../docs/ml/CAMEROON_EVIDENCE_CHAIN.md) |
| แปลงป่าจริงที่มีเฉลย | [PLOT_EVALUATION_PROTOCOL.md](../../docs/ml/PLOT_EVALUATION_PROTOCOL.md) |
| วงกลมที่จุดน้อยเกินไป | [DBH_SUPPORT.md](../../docs/ml/DBH_SUPPORT.md) |

ต้นที่วัดไม่ได้จะคืนรหัสเหตุผลแทนตัวเลข ไม่ใช่ศูนย์

## เทสต์

```powershell
pytest tests/test_dbh_support.py -q -o addopts=''
ruff check pipeline/ training/ scripts/ tests/
```

รันเฉพาะไฟล์ที่เกี่ยว ชุดเต็มใช้ราว 29 นาทีและควรให้ GitHub Actions รัน เทสต์ที่ต้องใช้ข้อมูลต้นไม้จริงจะข้ามไปถ้าไม่มีไฟล์ ดู [WHAT_CI_DOES_NOT_CHECK.md](../../docs/ml/WHAT_CI_DOES_NOT_CHECK.md)

สร้างหลักฐานที่เผยแพร่ใหม่ด้วย `scripts/derive_*_evidence.py` ห้ามแก้ไฟล์ใน `docs/evidence/` เอง

## ส่วนที่ไม่ได้ใช้ในเส้นทางหลัก

`training/` กับ `pointnet_tiled.py` เป็นของ PointNet++ ที่ทดสอบแล้วไม่ผ่าน `runpod_handler.py` กับ `Dockerfile.gpu` เตรียมไว้สำหรับ GPU ที่ยังไม่มี `protocols/` กับ `run_cli.py` เป็น Run v2 ที่ปิดอยู่
