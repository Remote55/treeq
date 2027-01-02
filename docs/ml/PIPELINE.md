# ML Pipeline Details — TreeQ Carbon Platform

> อธิบายอัลกอริทึมที่โค้ดปัจจุบันรันจริง ไม่ใช่ target architecture

---

<!-- TREEQ_TRUTH_START -->
### Verified truth snapshot (generated)

- Baseline: `tlsep` — **Implemented**.
- PointNet++: **Experimental**, not promoted; reviewed evidence never changes the default automatically.
- Wan 2021 held-out: Wood IoU `0.418`, Leaf IoU `0.808`, Mean IoU `0.613`, accuracy `0.831`. The held-out loader was also used for best-epoch selection.
- What an uploaded single-tree file returns, at 200,000 points: DBH MAE `1.00102 cm` over `61` of `65` Belgian trees and DBH MAE `1.465556 cm` over `27` of `61` tropical ones; the rest get no diameter. The two lines below measure the same trees on 20,000 points.
- Demol isolated-tree validation (65 trees): DBH MAE `0.970622 cm` over the `61` trees the shipped gate passes; ungated DBH MAE `1.261823 cm` and Volume MAPE `12.709844%` over all `65`. This is not an eight-stage or carbon validation.
- Cameroon destructive tropical validation (61 trees, 60 measurable): DBH MAE `1.256633 cm` over the `27` trees the shipped gate passes, `33` refused; ungated DBH MAE `12.422155 cm` over all `60` measurable trees when forced to answer. This cohort mean is not an upper bound on individual-tree error.
- Cameroon field-geometry allometric AGB, scored against harvested mass: Chave 2014 median APE `13.999223%` against T-VER `20.850468%`. The Chave median paired APE difference (cloud geometry minus field geometry) is `11.625593` percentage points, not a causal error decomposition. These clouds arrive leaf-stripped and are single trees, so this validates neither stage 5 nor stages 1-4, and Cameroon is not Thailand.
- FOR-instance V2 forest plots: `815` of `1654` trees found in `29` plots, precision `0.661`; mean F1 over the `9` collections `0.6068`, but only `0.2857` in the one tropical collection (`24` trees). `5` trees got a diameter, and there is no field diameter to check those against.
- Independent PointNet review: verdict `FAIL_METRICS`; candidate/baseline external macro Wood IoU `0.23728726507501768`/`0.1958779956856453`.
- Independent downstream candidate/baseline: DBH MAE `1.1591405814498605`/`1.1339476465903928` cm; Height MAE `0.9508502244897976`/`0.5433234000000015` m; Volume MAPE `21.74924193798788`/`18.928262273343613`%; measurable trees `49`/`65`.
- Deterministic core demo: `3` trees, `1036.29 kg C`, `3799.74 kg CO2e`; analyzed commit `d9484bf1a780` with a clean worktree.
- Species classification: **Stub**. Carbon stock/CO2e estimates are not certified credits.
<!-- TREEQ_TRUTH_END -->

## Overview

```text
Input .las/.laz/.ply/.txt/.xyz/.csv
  │
  ├─ 1. Lowest-rank-grid ground segmentation + slope filter
  ├─ 2. KNN-IDW height normalization
  ├─ 3. (CHM ไม่ได้ใช้ในเส้นทางนี้แล้ว)
  ├─ 4. Stem-seeded shortest-path tree segmentation
  ├─ 5. tlsep/PCA wood-leaf baseline
  │       └─ PointNet++ backend: Experimental, ต้องระบุ checkpoint
  ├─ 6. Closest-circle DBH + top height + tracked stem volume
  ├─ 7. Species classification: Stub / caller-supplied default
  └─ 8. species_db allometric or Chave fallback
          ↓
JSON: per-tree geometry, biomass, carbon stock, CO2e + run provenance
```

Algorithm identity ของแต่ละ run ถูกแนบใน `metadata.algorithms` จาก
`services/ml/pipeline/provenance.py` เพื่อไม่ให้ชื่อเชิงวิจัยถูกสับสนกับ implementation จริง

## Input and loading

`process_point_cloud()` อ่านไฟล์ด้วย `pipeline.field_eval.load_point_cloud()` และจำกัดจำนวนจุดด้วย
`max_points` ซึ่ง default เป็น 200,000 จุด เส้นทางนี้ไม่ได้ทำ outlier filtering หรือ voxel downsampling
โดยอัตโนมัติก่อน 8 ขั้น ดังนั้นเอกสารหรือ demo ต้องไม่กล่าวว่าทำ preprocessing สองอย่างนี้แล้ว

## Step 1: Ground segmentation

**Status:** Implemented
**Code identity:** `lowest_rank_grid_slope_filter`
**File:** `services/ml/pipeline/ground_classification.py`

โค้ดแบ่งแกน XY เป็นช่องขนาด 1 เมตร ใช้จุดที่ต่ำเป็นอันดับ 3 ของช่องเป็นระดับพื้น (ช่องที่มีจุดน้อยใช้อันดับ 1–2)
ช่องที่ระดับพื้นสูงกว่าช่องข้างเคียงเกินความชัน 45° บวก 0.5 เมตร ถือว่าเป็นใต้เรือนยอด ไม่มีพื้นในช่องนั้น
จุดต่ำต้องมีจุดต่ำอื่นยืนยันรวมกันอย่างน้อย 6 จุด ไม่อย่างนั้นถือว่าเป็นสัญญาณหลงใต้ดิน ไม่ใช้เป็นพื้นเช่นกัน นับจากช่องเดียวกันกับ 8 ช่องรอบๆ ก่อน ถ้าไม่พอ นับจุดในรัศมี 10 เมตรที่อยู่บนระนาบเดียวกัน (ราบ หรือเอียง 0.5 ไปทางใดทางหนึ่งใน 8 ทิศ คลาดได้ไม่เกินความชัน 0.3 บวก 0.5 เมตร) เพราะใต้เรือนยอดทึบพื้นจริงก็โผล่มาแค่จุดสองจุด ทางหลังนี้ใช้ไม่ได้ถ้าช่องรอบๆ เป็นผิวเรียบอยู่เหนือจุดนั้นแล้ว เพราะผิวเรียบคือพื้นจริง ส่วนใต้เรือนยอดไม่เรียบ
แล้วจัดจุดที่สูงไม่เกินระดับพื้น + 0.3 เมตรเป็น ground

```python
classify_ground_array(points, grid_resolution=1.0, z_threshold=0.3)
```

นี่เป็น heuristic ที่อ้างอิงแนวคิด ground filtering แต่ **ไม่ใช่ Cloth Simulation Filter (CSF)**
และไม่ได้เรียก PDAL ใน array pipeline ปัจจุบัน CSF เป็น target/future replacement เท่านั้น

## Step 2: Height normalization

**Status:** Implemented
**Code identity:** `knn_idw`
**File:** `services/ml/pipeline/height_normalization.py`

สร้าง `cKDTree` จาก ground points แล้วประมาณ terrain Z ใต้แต่ละจุดด้วย inverse-distance weighted mean
ของ ground neighbors ใกล้สุด default 5 จุด จากนั้นคำนวณ `z_normalized = z - terrain_z`

โค้ดปัจจุบัน **ไม่ใช่ TIN interpolation**

## Step 3: Canopy Height Model

**Status:** Implemented แต่ `process_points` ไม่ได้เรียกแล้ว ขั้นแยกต้นไม่ใช้ raster เก็บไว้เป็นตัวเทียบ
**Code identity:** `not_run` (ผลที่ออกก่อนเปลี่ยนวิธีบันทึกไว้เป็น `max_z_morphology`)
**File:** `services/ml/pipeline/canopy_height_model.py`

Rasterize maximum normalized Z ต่อ cell ที่ resolution default 0.5 เมตร แล้วใช้ morphological closing
ขนาด 2×2 เพื่อเติม empty cells บางส่วน

โค้ดปัจจุบัน **ไม่ใช่ full multi-threshold pit-free CHM** ของ Khosravipour et al. 2014;
pit-free เป็น Phase 2 target ที่ระบุใน source comments

## Step 4: Individual-tree segmentation

**Status:** Implemented
**Code identity:** `stem_seeded_shortest_path`
**File:** `services/ml/pipeline/tree_segmentation.py` (`segment_trees`)

1. หาลำต้นจากจุดที่สูง 0.5–5 เมตร ตรงไหนมีจุดต่อเนื่องในแนวตั้งเด่นกว่ารอบข้าง ตรงนั้นคือลำต้น
2. ให้แต่ละลำต้นรับจุดที่เดินมาถึงได้ด้วยระยะทางสั้นที่สุดผ่านตัว point cloud
3. เรือนยอดที่ไม่มีลำต้นไหนเดินถึง ใช้ยอดเป็นจุดเริ่มแทน
4. ตัดสิ่งที่เตี้ยกว่า 3 เมตรหรือมีจุดน้อยกว่า 10 จุดออก จุดที่ต่ำกว่า 0.2 เมตรไม่เป็นของต้นไหน

ผลคือ integer tree IDs โดย `0` หมายถึง unassigned ที่มาของวิธีและผลวัดอยู่ใน
[TREE_DETECTION.md](TREE_DETECTION.md) วิธีเดิม (`watershed_segmentation`) เก็บไว้เป็นตัวเทียบ

## Step 5: Wood-leaf segmentation

### tlsep baseline

**Status:** Implemented และเป็น default
**Code identity:** `tlsep`
**File:** `services/ml/pipeline/wood_leaf_separation.py`

implementation เป็น TLSeparation-inspired local PCA heuristic: คำนวณ eigenvalue ratios,
linearity, planarity และ verticality จาก K-nearest neighbors แล้วให้ class `0=wood`, `1=leaf`
ไม่ต้องใช้ checkpoint และทำงานบน CPU ได้

### PointNet++ candidate

**Status:** Experimental, not promoted
**Code identity:** `pointnet`
**Files:** `services/ml/pipeline/wood_leaf_separation.py`, `services/ml/training/pointnet2_seg.py`

backend นี้ต้องรับ `.pt` checkpoint อย่างชัดเจน จุดน้อยกว่า 512 จุดจะ fallback ไป heuristic
ผล Wan ที่บันทึกไว้คือ Wood IoU 0.418, Leaf IoU 0.808, Mean IoU 0.613 และ accuracy 0.831
เป็น spatially separated development split with a 2.5 m excluded band; native tree IDs are unavailable,
and the same dev loader selected the epoch. ดังนั้น spatial split นี้ไม่พิสูจน์ unseen-tree separation
และไม่ใช่ independent final-test หรือ promotion evidence; PointNet++ จึงห้ามเรียกว่า production default

Promotion gate อยู่ใน `pipeline.provenance.evaluate_promotion()` และต้องผ่าน Wood IoU improvement,
DBH/height/volume non-regression, measurable-tree count, checkpoint identity, training provenance และ
reproducible independent real test พร้อมกัน

## Step 6: QSM-derived geometry

**Status:** Implemented with limitations
**Code identity:** `closest_circle_dbh_tracked_stem_taper_tree` (ก่อน 0.5.0 คือ `ransac_dbh_maxz_height_taper_volume`)
**File:** `services/ml/pipeline/qsm.py`

- **DBH** จาก wood points ใน slice รอบ 1.3 เมตร หนา 0.3 เมตร เลือกวงกลมที่อยู่ใกล้จุดที่สุด แล้วปรับละเอียดอีกรอบ
  ปฏิเสธเมื่อจุด 90% กองอยู่ในส่วนโค้งที่แคบกว่า 100 องศา หรือขนาดยังกำกวมเกิน ±5 ซม. โดยเผื่อว่าลำต้นไม่กลมไว้ 10% ต้นที่ใหญ่กว่าราว 55 ซม. จึงต้องเห็นมากกว่าด้านเดียว ดู [DBH_SUPPORT.md](DBH_SUPPORT.md)
- **ความสูง** จุดสูงสุด ยกเว้นจุดเดียวหรือสองจุดที่ลอยเหนือต้นไม้โดยมีช่องว่างข้างใต้เกิน 2 เมตร
- **ปริมาตรลำต้น** ไล่วัดลำต้นขึ้นไปทีละแผ่น (`track_stem`) ถ้าตามได้ไม่ถึง 5 แผ่นใช้ `π/4 × DBH² × H × 0.403`
- **ปริมาตรทั้งต้น** `π/4 × DBH² × H × 0.587` ส่วนกิ่งคือค่านี้ลบลำต้น ไม่ได้วัดกิ่งโดยตรง

ดังนั้น implementation นี้ **ไม่ใช่ full TreeQSM** และห้ามเคลมว่าวัดปริมาตรกิ่ง

ความแม่นบนต้นเดี่ยวอยู่ใน truth snapshot ด้านบน ไม่ใช่ full eight-stage หรือ carbon validation

## Step 7: Species classification

**Status:** Stub
**Code identity:** `stub`
**File:** `services/ml/pipeline/species_classifier.py`

`load()`, `classify()` และ `classify_batch()` raise `NotImplementedError` ทั้งหมด
pipeline orchestrator ไม่เรียก ResNet; ใช้ `default_species` ที่ caller ส่งมาเพื่อเลือกสมการ allometric
หรือใช้ unknown-species fallback เมื่อไม่ส่งค่า

ResNet-50/TFLite, iNaturalist training data และ on-device inference เป็น roadmap ไม่ใช่สิ่งที่ทำเสร็จ

## Step 8: Allometric carbon calculation

**Status:** Implemented
**Code identity:** `species_db_or_chave_fallback`
**Files:** `services/ml/pipeline/allometric.py`, `services/ml/data/species_db.csv`

เส้นทาง `auto` เลือกดังนี้:

1. ถ้า species อยู่ใน CSV และมี `agb_a/agb_b/agb_c` ครบ ใช้สมการ species-specific
2. ไม่เช่นนั้นใช้ Chave 2014 pantropical equation กับ wood density จาก species หรือ default 600 kg/m³
3. เพิ่ม below-ground biomass ด้วย root-to-shoot ratio
4. คูณ carbon fraction และ 44/12 เพื่อรายงาน carbon stock กับ CO₂e

```text
AGB_species = a × DBH^b × H^c
AGB_Chave   = 0.0673 × (ρ × DBH² × H)^0.976
BGB         = AGB × root_to_shoot
Carbon      = (AGB + BGB) × carbon_fraction
CO2e        = Carbon × 44/12
```

`species_db.csv` เป็น source of truth ของ coefficients ใน repo ปัจจุบัน การเทียบ coefficients ทุกแถวกับ
TGO Forestry Guideline 2017 ต้นฉบับยังเป็นงานค้าง จึงห้ามกล่าวว่าระบบผ่าน TGO certification

## Output and provenance

`PipelineResult.metadata` มี fields ที่ API validate ด้วย `AnalyzeMetadata`:

```json
{
  "pipeline_version": "0.5.1",
  "git_commit": "<40-character commit>",
  "git_dirty": false,
  "wood_leaf_backend": "tlsep",
  "checkpoint_sha256": null,
  "input_sha256": "<normalized XYZ SHA-256>",
  "algorithms": {
    "ground_segmentation": "lowest_rank_grid_slope_filter",
    "height_normalization": "knn_idw",
    "chm": "not_run",
    "tree_segmentation": "stem_seeded_shortest_path",
    "wood_leaf": "tlsep",
    "qsm": "closest_circle_dbh_tracked_stem_taper_tree",
    "species": "stub",
    "allometric": "species_db_or_chave_fallback"
  },
  "evidence_status": "baseline",
  "candidate_status": "candidate_not_evaluated",
  "n_input_points": 145123,
  "status": "ok"
}
```

`input_sha256` เป็น hash ของ normalized little-endian float64 XYZ array ไม่ใช่ raw file bytes

## Reproducible core demo

```powershell
cd services/ml
python scripts/run_core_demo.py --output-dir ../../temp/core-demo --repo-root ../..
```

runner สร้าง fixture seed 42, รัน `tlsep` path สองครั้ง แล้วบังคับให้ normalized JSON hash และ PLY hash
เท่ากัน Reviewed result อยู่ใน `docs/evidence/core_demo_manifest.json` และใช้ยืนยัน reproducibility เท่านั้น

## Known limits

- ground step ไม่ใช่ CSF
- CHM ไม่ใช่ full pit-free
- PointNet++ ยัง Experimental; reviewed verdict `FAIL_METRICS` จึงไม่ผ่าน promotion gate
- QSM path ไม่มี branch-level model และใช้ taper volume
- species classifier เป็น Stub
- Demol geometry ไม่ validate carbon
- carbon stock/CO₂e estimates ไม่ใช่ certified credits
- production API/worker deployment ยังไม่พร้อมต่อเนื่อง
