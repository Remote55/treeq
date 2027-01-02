# TreeQ: แบบปรับโครงสร้างเพื่อการวัดและตรวจหลักฐานชีวมวล

วันที่: 11 กันยายน 2026 · สถานะ: **ข้อเสนอการออกแบบที่พร้อมตรวจทาน ยังไม่ใช่ระบบที่ implement หรือ deploy แล้ว**

ฐานที่ตรวจ: commit `6ae2e4816afe80071d1b60f032d1677facfacee6` และ audit วันที่ 10–11 กันยายน 2026 การเขียนเอกสารนี้ไม่ได้เปลี่ยนผลทดลองเก่า ไม่ได้ฝึกโมเดล และไม่ได้สร้างผล benchmark ใหม่

## 1. คำตัดสินหลัก

**ควรรื้อขอบเขตผลิตภัณฑ์ การรับข้อมูล สัญญาผลลัพธ์ และวิธีรับรองผลก่อนเปลี่ยนโมเดล** ให้ TreeQ เป็นเครื่องมือวัดโครงสร้างต้นไม้จาก TLS และตรวจค่าประมาณชีวมวล โดยมีหลักฐานติดมากับผลทุกครั้ง

รุ่นแรกของโครงสร้างใหม่นี้ใช้ **TLS ของต้นไม้ที่แยกมาแล้ว** เป็นเส้นทางหลัก ทำงานด้วย CPU และเปิดให้ผู้ใช้ดูว่า DBH วัดจากหน้าตัดใด ระดับพื้นอ้างจากอะไร ชนิดไม้และความหนาแน่นมาจากไหน และเหตุใดค่าบางรายการจึงยังรายงานไม่ได้ งานตรวจจับต้นไม้ทั้งแปลงมีเส้นทางวิจัยแยกและเกณฑ์รับรองของตนเอง

คำว่า “ดีที่สุด” ในแผนนี้มีเกณฑ์ตรวจได้: ไม่สลับหลักฐาน ไม่เติมค่าที่ไม่มีข้อมูล ตรวจแหล่งอ้างอิงได้ รันซ้ำได้ในขอบเขตที่ประกาศ รายงานต้นที่วัดไม่ได้ และวัดประสิทธิภาพบนเครื่องจริง ส่วนการชนะทุกงานที่เคยมีมาหรือได้รับการตีพิมพ์ยังเป็นสิ่งที่รับรองไม่ได้

ข้อจำกัดตั้งต้นมาจาก `CLAUDE.md`: พัฒนาคนเดียว งบนักศึกษา ใช้ open data ไม่มีเครื่อง TLS และไม่ต้องมี GPU ใน production จึงไม่เพิ่มตลาดเครดิต แอปถ่ายภาพ ระบบสมาชิกหลายระดับ หรือบริการกระจายหลายตัวในรุ่นนี้

## 2. สิ่งที่มีอยู่จริงและผลต่อการออกแบบ

| หลักฐานจาก audit | ความหมายต่อการรื้อ |
|---|---|
| มี geometry primitives, allometric unit tests, CPU `tlsep`, provenance และ frozen artifacts แล้ว | เก็บเป็นฐานอ้างอิงและ regression ไม่ต้องเขียนสูตรใหม่ทั้งหมด |
| API เรียก plot CLI เสมอ แต่หลักฐาน geometry สำคัญมาจาก isolated-tree protocols | เพิ่ม mode และ protocol ที่ระบุชัดก่อนอ้างว่าเว็บให้ผลตามงานประเมินเดิม |
| พบผลของไฟล์ A ไปแสดงใต้ชื่อไฟล์ B ได้เมื่อเปลี่ยนไฟล์ระหว่างรอ | ให้ run identity และ input hash เป็นเงื่อนไขก่อนแสดงทั้งตัวเลขและภาพ |
| runtime URL ที่รับได้อาจเป็น tunnel ของผู้อื่น และ client แนบ session JWT | รื้อ trust boundary ของ API origin ไม่ให้ข้อมูลจากลิงก์กำหนดปลายทางของ credential |
| PLY header และ CHM extent สามารถขอ allocation มหาศาล | ตรวจงบทรัพยากรก่อน allocation และก่อนรับงาน ไม่พึ่งเพียงขนาดไฟล์ |
| species classifier เป็น stub; PointNet มี verdict `FAIL_METRICS` | ถอดออกจาก capability หลัก เก็บผลล้มเหลวและโค้ดวิจัยอย่างชัดเจน |
| Demol 65 ต้นให้ DBH MAE 0.898318 cm และ Height MAE 0.543323 m ใน protocol เดิม | เป็นหลักฐานของ protocol นั้น รวมทั้งประวัติการปรับเทียบบน cohort นี้ ไม่ใช่คำรับรอง API ใหม่ |
| Cameroon มี 61 ต้น; geometry usable 60; gate รับ 27 และปฏิเสธ 33; DBH MAE ในกลุ่มรับประมาณ 1.369868 cm | ต้องแสดง denominator และ selection ทุกครั้ง ไม่ย่อเป็น “แม่น 1.37 cm” โดยไม่มีเงื่อนไข |
| ผล harvested AGB มีอยู่ แต่ไม่ได้วัดรากหรือ carbon fraction ทางเคมี | แยกความถูกต้องของ AGB ออกจากสมมติฐาน BGB และการแปลง carbon |
| CI ผ่าน แต่ checks ที่ต้องมี raw data/checkpoint บางส่วนถูก skip | software gate และ scientific evidence gate ต้องแยก และระบุว่าข้อมูลจริงถูกรันหรือไม่ได้รัน |

ตัวเลขข้างต้นอ้างหลักฐานที่ตรวจใน audit ไม่ใช่ผลการทดลองซ้ำในรอบออกแบบ ดู [audit รวม](../../audits/2026-09-11-project-audit.md), [ML audit](../../audits/2026-09-11-ml-audit.md), [API audit](../../audits/2026-09-11-api-audit.md) และ [verification record](../../audits/2026-09-11-verification.json)

## 3. ทางเลือกและข้อเสนอที่เลือก

| ทางเลือก | ข้อดี | ต้นทุนและความเสี่ยง | ข้อเสนอ |
|---|---|---|---|
| เปลี่ยนส่วนสำคัญเป็นช่วง ๆ โดยมี contract ใหม่และ baseline เดิม | ตรวจผลต่างได้ ส่งมอบทีละส่วน รักษาประวัติหลักฐาน | มี adapter ชั่วคราว ต้องกำหนดจุดเลิกใช้ของเก่า | **เลือกทางนี้** |
| ซ่อมบั๊กบนโครงเดิมอย่างเดียว | เริ่มเร็วและกระทบระบบน้อย | semantics ของ input/result และงาน viewer ที่ซ้ำกันยังทำให้ความผิดเดิมกลับมาได้ | ทำเฉพาะชุดปิดความเสี่ยงเร่งด่วนก่อนย้าย |
| ลบแล้วเขียนใหม่ทั้ง repository | จัดชื่อและโฟลเดอร์ได้สะอาดตั้งแต่ต้น | สูญเสีย baseline, เสี่ยงนำบั๊กเดิมกลับมา, ใช้เวลาทำ plumbing ซ้ำโดยไม่เพิ่มหลักฐานวิทยาศาสตร์ | ไม่เลือกเป็นวิธีดำเนินงาน |

“รื้อหมด” จึงหมายถึงทบทวนทุกส่วนและย้ายทุกส่วนที่ขัดกับข้อกำหนดใหม่ ไม่ใช่ลบผลทดลองและโค้ดที่พิสูจน์ประโยชน์แล้ว การย้ายหนึ่งขั้นต้องอ่านผลเก่าได้ เปรียบเทียบได้ และย้อนกลับไป release ที่แก้ช่องโหว่แล้วได้

## 4. อะไรเก็บ อะไรรื้อ อะไรนำออก

| ส่วนปัจจุบัน | การตัดสินใจ | รูปแบบใหม่/เงื่อนไข |
|---|---|---|
| Next.js, TypeScript, Tailwind | เก็บ | เปลี่ยน workflow และ state ownership ไม่เปลี่ยน framework เพื่อภาพลักษณ์ |
| Three.js viewer | เก็บ renderer แล้วปรับ | ใช้ดู raw/segmented/measurement overlays พร้อม source legend; รักษา sRGB → linear |
| landing ที่มี client canvas | สร้างหน้า landing ใหม่ | server component + Tailwind ตามกติกา repo; แสดงภาพและผลที่อ้างอิงได้ ส่วน 3D อยู่ใน workbench |
| viewer page และ demo orchestration ที่แยกกัน | รวมแกนใหม่ | controller เดียว, contract เดียว, source adapter สำหรับ frozen/live/local-preview |
| `demo-runtime.ts`, authenticated API routing | รื้อ | exact trusted origin; URL fragment/sessionStorage เปลี่ยนที่ส่ง JWT ไม่ได้ |
| browser PLY parser | ปรับโครง parser | bounded header/body parsing; worker; finite coordinates; quota ก่อนสร้าง typed array |
| FastAPI + subprocess runner | เก็บแนวทาง | HTTP → admission → application service → explicit protocol → report publisher |
| transient segmented store | รื้อ persistence metadata | directory ต่อ run, atomic publication, ownership, quota/expiry ที่รอด restart |
| `single_tree.py` | นำมาเป็นฐานแล้วแก้ contract | ไม่ถือ lowest populated bin เป็น ground truth; แยก quantity gates และ source ของ height |
| ground/CHM/watershed/plot path | แยก research capability | ไม่รันโดยเดาว่าไฟล์เป็นแปลง และต้อง cap allocation แม้เป็น experimental |
| `tlsep` | เก็บ baseline | label source ชัดเจน; วัด downstream และทรัพยากรประกอบ ไม่รับรองว่าแม่นทุกภูมิภาค |
| DBH/stem geometry primitives | เก็บและแยก module | protocol ระบุหน้าตัด/แกน/ground reference และเผย diagnostic ที่ดูได้ |
| taper/form-factor/crown residual | ลดระดับคำอ้าง | เรียกว่า modelled volume; ไม่เรียก measured whole-tree volume หรือ full TreeQSM |
| Chave implementation | เก็บสูตรที่ตรวจแล้ว | เพิ่ม domain/input gates และ snapshot parameter/source ทุก run |
| `species_db.csv` | เก็บเป็น authority ระหว่างย้าย | ไม่เปิดแถว coefficient ที่ถูกปิด; เมื่อ registry พร้อมให้ migrate ครั้งเดียวพร้อม parity check และเก็บ snapshot เก่า |
| species classifier stub | นำออกจากขั้นหลัก | ให้ผู้ใช้ระบุข้อมูลที่ทราบ พร้อมระดับแหล่งที่มาและทางเลือก “ไม่ทราบ” |
| PointNet++ | เก็บใน research | ไม่ติดตั้ง torch ใน production; promotion ต้องผ่าน independent gate ใหม่ |
| frozen evidence และ reports เก่า | เก็บต้นฉบับ | adapter อ่านข้อมูลตาม schema/semantics รุ่นเก่า ห้ามเขียนค่ารุ่นใหม่ทับ |
| async queue/DB/mobile ที่ถอดไปแล้ว | ไม่สร้างกลับ | แก้เอกสารและ dead script ที่ยังพูดถึง ไม่ถือว่าเป็นงานที่ต้องทำให้ครบ |
| marketplace/certification/annual credits | นำออกจาก product promise | ค่าประมาณ stock ครั้งเดียวไม่รองรับคำอ้างเหล่านี้ |

## 5. ขอบเขตผลิตภัณฑ์และประสบการณ์ใช้งาน

ผู้ใช้หลักคือผู้ที่มี TLS tree cloud หรือกำลังทำวิจัยด้วย open tree data ต้องการตรวจ DBH/height และศึกษาค่าประมาณชีวมวล ผู้ที่ไม่มีไฟล์ใช้ frozen example ซึ่งระบุ dataset, run version และประเภทหลักฐานไว้ชัดเจน

หน้าใช้งานหลักมีลำดับเดียว:

1. **เลือกข้อมูล:** อัปโหลดไฟล์หรือเปิดตัวอย่างที่มีอยู่ แสดงชนิดไฟล์ จำนวนจุด ขนาด หน่วย และที่มา ไม่มีผลวิทยาศาสตร์ก่อนรัน
2. **ตรวจความพร้อม:** ยืนยันหนึ่งต้น/หน่วย/แกนตั้ง/ground reference/สภาพใบและยอดต้น ชนิดไม้เลือกไม่ทราบได้ ระบบบอกว่าค่าใดคำนวณได้ด้วยข้อมูลปัจจุบัน
3. **วิเคราะห์:** แสดงสถานะตาม event ที่เกิดจริง ไม่มีแถบ “ครบ 8 ขั้น” เมื่อบางขั้นถูกข้าม และไม่มีเปอร์เซ็นต์ progress ที่ตั้งขึ้นเอง
4. **ตรวจการวัด:** ดูแถบหน้าตัด DBH จุดที่ใช้ fit วงกลม ระดับอ้างอิง และขอบเขตยอดต้น พร้อมเหตุผลที่ผลผ่าน/ยังไม่เพียงพอ
5. **อ่านผลและส่งออก:** DBH/H ก่อน AGB; carbon อยู่ถัดจากที่มาสมการและขอบเขต pool ส่งออก report JSON และหลักฐานที่เปิดอ่านซ้ำได้

ตารางผลแยก “ผ่านเกณฑ์ QC ของวิธีนี้”, “ผลชั่วคราวจากสมมติฐาน”, “ข้อมูลไม่พอ” และ “อยู่นอกขอบเขตวิธี” คำว่าผ่าน QC ไม่ได้หมายความว่ารู้ค่าจริงรายต้นแล้ว ใช้ข้อความและสัญลักษณ์ประกอบสี ไม่ใช้สีเขียวแทนการรับรอง

ถ้า API ใช้ไม่ได้ ให้ตัวอย่าง frozen และ local preview ทำงานตามความสามารถของตน พร้อมแสดงสถานะ backend ที่ตรวจได้ ไม่สลับผล demo มาเป็นผลของไฟล์ผู้ใช้ ไม่บอกว่าการอ่านสีหรือ class labels คือการรัน segmentation ใน browser

หน้า Evidence แสดง cohort, จำนวนทั้งหมด/กลุ่มที่รับ, protocol, วันที่, commit, metrics และข้อจำกัดจาก claim records ชุดเดียว หน้า landing แสดงเฉพาะรายการที่อ้างถึง record ได้ ไม่มี NSC หรือความสามารถจากแผนเก่าที่ไม่ใช่สถานะปัจจุบัน

## 6. โครงสร้างระบบเป้าหมาย

เป็น modular monolith: web หนึ่งแอป และ API+CPU runtime หนึ่ง deployment สำหรับ pilot การแบ่ง module ไม่ได้เพิ่ม network services

```mermaid
flowchart TD
    W[Web: import / inspect / results] --> H[HTTP: authentication and limits]
    H --> I[Ingestion: bounded parse / hash / units]
    I --> P[Explicit protocol and applicability]
    P --> G[Geometry: reference / DBH / height]
    G --> B[Biomass models and assumptions]
    G --> R[Versioned RunReport]
    B --> R
    R --> S[Atomic report and artifact store]
    S --> W
    C[CLI and research evaluator] --> P
    M[Versioned method and source registry] --> P
    M --> B
    F[Frozen evidence through explicit adapter] --> W
```

โครงสร้างปลายทางที่เสนอ—ยังไม่ใช่ directories ที่สร้างแล้ว:

```text
apps/web/src/features/analysis/       workflow, controller, views
apps/web/src/features/evidence/       published claims and benchmark views
apps/web/src/lib/generated/           generated types from canonical schema
contracts/python/treeq_contracts/     RunRequest, RunReport, Problem, ArtifactRef
contracts/schema/                    generated versioned JSON Schema
services/api/app/http/               routes, auth, transport validation
services/api/app/application/        admission, run orchestration, publication
services/api/app/infrastructure/     subprocess, bounded scratch, artifact store
services/ml/pipeline/io/             readers, transforms, sampling
services/ml/pipeline/measurement/    datum, DBH, height, stem diagnostics
services/ml/pipeline/biomass/         equations, applicability, scenarios
services/ml/pipeline/protocols/       isolated_tree and experimental_plot
research/                           evaluators, training, frozen experiment protocols
registry/                           datasets, equations, densities, sources, claims
docs/evidence/                      immutable historical results already in repo
```

`contracts` เป็น Python package ขนาดเล็กที่ไม่มี web/ML side effects ใช้ Pydantic สำหรับ I/O DTO และ export JSON Schema โดย API และ ML CLI รับรุ่นเดียวกัน ฝั่ง browser validate JSON จริงด้วย schema ที่ generate แล้ว ไม่อาศัย TypeScript cast ตัว core algorithm คงใช้ arrays/dataclasses ได้และแปลงที่ boundary เท่านั้น

Schema version เป็น immutable contract: เปลี่ยน field/ความหมายให้เพิ่ม version และ adapter ที่ระบุชัด รุ่นแรก reject unknown fields/enums และ unsupported schema version โดยไม่แสดงค่าที่ตีความไม่ได้ เปิดให้ดาวน์โหลด original report ได้ตามสิทธิ์แต่ไม่เดา semantics ให้ผู้ใช้ JSON Schema ตรวจโครงสร้างได้ แต่ Pydantic cross-field validators ไม่ได้ถูก export ทุกกฎ จึงต้องมี semantic validator ทั้ง Python และ TypeScript สำหรับ counts/dependencies/lineage โดยใช้ valid/invalid fixtures ชุดเดียวตรวจ parity; ไม่อ้างว่า generate types แล้วกฎเหล่านี้ตรงเอง

ย้ายไฟล์เมื่อมี slice ที่ใช้จริง ไม่สร้าง folder เปล่าทั้งหมดในครั้งเดียว ไม่เปลี่ยน package path ของทุกงานวิจัยพร้อมการแก้สูตร แต่ละ module ต้องมีเจ้าของความหมายหนึ่งเดียว: HTTP ไม่เลือกสมการ, viewer ไม่คำนวณ carbon ซ้ำ, evaluator ไม่ซ่อน preprocessing คนละแบบกับ CLI

## 7. Input contract และ protocol

### 7.1 ข้อมูลที่ต้องบันทึก

| กลุ่ม | Fields/ความหมายที่ต้องมี |
|---|---|
| Identity | original byte SHA-256, file size, declared/parsed point count, basename ที่ sanitize แล้ว ไม่มี server absolute path |
| Acquisition | `sensor_type`, dataset/tree identifiers ถ้ามี, scan date ถ้าทราบ, raw/leaf-on/leaf-off/wood-only/labelled source |
| Geometry | `input_mode=isolated_tree`, units, axis order, vertical direction, CRS ถ้ามี, original offsets และ coordinate transform |
| Vertical reference | known datum/ground surface, dataset metadata, user annotation หรือ algorithm estimate พร้อม method/source |
| Measurement | measurement height and convention, trunk/branch support, crown/ground completeness declarations และ diagnostics |
| Taxonomy/model | ชื่อไม้จากผู้ใช้หรือ dataset, identification provenance, density basis/source, forest context ที่สมการต้องใช้ |
| Resources | source/display/analysis budgets, sampling method/seed, transforms และ indices/masks ที่ใช้จริง |

PLY รุ่นแรกเป็นรูปแบบรับตรงที่รองรับอย่างชัดเจน; LAS/LAZ ผ่าน server reader ที่คืน CRS/scale/offset เป็น metadata และถูกทดสอบ end-to-end ก่อนเปิดใน UI ส่วน TXT/CSV/XYZ ต้องมี explicit column/unit mapping ก่อนรับใน workflow หลัก ไม่เดาลำดับคอลัมน์จากนามสกุล การเปิดรูปแบบใดใน capability API ต้องตรงกับ frontend และ fixtures ของรูปแบบนั้น

### 7.2 กฎที่ต้อง enforce

- ไม่ทราบหน่วย: preview ได้ แต่ DBH/H/AGB ที่เป็นค่าหน่วยจริงยังไม่ออก ระบบเสนอการแปลงได้แต่ต้องมีที่มาที่ผู้ใช้ระบุ ไม่มี auto-scale แล้วแอบถือว่า meter
- local XYZ ใช้วัดในพื้นที่ได้โดยไม่มี geographic CRS แต่ห้ามเปลี่ยนชื่อ local XY เป็น latitude/longitude; CRS ที่เป็นองศาต้อง transform ด้วยข้อมูลที่พอก่อนใช้ระยะทาง
- คง double precision สำหรับการวัด; renderer ใช้ local origin และ float32 ได้โดยเก็บ transform กลับไว้ ไม่วัดจาก buffer ที่ลด precision เพื่อแสดงภาพ
- lowest Z/lowest populated bin คือ **estimated datum** เพราะ cloud อาจขาดพื้นหรือตัด stump มาแล้ว ไม่ใช่หลักฐานระดับดินโดยอัตโนมัติ
- รับรองได้เพียง source ของ datum เช่น dataset metadata หรือ user annotation; การคลิกยืนยันของผู้ใช้ไม่เท่ากับ independent survey validation
- DBH ที่ 1.3 m ต้องอ้างจาก datum และ convention ที่ระบุ; buttress/lean/multiple stem ที่ยังไม่มี validated handling ต้องเป็น provisional/refused ตาม quantity ห้ามย้าย slice ไปจุดที่ fit ดีแล้วใช้ชื่อ DBH เดิม
- ชื่อ diameter จากคนละ convention เช่น field tape เหนือพูพอนกับ horizontal circle ที่ 1.3 m ต้องไม่ถูกนำมาเปรียบเทียบราวกับเป็นค่าเดียวกัน
- height ใช้ point support ของทั้งต้นตาม protocol พร้อม outlier/top-completeness checks; ห้ามถือ max ของ wood mask เป็น total height โดยไม่ระบุ หากยอดขาดให้รายงาน observed extent แยก ไม่ใช้แทน H ในสมการโดยเงียบ ๆ
- raw leaf-on รัน `tlsep`; documented wood-only หรือ reference labels ใช้ protocol แยกและรายงานว่าข้าม segmentation เฉพาะเมื่อ provenance/เงื่อนไขของ protocol รองรับ การเป็น leaf-off เป็น acquisition state ไม่ใช่หลักฐานว่าทุกจุดเป็น wood เพราะอาจมีพื้น สิ่งปนเปื้อนหรือส่วนต้นอื่น การใช้ label เฉลยเพื่อทดสอบ geometry เป็น control route ไม่ใช่ full-pipeline result
- field DBH/H ที่ผู้ใช้กรอกอาจคำนวณ reference/scenario route แยกได้ แต่ห้ามผสมลง cloud route แล้วสื่อว่า pipeline วัดเอง
- unknown species ไม่บังคับเดา; density ที่ไม่มี source หรือไม่ใช่ basic density ไม่สร้าง primary biomass อัตโนมัติ อนุญาต explicit scenario ที่แสดงสมมติฐานเท่านั้น

## 8. RunReport: แก้ปัญหาความหมายและผลสลับไฟล์ที่ต้นทาง

ไม่ใช้ JSON ตัวอย่างที่มีตัวเลขสมมติในหน้านำเสนอจริง Contract ใหม่ต้องมี:

| Object | ข้อมูลที่จำเป็น |
|---|---|
| Run identity | `schema_version`, `run_id`, `parent_run_id` ถ้ามี, timestamps, original input hash, request/config digest |
| Runtime identity | pipeline/protocol version, commit/dirty flag, dependency lock or image digest, platform, seeds, registry digests |
| Input lineage | source count, parsed count, removed count พร้อมเหตุผล, analysed count, display count, transform, units, sampling/mask references |
| Execution | `completed` หรือ `failed`, failure code; report completeness แยกจากสถานะ process |
| Quantity | name, finite value หรือ null, unit, method/version, status, reason codes, input quantity IDs, source/assumptions |
| Diagnostics | DBH slice/point mask, angular support, residual summaries, vertical support, datum source, crown/top flags; ไม่เรียกทั้งหมดนี้ว่า probability |
| Coverage | จำนวน input entities และ counts ราย quantity; accepted/provisional/refused/unsupported ต้องแจกแจงได้ครบ |
| Artifacts | opaque ID, run ID, SHA-256, bytes, media type, declared expiry; endpoint path ประกอบจาก trusted origin เท่านั้น |
| Limitations | machine-readable codes และข้อความที่ผูกกับ protocol/source version ไม่ใช่ข้อความ validation เก่าที่ hard-code |

Quantity status ใช้ `accepted`, `provisional`, `refused`, `unsupported` โดย `accepted` แปลว่า **ผ่านเกณฑ์ QC ที่ระบุสำหรับ quantity นี้** ไม่ใช่การรู้ความแม่นยำจริงของต้นนั้น สถานะการประเมินวิธีด้วย independent data เป็น metadata อีกชุดหนึ่ง ไม่ขึ้นเป็น “validated” จากการผ่าน QC ราย run

Run completeness คำนวณจาก quantities ที่ผู้ใช้ขอและต้องมีอย่างน้อยหนึ่ง quantity ตามตารางนี้ การทำงานจบโดยปฏิเสธเชิงวิทยาศาสตร์ไม่ใช่ HTTP server crash:

| Execution / requested quantities | Completeness | สิ่งที่ UI นำเสนอ |
|---|---|---|
| completed และทุกค่าที่ขอ accepted | complete | ผลที่ผ่าน QC พร้อม model-validation status แยก |
| completed มี accepted อย่างน้อยหนึ่งค่า แต่มีค่าอื่นไม่ accepted | partial | ผลที่ใช้ได้บางส่วน พร้อมรายการขาด/สมมติฐาน |
| completed ไม่มี accepted แต่มี provisional values | refused | ไม่มี primary result; เปิดอ่าน scenarios ได้ในส่วนสมมติฐาน |
| completed มีแต่ refused/unsupported | refused | เหตุผล ไม่มี headline total |
| failed/interrupted แม้เคยมี intermediate values | null | ไม่มี final scientific result; partial intermediates เป็น diagnostic เท่านั้น |

Status propagation: quantity ที่มี mandatory dependency refused/unsupported ให้ value เป็น null และ reason `DEPENDENCY_UNAVAILABLE` พร้อมเก็บ upstream reason; ถ้า dependency มีค่า provisional ผล downstream สูงสุดเป็น provisional; เมื่อ inputs accepted ครบ ยังต้องผ่านกฎของ quantity และ model domain เองจึง accepted ได้ Model ที่อยู่นอก domain เป็น unsupported แม้ inputs ครบ สูตรคำนวณสำเร็จไม่ยกระดับ provenance ของ D/H/rho

Invariants ที่ต้องตรวจทั้งก่อน publish และตอน browser อ่าน:

1. raw/segmented/overlays/report ที่แสดงร่วมกันต้องมี run/input/transform lineage ตรงกัน Artifact hash ยืนยันตัว artifact; ไม่ใช้แทน input hash ของ raw file
2. ค่าที่ไม่มีผลเป็น null พร้อมเหตุผล ห้ามเติม zero, NaN หรือ Infinity ตัวเลขศูนย์ใช้เฉพาะค่าที่นิยามว่าเป็นศูนย์จริง
3. ไม่บังคับให้ DBH หายเพราะ height ไม่ผ่าน; AGB ที่ใช้ D/H/rho ต้องชี้ dependencies ที่มีสิทธิ์ใช้จริง
4. counts ใช้ตาม mode: isolated input หนึ่งต้นไม่ใช่ “ตรวจพบต้นไม้ 1 ต้น” โดย algorithm; plot detection มี matched/unmatched/omitted denominator แยก
5. total แสดง pool/method/scenario และ IDs ของสมาชิกที่รวม หากไม่มีค่าที่ผ่านให้ total เป็น null; ผลรวมเฉพาะต้นที่ผ่านต้องใช้ชื่อ partial total
6. ห้ามรวม provisional scenarios หรือ carbon คนละ pool เป็น headline total; ไม่ใช้จำนวนต้นที่ผ่านเป็นตัวแทนสัดส่วน biomass ที่ครอบคลุม
7. แก้ datum/species/sampling แล้วต้องเป็น run ใหม่ที่อ้าง parent run; final report เดิม immutable แม้ artifact จะหมดอายุ
8. hash ยืนยันว่า bytes ไม่เปลี่ยน ไม่ได้ยืนยันว่าข้อมูลหน้างานหรือ label ถูกต้อง; ต้องมี reference provenance แยก

Viewer controller มี generation ID และ AbortController เมื่อโหลด B หลัง A ให้ invalidate ต่อเนื่องทุกขั้นของ A รวม fetch segmented และการ parse; response เก่ามาถึงต้องถูก discard แม้ transport ยกเลิกไม่สำเร็จ UI มี active run ชุดเดียวและ clear ผลก่อนเริ่ม request ใหม่

Frozen v1 reports อ่านผ่าน named adapter ที่รักษาความไม่รู้ไว้ เช่น field ที่ไม่เคยบันทึกเป็น unknown/null ไม่เติมชื่อ protocol หรือ datum ที่ historical run ไม่ได้บันทึก

## 9. Biomass และ carbon ที่ตรวจย้อนกลับได้

### 9.1 แยกเส้นทางและ carbon pools

เส้นทางหลักเริ่มที่ **dry aboveground biomass (AGB)** จาก D/H/basic density และสมการที่อยู่ใน domain ส่วน stem volume ที่วัด/ประมาณได้แสดงเป็นอีก quantity ไม่ใช่สิ่งที่ Chave จำเป็นต้องใช้

Chave 2014 Eq. 4 เป็น `AGB = 0.0673 × (rho × D² × H)^0.976` โดย AGB เป็น kg dry matter, D เป็น cm, H เป็น m และ rho เป็น g/cm³ การใช้ค่า density ใน kg/m³ ต้องแปลงก่อนเสมอ สูตรและหน่วยตรวจได้ใน [ต้นฉบับ Chave et al., หน้า 3182 Eq. 4](https://stri-apps.si.edu/docs/publications/pdfs/Chave-et-al_2014_GlobChangeBio-new_biomass_equations.pdf)

การเลือกวิธีต้องตรวจทั้ง life form, domain ของข้อมูลต้นทาง, ขนาดต้น, height definition และ density basis ไผ่ใช้ `unsupported` สำหรับ Chave tree model จนมีวิธีที่เหมาะกับไผ่ คำว่า species known ไม่ได้พิสูจน์ว่าสมการเหมาะกับทุก forest context

แสดง `aboveground_carbon = AGB × carbon_fraction` พร้อม source ของ fraction ส่วน BGB เป็น optional model/scenario ที่ต้องระบุ R และบริบท เมื่อนำมารวมใช้ชื่อ `total_biomass_carbon` พร้อม pools ที่รวมจริง ไม่เอา `AGB × 1.24` ไปเป็นค่า headline เริ่มต้นของทุกต้นที่ไม่มีข้อมูลบริบท

เหตุผลของการทบทวน R: [IPCC 2019 Refinement, Forest Land, Table 4.4](https://www.ipcc-nggip.iges.or.jp/public/2019rf/pdf/4_Volume4/19R_V4_Ch04_Forest%20Land.pdf) แยก root-to-shoot ratio ตาม ecological zone, continent, natural/plantation และ biomass class การมีแต่ต้นเดี่ยวจึงอาจไม่พอเลือกค่าที่ต้องใช้ข้อมูลระดับพื้นที่ เอกสารนี้ไม่ได้ถอดค่าตารางใหม่เข้าระบบ และไม่แทนที่ version ที่ methodology ใดกำหนดให้ใช้โดยพลการ

`C × 44/12` ใช้ชื่อ CO₂-equivalent mass of the stated carbon stock และบอก pool ชัดเจน ไม่ใช้ tCO₂e/year ไม่อ้างการดูดซับรายปี และไม่แปลงเป็นจำนวนเครดิตที่รับรอง

### 9.2 Method/source registry

แต่ละสมการและ parameter ต้องมี ID, version, original citation/DOI, หน้า/สมการ/ตาราง, input/output units, domain, parameter basis, extraction note, ผู้ตรวจและวันที่ พร้อม digest ของ snapshot ถ้าจัดเก็บต้นฉบับได้ตามสิทธิ์

แยกสถานะอย่างน้อยสามแกน: **ถอดข้อมูลจากแหล่งได้ตรง**, **เหมาะกับ input นี้ตามกฎที่ประกาศ**, **มี empirical validation แบบใด** การอ่าน PDF ตรงแล้วไม่ทำให้สมการถูก validate กับต้นไม้ไทย; ผู้ตรวจคนเดิมอ่านซ้ำไม่ระบุเป็น independent external review

wood density ต้องระบุ species/genus/site mean/converted estimate, basic versus air-dry, sample definition และ source ค่าเดียวที่ verified ยังไม่ได้แทนความแปรปรวนทั้ง species ระหว่าง migration มี authority เดียว: CSV เดิมจน registry ผ่าน parity แล้วเปลี่ยนไป registry พร้อมเก็บ CSV snapshot เก่า ไม่มีสองตารางที่แก้มือแยกกัน

นโยบาย representativeness รุ่นแรก: basic density ที่วัดจากต้นนั้นและมีวิธีวัดที่ตรวจได้ ใช้ primary route ได้เมื่อเข้ากับนิยามสมการ; species estimate ใช้ primary ได้เฉพาะ matching taxonomy/domain และรายการที่ registry อนุมัติให้ใช้เป็น species estimate โดยยังแสดงว่าไม่ได้วัดต้นนี้ ค่า genus/site/regional mean หรือ converted estimate ที่ยังไม่มี validation รองรับบริบทนี้ใช้ provisional scenario เป็นค่าเริ่มต้น ไม่ auto-fallback เข้าผลหลัก ค่าเฉลี่ยจากเอกสารถูกต้องทางการถอดข้อมูลแต่ไม่ใช่การยืนยัน density ของต้นที่อัปโหลด การเพิ่ม source class ที่ใช้ primary ได้ในอนาคตต้อง version policy และหลักฐานรองรับ

T-VER คงเป็นวิธีเลือกใช้ตามบริบทและขอบเขตที่ถูกต้อง ไม่เปลี่ยน default เพราะต้องการชื่อมาตรฐาน หน้าทางการที่ตรวจวันที่ออกแบบระบุ `T-VER-S-TOOL-01-01` version 2 ต้องตรวจรายสูตรกับ version ที่งานนั้นอ้าง ไม่ใช้รายการกว้าง ๆ ว่า “TGO 2017” แทนงาน verification ทั้งหมด ดู [ทะเบียน TGO](https://tver.tgo.or.th/database/public/tools/1)

### 9.3 Uncertainty และ model comparison

เริ่มจาก sensitivity analysis ที่บอกชัดว่าเปลี่ยน input ใดและคงอะไร ไม่เรียก density low/high ว่า 95% confidence interval ของ carbon รวม การสุ่ม Monte Carlo จาก distribution ที่ตั้งเองก็ไม่ได้เปลี่ยนสมมติฐานให้เป็น calibrated uncertainty

เมื่อมีข้อมูลพอ จึงแยก measurement variation, sampling variation, density/model residual และ domain transfer; รายงานความสัมพันธ์ของ errors ไม่ถือ D/H/rho เป็นอิสระโดยไม่มีเหตุผล ถ้าไม่มีข้อมูลสำหรับส่วนหนึ่งให้ระบุว่ายังไม่ quantified

Chave กับ taper-volume route ใช้ D/H/rho ร่วมกัน ความใกล้เคียงของสองวิธีไม่ใช่ independent confirmation ของ mass ส่วนผลต่าง absolute percentage errors ไม่ใช่สัดส่วน variance ที่อธิบายได้ ห้ามนำ paired APE difference ไปติดชื่อ causal measurement share

`wood volume × basic density` ต้องระบุว่ารวม stem/branches/bark/stump และส่วนใดบ้าง ไม่ได้รวม foliage โดยอัตโนมัติ ก่อนเทียบกับ harvested dry AGB ต้องตรวจ component definitions ทั้งสองฝั่ง ถ้าขอบเขตมวลไม่ตรงกันให้รายงาน target mismatch และไม่ใช้เป็น AGB accuracy metric หรือ model-disagreement ที่ตีความว่าเป็นความผิดของวิธีล้วน ๆ

## 10. ความปลอดภัย ทรัพยากร และการจัดเก็บ

### 10.1 Origin และการเข้าถึง

- Browser ส่ง session JWT เฉพาะ exact API origin ที่ operator ตั้งและ routes ที่ต้องใช้ auth; config จาก fragment/query/sessionStorage เปลี่ยน destination ไม่ได้
- Frozen examples เป็น public read-only และไม่มีเหตุผลต้องส่ง JWT; demo client ไม่ใช้ authenticated client ร่วมโดยอัตโนมัติ
- ถ้ายังใช้ tunnel ในงานพัฒนา ต้องระบุ exact origin ฝั่ง trusted configuration และหมุนค่าโดย operator ไม่มี suffix wildcard สำหรับ credential routing
- API ตรวจ identity จริงและผูก run/artifacts กับเจ้าของ; opaque ID ไม่ใช่สิทธิ์เข้าถึง มี negative test สำหรับอ่านข้าม user
- CORS เป็น exact origin allowlist; redirects ยอมรับเฉพาะ normalized same-origin app paths ที่กำหนด; proxy headers เชื่อเฉพาะ peer/topology ที่ตั้งไว้
- หน้าเว็บบน Vercel ติดต่อ compute origin ที่กำหนดโดยตรงใน pilot ไม่เพิ่ม upload proxy ผ่าน serverless โดยยังไม่ตรวจ limit และ timeout ของ hosting

### 10.2 Bounded execution

ตรวจ bytes ก่อน multipart parser สะสมไฟล์ทั้งหมด และนับจริงแม้ไม่มี Content-Length จำกัด uploads ที่กำลังรับแยกจาก analysis ที่กำลังคำนวณ กำหนด header length, declared count, actual records/stride, finite coordinates และ spatial extent/bins ก่อนสร้าง arrays

ทุก allocation ที่โตตามพื้นที่/ช่วงข้อมูลต้องตรวจขนาดคำนวณก่อน เช่น CHM `rows × cols × itemsize`, vertical histogram bins และ neighbor buffers ไม่ปล่อยให้ไฟล์จุดน้อยแต่ extent ใหญ่หลุด gate ใช้ integer overflow-safe calculations

จุดเริ่ม pilot ที่เสนอเป็น **resource policy สำหรับทดลอง ไม่ใช่ผล benchmark หรือคำรับรองรองรับได้แล้ว**:

| Budget | ค่าเริ่มที่เสนอ | วิธีตัดสินหลังวัดจริง |
|---|---|---|
| ASGI workers / active analyses | 1 / 1 | เพิ่มเมื่อ peak RSS และ latency ของ process tree รวมผ่าน capacity test |
| Concurrent uploads | 1 | แยก admission และ scratch quota จาก compute slot |
| File / parsed points | 100 MiB / 2,000,000 | เป็นเพดานรับเข้าเทียบขอบเขตเดิม; ลดก่อนเปิด pilot ถ้า profile ไม่ผ่าน |
| Isolated-tree analysis sample | 20,000 points | เป็น baseline protocol เริ่มจากหลักฐานเดิม ไม่ใช่จำนวนที่พิสูจน์ว่าพอสำหรับทุกต้น |
| Preview points | ไม่เกิน 100,000 | วัด browser responsiveness และแยก preview sampling จาก measurement sampling |
| Compute deadline | 120 seconds ต่อ run | timeout ต้องฆ่า subprocess descendants และบันทึก failure; deployment timeout ต้องครอบคลุม body upload + compute + response |
| API process tree memory / scratch | 2 GiB / 1 GiB | enforce ใน container; นับ upload, `.part`, artifacts, children; host ต้องมี overhead เพิ่มนอก limit นี้ |
| Ephemeral artifact TTL | 1 hour | reserve quota ก่อนรับงาน; ประกาศ policy และบอกให้ export สำหรับเก็บยาว |

หากค่าเริ่มนี้ไม่ผ่าน ให้งดเปิด input profile นั้นหรือลดเพดานอย่างเปิดเผย ไม่เปลี่ยน sampling budget ลับ ๆ ขณะวิเคราะห์และไม่เปลี่ยนเป็น queue ที่ไม่มี executor การเพิ่มสมรรถนะต้องแสดงเวลารวม parse/preprocess/compute/export ไม่เลือกเฉพาะช่วงที่เร็ว

### 10.3 Lifecycle และ persistence ขั้นต่ำ

สร้าง bounded scratch directory ต่อ run พร้อม metadata ของ owner/run/input; publish final report และ artifact manifest แบบ atomic หลังตรวจ schema/hash/invariants ผ่านก่อน ข้อมูลที่ไม่สมบูรณ์อยู่ `.part` และต้องถูกนับ quota

Admission reserve ตาม profile: maximum ingress + maximum intermediate files + maximum published outputs รวม generated export bundle และ publication headroom ทุก protocol ต้องประกาศเพดานแยกเหล่านี้จึงเปิดใช้ได้; reserve ไม่ได้ให้ตอบ capacity refusal ก่อนรับงาน เขียนทุก artifact ผ่าน bounded writer ที่หัก reservation ถ้า output เกินให้ `OUTPUT_BUDGET_EXCEEDED` แล้ว cleanup ของ run นี้ ห้าม evict ของผู้อื่นก่อน declared expiry เพื่อรับงานใหม่ ใช้ application-level accounting/reservation ภายใต้ single-instance lock และ reconcile actual disk bytes ที่ startup; deployment mount quota เป็นชั้นป้องกันเพิ่ม ไม่ถือว่าการกำหนด container RAM cap จำกัด disk ให้แล้ว

Expiry ตรวจทุก read และตอน startup พร้อม sweep ตามรอบ; ไม่ fallback ไป serve file ที่ไม่มี manifest ห้ามเอา memory cache เป็นแหล่งตัดสิน TTL เพียงอย่างเดียว Availability เป็น mutable state นอก immutable report ถ้าไม่มี persistent volume แล้ว container ถูกแทนที่ ทั้ง artifacts/report/idempotency/recovery metadata อาจหาย; mode นั้นประกาศ session-only และไม่มี restart-recovery guarantee Host สำหรับ pilot ที่ประกาศ retention ต้องมี storage ที่รองรับตามนั้น

Artifact expiry นับหนึ่งชั่วโมงจาก atomic publication; final report, terminal request record และ owner-scoped idempotency key เก็บ 24 ชั่วโมงจากเวลางาน terminal รวม interrupted/failed ค่าเหล่านี้เป็น retention policy ที่เสนอและต้องรวม metadata ใน quota งานที่ยัง active ไม่หมดอายุเพียงเพราะ clock ผ่าน TTL; ถูกตัดด้วย run/ingress deadline ก่อน พอ artifact หมดอายุแต่ report ยังอยู่ให้คืน report เดิมและ availability=expired แยก ไม่ขยาย expires_at และไม่รันซ้ำโดยอัตโนมัติ หลัง record หมดอายุอาจตอบ not found และการส่งใหม่ถือเป็น run ใหม่ ซึ่ง UI ต้องบอกขอบเขต replay window

API scratch เป็นพื้นที่ชั่วคราว ไม่ใช่ research archive Export bundle ประกอบด้วย report, artifact digests, config/registry snapshot และ viewer artifacts ที่ใช้จริง; raw input แนบได้ตามสิทธิ์/ขนาดหรือระบุว่าผู้ใช้ต้องเก็บต้นฉบับเพื่อ rerun ชื่อ “reproducible bundle” ใช้ต่อเมื่อมี dependencies ที่จำเป็นหรือ locator ที่เข้าถึงได้ ไม่อ้างว่า hash อย่างเดียวสร้าง raw data กลับมาได้

ใช้ synchronous request ต่อใน pilot: `POST /api/v2/analyses` คืนรายงานเมื่อรันจบ รวม scientific refusal เป็นผลปกติ; malformed input เป็น 4xx; infrastructure failure เป็น error มี code; ไม่คืน 202 queued หากไม่มีงานเบื้องหลังที่ทำจริง

กำหนด `Idempotency-Key` เป็น client-generated UUID ที่ใช้เป็น request ID และ claim `(verified owner, key)` แบบ atomic ก่อนเริ่มรับ upload ด้วย exclusive-create record/lock ภายใน instance เดียว ห้ามใช้ key หรือ owner เป็น arbitrary filesystem path; digest ของ request ครอบคลุม original input SHA-256 ที่ server ตรวจจริง, normalized options/units/reference/species, requested quantities, protocol/version, registry snapshot และ sampling parameters ทั้งหมด

Lifecycle ของ request record คือ receiving → running → terminal(completed/failed/interrupted) และการเปลี่ยน state durable แบบ atomic ถ้า duplicate key ยัง receiving/running ให้ 409 in-progress พร้อม retry guidance โดยไม่เริ่มงานที่สอง; terminal key ที่ submit ซ้ำต้องตรวจ request digest ก่อนคืน report เดิมหรือ 409 conflict และไม่เสีย compute รอบใหม่ หากต้องการอ่านผลโดยไม่ upload ซ้ำใช้ `GET /api/v2/analysis-requests/{request_id}` ซึ่งตรวจเจ้าของ คืน actual state และ run ID เมื่อ publish แล้ว จากนั้น `GET /api/v2/runs/{run_id}` อ่าน report กับ availability แยก

เมื่อ upload รับครบและเริ่ม compute แล้ว client disconnect ให้ปล่อยงานเดิมจบภายใน deadline และ publish ให้เจ้าของดึงคืนได้; disconnect ระหว่างรับไฟล์ abort ingress และ mark interrupted กำหนด ingress deadline จาก deployment profile เพื่อไม่ถือ reservation ตลอดไป ตอน startup ต้อง reconcile manifest ที่ publish สำเร็จแต่ request record ยังไม่ terminal ก่อน ถ้าไม่มี final publication และเหลือ stale receiving/running ให้ mark interrupted แบบ durable ก่อนเปิดรับงานใหม่ ไม่มี automatic resume/re-execution ของ key เดิม งานที่ interrupted ต้องเริ่มใหม่ด้วย request ID ใหม่อย่างชัดเจน

## 11. แผนพิสูจน์วิทยาศาสตร์

### 11.1 ตั้งคำถามที่ตอบได้

คำถามหลักที่เสนอ: **ภายใต้งบ CPU/จำนวนจุดที่จำกัด เราลดความผิดพลาดของ DBH และ AGB โดยยังคงสัดส่วนต้นที่วัดได้มากเพียงใด และระบบรู้จักปฏิเสธกรณีข้อมูลไม่พอได้หรือไม่**

ไม่ใช้ Wood IoU เป็นเกณฑ์เดียวในการเลื่อนโมเดล งาน [Chen et al., RSE 2025](https://discovery.ucl.ac.uk/id/eprint/10209178/) มีการเปรียบเทียบวิธี leaf/wood 11 วิธีถึงผล AGB แล้ว แนวคิด downstream validation จึงมี prior art; ความใหม่ของ TreeQ ต้องพิสูจน์ที่ protocol/refusal/resource trade-off หรือผล transfer ที่ได้จริง ไม่อ้างว่าเป็นรายแรก

### 11.2 ข้อมูลและ split

| ข้อมูล | Role ที่เหมาะในแผนใหม่ | สิ่งที่ใช้รับรองไม่ได้ |
|---|---|---|
| Demol และ Cameroon ที่เปิดผล/ปรับเกณฑ์มาแล้ว | regression, development, อธิบาย failure modes | untouched final test ของการออกแบบที่เห็นผลเหล่านี้แล้ว |
| Tropical TLS 148 trees | candidate wood/leaf benchmark หลังตรวจต้นซ้ำและ license/archive จริง | ไม่ถือ independent เพียงเพราะชื่อ dataset ใหม่ |
| Shivalik | candidate transfer ของ field DBH และตรวจ wood/leaf provenance | ไม่มี independent field height ground truth จึงไม่ใช่ height validation |
| ForestScan | ระยะหลังสำหรับ plot/detection และจับคู่ census ตามเวลา | model-derived labels/QSM mass ไม่ใช่ harvested truth |
| Synthetic clouds | parser/geometry invariants, failure injection, determinism | empirical accuracy ของป่าจริง |

Shivalik มี 674 TLS trees แต่ field DBH reference ไม่ได้มีครบทุกต้น; ค่าความสูงจาก point cloud ไม่ใช่ field height ที่วัดแยก ดู [Scientific Data 2026](https://www.nature.com/articles/s41597-026-06674-w) ส่วนการตรวจ dataset อื่นและแหล่งต้นฉบับอยู่ใน [research roadmap](../../audits/2026-09-11-research-roadmap.md)

ก่อนดาวน์โหลดทั้งชุดให้ verify record/version/license, scan dates, units, tree IDs, source/reference modality และตัวอย่างไม่กี่ต้นก่อน ตั้ง duplicate groups ตามต้น/plot/site/scan aliases ก่อน sampling/augmentation แล้ว freeze split manifest ทุก tree scan ที่เกี่ยวกันอยู่ฝั่งเดียวกัน การอ่านผล final เพื่อเลือก threshold ทำให้ชุดนั้นกลายเป็น development ต้องหา final ใหม่สำหรับ claim ถัดไป

Calibration/training, threshold selection และ final evaluation เป็นคนละ role ต้องตรวจ overlap กับข้อมูลที่ใช้สร้าง allometric equation ด้วยเมื่ออ้าง independent mass validation ไม่หยุดแค่ตรวจการทับกันของโมเดล TreeQ

### 11.3 การทดลองขั้นต่ำ

1. Freeze baseline และ candidate ที่จะเทียบ รวม preprocessing, reference datum, sample count, seed และ model version ก่อนอ่านผล final
2. ทำ **เส้นทางเดียวกับ product** ผ่าน CLI/API adapter แล้วตรวจว่ารายงานตรงกับ evaluator สำหรับ input/config เดียวกัน ภายใน tolerance ที่ประกาศ
3. แยก controls: field D/H/rho → allometry, isolated wood-only → geometry, raw leaf-on → segmentation+geometry, full plot → detection+downstream ห้ามรวม controls เป็นหลักฐาน end-to-end
4. เปรียบเทียบอย่างจำกัด: baseline เดิมกับ candidate เดียวในแต่ละคำถาม ไม่เพิ่ม model zoo ที่ดูแลไม่ไหว
5. sampling experiment เช่น 4k/12k/20k/200k เป็นชุดค่าทดลองที่ต้อง freeze ไม่ใช่ระดับความแม่นที่ทราบแล้ว บันทึก selection mask/seed และแยกงบต่อ tree กับต่อ plot
6. ทุก input มีผลหรือ failure code; แสดง MAE/RMSE/signed bias/tail errors, per-tree pairs, retained/refused counts, size/site strata และ error-versus-coverage
7. สำหรับ harvested reference ให้แสดง reference AGB ที่ retained / reference AGB ทั้ง cohort เพิ่ม เพื่อให้เห็นผลของการปฏิเสธต้นใหญ่; บนข้อมูลไม่มี truth ต้องแสดงว่าไม่ทราบสัดส่วนมวลที่หายไป
8. Confidence interval ของ benchmark resample หน่วยอิสระตาม tree/site design ไม่ bootstrap จุดเหมือนมีต้นอิสระหลายล้านต้น และรายงานข้อจำกัดเมื่อ sites น้อย

Promotion rule เริ่มแบบอนุรักษ์นิยม: เปรียบเทียบ paired primary errors และ coverage บน protocol เดียวกันพร้อม uncertainty ของผลต่าง ถ้ายังแยกผลดีขึ้นจากความผันผวนไม่ได้ ให้สถานะ inconclusive และคง baseline ถ้าจะยอมแลก accuracy/coverage เพื่อ latency ต้องกำหนด margin และเหตุผลจาก use case ก่อน final evaluation ไม่เลือก margin หลังเห็นผลให้ candidate ชนะ

Freeze estimand และ denominator ด้วย: common-accepted-pair MAE เป็นเพียงผลใน intersection ของสองวิธี ต้องรายงาน transition counts baseline-only/candidate-only/both/neither, conditional error กับ coverage ของแต่ละวิธีบน cohort ตั้งต้นเดียวกัน และ coverage difference พร้อมช่วงความไม่แน่นอน ถ้า candidate ปฏิเสธเพิ่มจนดูแม่นขึ้น ห้ามใช้ common-pair MAE อย่างเดียวตัดสิน promotion ต้องมี predeclared trade-off/margin ผ่านเกณฑ์; ตัวเลข mass-weighted retention ใช้เฉพาะเมื่อมี reference mass และเรียก partial total บน deployment ที่ไม่รู้มวลของต้นที่หาย

ไม่กำหนด “accuracy 99%”, “DBH ต้องต่ำกว่า 1 cm ทุกป่า” หรือ coverage เป้าหมายที่ไม่มีเหตุผลเชิงการใช้งาน ตัวเลข target ที่เพิ่มภายหลังต้องติดป้าย target และ freeze ก่อนทดสอบ ไม่เขียนเป็น performance ปัจจุบัน

## 12. แนวคิดพัฒนาที่ควรทดลองตามลำดับ

| แนวคิด | ปัญหาที่แก้ | หลักฐานที่ต้องเก็บ | ลำดับ |
|---|---|---|---|
| DBH inspection overlay | รู้ว่าระบบวัดบริเวณผิดหรือ fit จากด้านเดียว | slice/mask/reference/diagnostics ตรงกับรายงาน; user review ไม่แก้ผลเดิม | รุ่นแรก |
| Quantity-specific refusal | height เสียแต่ DBH ยังใช้ได้; carbon ขาด density | dependency gates และ counts ราย quantity; ไม่มีค่าที่ถูกเติม | รุ่นแรก |
| One-run evidence export | ตัวเลขกับภาพแยกจากกันและรันซ้ำไม่ได้ | hashes, protocol/config/registry snapshots, exact source availability | รุ่นแรก |
| Sensitivity worksheet | ผู้ใช้ไม่รู้ผลจากสมมติฐาน rho/H | เปลี่ยนหนึ่ง input พร้อมบันทึก scenario; ไม่อ้างเป็น confidence interval | หลัง contract หลัก |
| Sampling ที่รักษาหน้าตัดลำต้น | uniform sampling อาจทิ้ง breast-height support | เทียบ paired D/H errors, coverage, memory/time กับ baseline หลาย seeds | research candidate |
| Multi-slice consistency diagnostic | circle fit ดีจุดเดียวแต่ตำแหน่งผิด/ต้นมีพูพอน | ความสัมพันธ์กับ held-out errors; threshold เลือกจาก development เท่านั้น | research candidate |
| Abstention calibration | รู้ว่าควรเชื่อผลเพียงใดโดยไม่ใช้ inlier ratio ตรง ๆ | error-versus-coverage บนข้อมูลใหม่; เพิ่ม feature เมื่อมีข้อมูลพอ | หลัง independent manifest |
| Plot support | ขยายจากต้นเดี่ยวสู่แปลงจริง | detection matching/omission/split/merge + downstream + total completeness | รุ่นถัดไปเมื่อ gate ผ่าน |

แนวคิดที่กล่าวถึงยังไม่มีผลทดลองใหม่จากรอบนี้ Sampling ที่ดูสมเหตุผลอาจทำให้ height/segmentation แย่ลงได้ และหลาย slice ไม่สามารถสร้าง ground datum ที่หายไปขึ้นมาเอง

## 13. ลำดับส่งมอบและเกณฑ์ผ่าน

ไม่ตีความเป็นเปอร์เซ็นต์ความเสร็จหรือคำสัญญาวันเสร็จ ระยะเวลาขึ้นกับข้อมูลจริงและเครื่องที่ใช้; แต่ละ milestone จบเมื่อหลักฐานต่อไปนี้ครบ

| ขั้น | สิ่งที่จะส่งมอบ | เกณฑ์ผ่านก่อนขยับ |
|---|---|---|
| M0: ปิดความเสี่ยงที่พบ | exact-origin client, generation guard, bounded PLY/spatial allocations, safe redirect, restart-safe expiry | repro เดิมกลับเป็น negative regression; crafted local inputs ไม่ allocate ใหญ่; ไม่มี credential ไป origin อื่น; A ไม่ทับ B |
| M1: นิยามผลชุดเดียว | schema v1, input contract, legacy adapters, per-quantity statuses และ lineage | CLI/API/browser อ่าน contract เดียว; missing ไม่กลายเป็น zero; unknown fields ตาม version policy; frozen เดิมอ่านได้โดยไม่เติมข้อเท็จจริง |
| M2: ต้นเดี่ยวครบเส้นทาง | explicit isolated protocol, reference checks, DBH/H ที่แยกกัน, biomass applicability, report export | real-input slice วิ่งจาก upload ถึงผล/overlays/export; quantity ที่ไม่มีข้อมูลถูกปฏิเสธอย่างถูกต้อง; regression เทียบโปรโตคอลเดิมอย่างระบุผลต่าง |
| M3: product ที่สื่อถูกต้อง | workflow เดียว, evidence page, server landing, current docs/claims | ทุก visible metric มี claim record; accessibility และ error/loading/empty/offline states ใช้ได้; demo ไม่มีการสวมผล |
| M4: pilot deployment | CPU image, trusted origin, quotas/ownership/retention, release IDs, runbook | smoke บน deployment วิเคราะห์ fixture ที่วัดได้จริงและ fixture ที่ต้องปฏิเสธ; cross-user deny; restart/expiry; memory/deadline; web/API/schema versions ตรง |
| M5: independent evidence | dataset verification, frozen protocol/splits, per-tree results, benchmark/error-resource figures | required cohorts ถูกประเมินจริง ไม่มี silent skip; รายงาน failures/coverage/limits; claim อ้างจาก artifacts สร้างใหม่คนละชุดกับ historical |

M0 → M1 → M2 เป็นเส้นทางสำคัญที่สุด M3 ทำตาม contract ที่นิ่งแล้ว M4 เปิด pilot ในขอบเขตวิจัยได้โดยยังไม่เรียก scientific accuracy ว่า validated หาก M5 ยังไม่ครบ ไม่เริ่มด้วย training ใหม่หรือ UI ใหม่เต็มหน้าก่อน M0–M2

Milestones นี้เป็นแผนระดับระบบ งานลงมือควรแยกเป็น changes ที่ตรวจได้: ไม่เอาการเปลี่ยนสมการ การย้าย import paths การเปลี่ยน auth และ deployment ใส่ commit เดียว

## 14. Verification ที่ต้องมี

### Software correctness

- Unit tests สำหรับ unit conversion, model dependencies/domain, refusal/null semantics และ schema migration ที่มีความหมาย ไม่เขียน test ที่ยืนยันเพียงชื่อโฟลเดอร์ใหม่
- Metamorphic checks: translation พร้อม datum transform ต้องไม่เปลี่ยน DBH/H; การแปลง cm → m ที่ถูกต้องให้ผลเท่ากัน; จุดเรียงใหม่ต้องไม่เปลี่ยนผลเกิน tolerance ของ sampling protocol; deterministic replay ต้องบันทึกแพลตฟอร์ม/seed
- Parser malformed/truncated/overdeclared/missing Content-Length tests และ resource spies ไม่สร้าง allocations ระดับ GB บนโน้ตบุ๊กเพื่อพิสูจน์ว่าพัง
- Browser integration สำหรับสลับไฟล์ระหว่างรัน, schema/hash mismatch, expired artifact, raw vs segmented identity และ uncertainty display
- Auth tests ใช้ fake tokens กับ mock/local origins ไม่ยิง token จริงไปพิสูจน์กับเว็บไซต์ภายนอก
- ตรวจ actual API path → subprocess → report → browser/export ของ fixture เดียวกัน; HTTP 200 กับศูนย์ต้นไม่พอพิสูจน์ measurement

### Scientific correctness

- ตรวจ transcription ของสูตร หน่วย และ pool เทียบ source พร้อมตัวอย่างคำนวณที่ตรวจซ้ำอิสระได้; expected ไม่คำนวณด้วย function ตัวเดียวกับที่ทดสอบ
- แยก real-data regression กับ final validation workflows และ fail เมื่อ required dataset ไม่มาแทนการ skip แล้ว green
- Snapshot ยังคงเดิม; source/protocol เปลี่ยนให้บันทึกผลใหม่พร้อมเหตุผล ห้ามบังคับ candidate ให้ตรงค่าที่ผิดเพียงเพื่อให้ snapshot test ผ่าน

### Execution policy ของเครื่องนี้

ใช้ targeted tests ต่อ changes ที่ใช้เวลาสั้นตาม `CLAUDE.md`; full ML/large cohorts ไป workflow ที่มี resource budget ไม่รัน full local ML suite ไม่เพิ่ม GPU/dependency ขนาดใหญ่เพียงเพื่อจัดโครงใหม่ รุ่น deploy ต้องมี web build, typecheck, lint, relevant API/ML gates และ smoke ของ release จริง

## 15. การย้าย เอกสาร และเกณฑ์ความเป็นมืออาชีพ

เก็บ originals ใน `docs/evidence/`, reports และ Git history ตามเดิม ทำ branch/changes แยกสำหรับ implementation หลังมีงานย่อยที่ชัด ไม่ทับ audit วันที่ 10–11 กันยายนเมื่อพบข้อมูลใหม่ สร้าง follow-up audit และ link กลับ

เอกสาร current state ต้องบอก source commit/date และ capability status จากแหล่งเดียว ส่วน historical proposals มีป้าย historical โดยไม่แก้ให้เหมือนว่าอดีตเคยมีสิ่งที่เพิ่งสร้าง `PROJECT_SPEC.md`/`AGENTS.md`/`CLAUDE.md` ลดข้อความซ้ำและชี้ capability/claim registry เมื่อ migration พร้อม

Release มี web build ID, API image/commit, protocol version และ schema compatibility ตรวจได้จาก endpoint และหน้า About/Evidence ที่เหมาะสม; technical identity ไม่ต้องแทรกในทุกขั้นผู้ใช้ แต่ต้องเปิดตรวจได้จากผล

รายงานที่มืออาชีพต้องมีคำถามที่ตอบ ข้อมูลที่ใช้ วิธีที่รัน ตัวเลขและหน่วย กราฟที่ตรง denominator ข้อจำกัด และไฟล์ส่งออกตรวจซ้ำได้ ภาพ 3D ใช้ช่วยตรวจการวัด ไม่ใช้ความสวยแทนหลักฐาน เมื่อผลแย่ให้รายงานตามจริงและใช้ failure cases เป็นข้อมูลสำหรับงานถัดไป

## 16. ขอบเขตของงานที่เสร็จในรอบออกแบบนี้

เสร็จแล้ว: เชื่อม audit เข้ากับแบบระบบใหม่, ตัดสิน keep/rebuild/remove, กำหนด input/result/science contracts, ทางย้าย, candidate ideas และ milestones พร้อมเกณฑ์ผ่าน ได้รับการวิจารณ์เฉพาะด้าน API และ ML จากผู้ช่วยตรวจแบบ read-only และนำเรื่อง ground datum, per-quantity QC, TTL/ownership และ coverage มาแก้ในแบบ

ยังไม่ได้ทำในรอบนี้: เปลี่ยน production code, deploy, รัน benchmark ใหม่, validate ต้นไม้ไทย, ตรวจ archive/license ทุก dataset หรือทำให้แนวคิด sampling ใหม่ชนะ baseline การตรวจ primary sources รอบนี้ครอบคลุม Chave Eq. 4, ทะเบียน TGO, โครง Table 4.4 ของ IPCC, RSE downstream study และ Shivalik ตามข้อความที่อ้าง ไม่ใช่การรับรองทุก coefficient ในระบบแทนการทำ registry audit

เอกสารนี้ทำให้การรื้อมีขอบเขตที่นำไปลงมือและตรวจรับได้ งาน implementation แรกตามแบบคือ **M0 และ M1 ก่อนเปลี่ยน algorithm** เพราะต้องทำให้ข้อมูลเข้าและหลักฐานออกถูกผูกกับงานเดียวกันเสียก่อน
