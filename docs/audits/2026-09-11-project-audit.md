# TreeQ Carbon Platform — ตรวจสถานะและแผนพัฒนาทั้งโครงการ

ตรวจ 10–11 กันยายน 2026 (Asia/Bangkok) ที่ commit **`6ae2e4816afe80071d1b60f032d1677facfacee6`**

## ข้อสรุปที่ใช้ตัดสินใจ

**TreeQ เป็น research prototype ที่มี pipeline ใช้งานจริง หลักฐาน geometry และ allometric บางขอบเขต และระบบตรวจ provenance ที่พัฒนาไปมากแล้ว แต่ยังไม่พร้อมเป็นบริการสาธารณะที่วิเคราะห์ป่าจริงทั่วไปอย่างน่าเชื่อถือครบเส้นทาง**

คำว่า “implemented”, “ผ่าน test”, “มี scientific validation” และ “deploy ใช้ได้จริง” เป็นคนละเงื่อนไข โครงการผ่านบางข้อของแต่ละส่วน ไม่ควรแปลงเป็นเปอร์เซ็นต์ความสำเร็จเลขเดียวโดยไม่มีเกณฑ์

สิ่งที่มีน้ำหนักที่สุดคือการมีผลจากข้อมูลจริงที่เปิดข้อจำกัด การคง `tlsep` เป็น default แม้มี PointNet++ และการเก็บผล `FAIL_METRICS` ไว้ตรวจสอบ การพัฒนารอบต่อไปควรทำให้ **ไฟล์ที่วิเคราะห์ตรงกับผลที่แสดง, โปรแกรมควบคุมทรัพยากรได้, uncertainty ถึงมือผู้ใช้ และหลักฐานตรงกับเส้นทางที่เปิดให้ใช้จริง** ก่อนเพิ่ม classifier, GPU, database หรือ marketplace

รายงานนี้เป็น audit และแผนแก้ ไม่ได้แก้ production code, เปลี่ยนสูตร, เทรนโมเดล, deploy, push หรือสร้างค่าใช้จ่าย รายงานและสคริปต์ตรวจใหม่อยู่ใน `docs/audits/`; ไม่ทับรายงานทดลองต้นฉบับ

## 1. ระบบปัจจุบันทำอะไร

ผู้ใช้มี point cloud ของต้นไม้/แปลงอยู่แล้ว ระบบวัด geometry จากจุด ใช้ชนิดไม้ที่ผู้ใช้ระบุหรือ density fallback แล้วคำนวณค่าประมาณชีวมวลและคาร์บอน ผลยังไม่ใช่การวัดคาร์บอนโดยตรง และ stock ณ เวลาเดียวไม่ใช่ปริมาณดูดซับต่อปี

```mermaid
flowchart TD
  A["Point cloud ที่ทราบหน่วยและที่มา"] --> B{"เส้นทางวิเคราะห์"}
  B --> C["แปลง: ground → normalize → CHM → watershed"]
  B --> D["ต้นเดี่ยว: เส้นทาง single-tree"]
  C --> E["แยก wood/leaf: tlsep"]
  D --> E
  E --> F["DBH + height + stem tracking / taper estimate"]
  F --> G{"geometry ผ่าน gate หรือไม่"}
  G -->|"ไม่ผ่าน"| H["คืน excluded + reason"]
  G -->|"ผ่าน"| I["ชนิดไม้ที่ระบุ / density fallback"]
  I --> J["Chave / optional T-VER → biomass → C → CO₂e"]
  J --> K["JSON + diagnostics + provenance + segmented PLY"]
  K --> L["Web viewer / frozen demonstration"]
```

**Web:** Next.js + TypeScript + Tailwind + Three.js มี landing, login/signup, viewer และ frozen demo ที่ตรวจ hashes มี client สำหรับ synchronous API แต่ไม่มีประวัติการวิเคราะห์ที่บันทึกลง project database และไม่มี GIS/marketplace/certification ที่เสร็จแล้ว

**API:** FastAPI เรียก ML ผ่าน subprocess และคืนผลใน request เดียว มี upload validation, concurrency slots, rate limit, timeout, readiness และ segmented file store ไม่มี SQLAlchemy/database layer หรือ async worker ในเส้นทางปัจจุบัน Supabase Auth เป็นอีกระบบหนึ่ง ไม่ได้แปลว่ายังมี measurement database

**ML:** เส้นทาง CPU เป็นหลัก `tlsep` เป็น geometric baseline ไม่ใช่ trained PointNet++; species classifier ยังเป็น stub จุดเด่นที่มีจริงคือ geometry, failure reporting และ traceability ไม่ใช่ end-to-end AI classifier ที่ทำทุกขั้น

แผนภาพแสดงเส้นทางที่มีใน ML library ไม่ใช่ตัวเลือกที่ API เปิดครบ: API ปัจจุบันเรียก `pipeline.main process` → `process_file` → `process_points` ซึ่งเป็น **plot path** เสมอ ยังไม่มี input-mode selector ที่ dispatch ไป `single_tree.py` การ upload ต้นเดี่ยวจึงไม่ได้แปลว่าจะใช้ protocol เดียวกับ isolated-tree benchmark ต้องกำหนด input mode/contract ให้ชัดก่อนนำตัวเลข validation ไปผูกกับ UX

**สิ่งที่ถอดออกแล้ว:** mobile/photogrammetry, async queue และ database implementation ที่ไม่มีผู้ใช้ การนำกลับต้องมี use case ใหม่รองรับ ไม่ควรทำเพียงเพราะเอกสารเก่ายังเขียนอยู่

## 2. สถานะแต่ละขั้น

| ส่วน | โค้ดมีจริง | หลักฐานที่รองรับ | ช่องว่างก่อนเคลมกว้างขึ้น |
|---|---|---|---|
| Ground classification | grid heuristic | unit/synthetic tests | ไม่ใช่ CSF; ยังไม่มี real-plot final validation |
| Height normalization | KNN-IDW | unit/synthetic path | ไม่ใช่ TIN; พื้นเอียง/จุดพื้นหายต้องทดสอบแยก |
| CHM | raster max-Z + processing | ใช้ใน plot path | dense allocation ต้องจำกัด extent/cell budget |
| Individual tree segmentation | watershed | synthetic plot รวมถึงต้นจริงวางบนพื้นสังเคราะห์ | ยังไม่ใช่ validation ของ real forest plot/understory/overlapping crowns |
| Wood/leaf | `tlsep` default; PointNet++ experimental | external benchmark และผล historical | baseline external Wood IoU ต่ำ; Cameroon leaf-stripped ใช้ยืนยันขั้นนี้ไม่ได้ |
| DBH/height/volume | circle fit, stem tracking, taper/residual crown | Demol และ Cameroon | ไม่ใช่ full branch-level TreeQSM; พูพอน/occlusion/ขนาดใหญ่ยังจำกัด |
| Species | caller-supplied หรือ unknown | catalogue มี 5 แถว | ไม่มี classifier inference; เลือก species เดียวต่อไฟล์ไม่แก้ mixed-species plot |
| Allometric | Chave default; T-VER opt-in | มี comparison กับ harvested tropical AGB | ค่าสัมประสิทธิ์รายชนิดยังปิด; BGB/carbon fraction ไม่ได้วัดตรงจาก cohort |
| Web/frozen demo | มีและส่งหน้าได้ | CI build/unit/browser + HTTP | live API URL ว่างใน deployment; uncertainty บางส่วนไม่ถึง UI |
| Operations | Docker build/readiness/small API smoke | CI API ผ่าน | ไม่มีหลักฐาน production SLA/load budget/host ถาวรที่ใช้งานอยู่ |

รายละเอียด source และ repro อยู่ในรายงาน [Web](2026-09-10-web-audit.md), [API](2026-09-11-api-audit.md) และ [ML](2026-09-11-ml-audit.md)

## 3. ตัวเลขปัจจุบันและความหมายที่ถูกต้อง

ตัวเลขต่อไปนี้อ่านจาก committed evidence และตรวจ consistency gates ในรอบนี้ **ไม่ได้รัน raw cohorts ใหม่ทั้งหมดบนเครื่องนี้**

| หลักฐาน | ค่าที่บันทึก | วิธีตีความ |
|---|---|---|
| Wan PointNet++ | Wood IoU 0.418; Leaf 0.808; mean 0.613; accuracy 0.831 | loader เดียวกันใช้เลือก best epoch ด้วย จึงไม่ใช่ independent final test |
| Independent external segmentation | `tlsep` macro Wood IoU 0.195878; PointNet++ 0.237287 | เป็นคนละ protocol/aggregation กับ Wan ห้ามนำสองแถวมาเทียบเหมือนชุดเดียว |
| Independent downstream | DBH MAE candidate/baseline 1.159141/1.133948 cm; height 0.950850/0.543323 m; volume MAPE 21.749242/18.928262%; measurable 49/65 | candidate ยังไม่ผ่าน non-regression และ coverage จึงมี verdict `FAIL_METRICS` |
| Demol geometry 65 ต้น | DBH MAE 0.898318 cm; height MAE 0.543323 m; volume MAPE 11.520556% | isolated tree, 20k-point protocol; cohort ถูกใช้พัฒนา/calibrate geometry ด้วย ไม่ใช่ทุกส่วนเป็น untouched final test |
| Cameroon gate-applied DBH | MAE 1.369868 cm สำหรับ 27 ต้น; ปฏิเสธ 33 จาก 60 ที่ geometry วัดออก | coverage 45% ของ 60 หรือ 44.3% ของ cohort 61; ต้องเผย denominator พร้อม error |
| Cameroon forced-output DBH | MAE 11.254575 cm บน 60 measurable | เป็น error เมื่อบังคับให้ตอบ ไม่ใช่ confidence upper bound และไม่ใช่ error ของ 27 accepted trees |
| Cameroon field D/H → AGB | Chave median APE 13.999223%; T-VER mixed-deciduous 20.850468% | เทียบกับมวลเหนือดินที่ชั่งจริง; Chave ใกล้กว่า 37 ต้น T-VER ใกล้กว่า 24 ต้น; ไม่ใช่ข้อสรุปสำหรับทุกป่าไทย |
| Cameroon cloud geometry → Chave | median APE 27.302615% | คนละ route กับ field-measured D/H และไม่ใช่ pass-gated end-to-end carbon accuracy ของ production |
| Deterministic core demo | 3 ต้น; 1,036.09 kg C; 3,798.99 kg CO₂e | synthetic reproducibility evidence ไม่ใช่ accuracy test; frozen viewer bundle เป็นคนละ artifact และมี totals ต่างเล็กน้อย |

**เหตุผลที่ห้ามใช้แต่ headline error:** gate อาจปฏิเสธต้นใหญ่/พูพอนมากเป็นพิเศษ ซึ่งอาจเป็นต้นที่มี biomass มาก การรวมเฉพาะ accepted trees จะเป็น subtotal ของต้นที่วัดได้ ไม่ใช่ total carbon ของป่าทั้งแปลง ต้องแสดง omitted trees และ partial total ชัดเจน การเพิ่ม coverage จึงสำคัญพอ ๆ กับการลด MAE

**ความผิดพลาดต่อเนื่องตามสูตร:** Chave มีรูป `AGB = 0.0673 × (ρ × D² × H)^0.976` โดย D เป็น cm, H เป็น m และ ρ เป็น g/cm³ ดังนั้นใกล้ค่าปัจจุบัน ความคลาด D 1% ส่งผลต่อ AGB ราว 1.95% ส่วน H และ ρ 1% ส่งผลราว 0.98% แต่ไม่ควรนำตัวอย่าง differential นี้ไปแทน empirical uncertainty ของระบบทั้งหมด

ใน CSV density เก็บ kg/m³ แล้วต้องแปลงเมื่อใช้สูตร; สัก/ยางนา/ยางพารามี `density_verified=yes` ส่วนไผ่/มะค่าโมงยัง `no` และทั้ง 5 แถวมี `coefficients_verified=no` จึงห้ามสรุปว่ามีสมการเฉพาะชนิดที่ตรวจครบแล้ว ไผ่อยู่นอก domain ของ Chave tree model ต้องแยกเป็นข้อจำกัดจริง ไม่ใช่เพียงข้อความประกอบ

**ตัวอย่างที่รันจริงรอบนี้:** `calculate_carbon(30,18,'Tectona grandis')` ใช้ `chave_pantropical`, density 525 kg/m³ ได้ AGB 460.656495 kg, BGB 110.557559 kg, carbon 268.470605 kg และ **CO₂e 984.392219 kg** ไม่ใช่ประมาณ 1,233 kg ตามตัวอย่างเก่า ช่วงจาก density assumption คือ 888.196099–1,080.357355 kg CO₂e; ยังไม่ใช่ความไม่แน่นอนทั้งหมดของต้นไม้จริง

## 4. สิ่งที่ต้องแก้ก่อนเพิ่มผู้ใช้

ระดับ P1 หมายถึงควรแก้ก่อนเปิดบริการวิเคราะห์กว้างขึ้น; P2 คือ correctness/operation/evidence ที่ต้องจัดการในรอบถัดมา ไม่ได้หมายความว่ามี incident เกิดขึ้นแล้ว

| ลำดับ | ปัญหา | หลักฐาน | การแก้ที่มีขอบเขตชัด |
|---|---|---|---|
| P1 W01 | runtime handoff ยอม tunnel host แล้ว API client แนบ Supabase access token | actual TS modules + mock session/fetch ยืนยัน bearer ไป arbitrary accepted tunnel | ไม่แนบ Supabase JWT ให้ demo runtime; authenticated API ต้อง exact trusted origin และ endpoint policy |
| P1 W02 | เลือก B ระหว่างรอผล A แล้วภาพ/ผล A แสดงใต้ชื่อ B | actual viewer handlers + deferred response ยืนยัน mismatch | invalidate run generation เมื่อเลือก/reset; ตรวจทุก async continuation; abort/ล้างผลเก่า |
| P1 W03 | PLY header สั่ง allocate ก่อน point limit | input 115 bytes ขอ Float32Array 12 GB; spy ดักก่อน allocation จริง | validate count/safe integer/body size/upper limit ก่อน allocate และอ่านแบบ bounded |
| P1 M01 | CHM dense raster ขึ้นกับ XY extent ไม่ใช่เพียงจำนวนจุด | source path ทำ `np.full` ตาม grid dimensions; ดู ML repro | ตรวจ units/finite/extent และ cell budget ก่อน allocation; คืน refusal code |
| P2 W04 | callback ต่อ origin+next โดยไม่ validate | mocked successful exchange ทำ `@host` redirect ออก origin | helper same-origin relative path + tests สำหรับ URL forms ที่เสี่ยง |
| P2 W05 | ข้อความ online viewer อ้างแยก wood/leaf ใน browser | parser อ่าน labels เดิม ไม่มี segmentation เมื่อเปิด raw PLY เฉย ๆ | ใช้คำว่าแสดง point cloud/labels ที่มี; แยก analysis capability ตาม backend readiness |
| P2 W06 | uncertainty range/basis ถูกทิ้งระหว่าง artifact → view model | raw JSON มี low/high แต่ UI รับเพียงค่ากลาง | ส่งผ่านช่วงและที่มา พร้อม label ว่าเป็น density sensitivity ไม่ใช่ total confidence interval |
| P2 Integration | มี single-tree library แต่ API เรียก plot path เสมอ | `pipeline_runner.py` → `main.process_file` → `process_points` | ระบุ/เลือก input mode อย่างชัดเจนและ validate เส้นทางที่ผู้ใช้เรียกจริง |
| P2 Ops | upload/body processing, artifact lifecycle และ readiness concurrency ยังมีช่องว่าง | ดู API report แยก reproduced/code-supported | body cap ก่อน multipart parse, bounded single-flight readiness, disk TTL/accounting ที่รอด restart |
| P2 Docs | spec/guidance/generated blocks/live site ไม่ตรงกัน | truth check ผ่านแต่ prose ยังพูด async/mobile/DB และ public site ยัง NSC | แยก active status กับ historical; sync semantic claims และ verify deployed release |

Source หลักของ W01: `apps/web/src/lib/demo-runtime.ts:11`, `api.ts:114`; W02: `apps/web/src/app/(dashboard)/dashboard/viewer/page.tsx:90`, `:161`; W03: `apps/web/src/lib/ply-loader.ts:155`; W04: `apps/web/src/app/auth/callback/route.ts:21`; W06: `apps/web/src/lib/result-view-model.ts:23`

Root อ่าน source และรัน [safe reproducer](repro-web.cjs) ซ้ำ ยืนยัน W01–W04 ครบ ดู [ผลรันอิสระของ root](2026-09-11-web-repro-verified.json) ไม่มี real JWT, external exploit requests หรือ large allocation จริง ผลนี้พิสูจน์ code paths ใน local harness ไม่ใช่หลักฐานว่ามีผู้โจมตี production แล้ว

## 5. สิ่งที่ควรเก็บไว้ ไม่ต้องรื้อใหม่

1. **Fail-closed model promotion:** มี protocol/checkpoint/hashes และ non-regression policy ควรรักษาไว้ แม้ผล candidate ไม่ดี
2. **Committed per-tree evidence:** ช่วยตรวจว่าตัวเลขมาจากไหนได้ และเก็บ negative results ที่มีประโยชน์ต่อการตัดสินใจ
3. **Frozen demo ตรวจ integrity:** ไม่แสดงผลที่ hash ไม่ตรง ใช้สำหรับสาธิตได้แม้ไม่มี analysis host แต่ยังต้องโหลด assets จากเว็บ ไม่ใช่ offline-first โดยอัตโนมัติ
4. **Explicit exclusions:** แยก detected/measured/excluded และ reason codes แล้ว ดีกว่าบังคับทุกต้นให้มี carbon เป็นตัวเลข
5. **CPU architecture และ synchronous API:** เหมาะกับ prototype ถ้าตั้ง resource caps และ latency budget ชัด การแก้ปัญหาที่พบไม่จำเป็นต้องเริ่มด้วย queue/GPU/database
6. **CI ครอบคลุมหลายชั้น:** Web unit/browser/build, API lint/types/tests/container และ ML truth contracts มีจริง ต้องเพิ่มตรง blind spots ไม่ใช่เพิ่ม test count อย่างเดียว

## 6. สถานะเว็บไซต์และ CI ที่ตรวจจริง

**Public web:** GET `/`, `/demo`, `/dashboard/viewer` ตอบ 200 แต่ `/api/runtime-config` คืน `{"apiUrl":null,"hasToken":false}` ณ เวลาตรวจ การเปิดหน้าได้จึงไม่แปลว่าวิเคราะห์ upload ใหม่ได้ ผู้มี runtime handoff อาจใช้ backend ของ session ตนได้ ยังไม่ได้พิสูจน์บริการ API ถาวร

Chrome รอบแรกแสดง landing จริง พร้อมข้อความ NSC 2026, external `tlsep` Wood IoU 0.196 และ Demol DBH 0.90 cm เมื่อกลับมาต่อ Chrome ไม่พร้อมใช้งาน จึงตรวจ HTTP/CI เพิ่ม ไม่ได้เคลมว่าได้ทดสอบ hydration, WebGL, login หรือ analysis ผ่าน browser ครบ

Public HTML ทั้งสามหน้ายังมี NSC 2026 และ landing ไม่ปรากฏ Cameroon ขณะที่ source ปัจจุบันมี Cameroon block และเปลี่ยน framing แล้ว สรุปได้ว่าพบ **content drift ระหว่าง live กับ checkout** แต่ยังไม่ได้อ่าน deployed commit จึงไม่ระบุว่า live อยู่ที่ SHA ใด

| Check | ผลที่ตรวจจาก log | ขอบเขต |
|---|---|---|
| CI Web `34421890904` @ HEAD | build/lint/typecheck ผ่าน; 214 unit tests/31 files; 72 browser tests ผ่าน | build CI ใช้ placeholder auth/API env ไม่ใช่ proof ของ production integration |
| CI ML `34421890849` @ HEAD | 732 passed, 66 skipped; repository contracts 166 passed, 2 skipped | raw-cohort/checkpoint-dependent tests ถูกข้าม; allometric 18 tests มี step แยกซึ่งซ้ำกับ suite ไม่ควรบวกเป็น unique count |
| CI API `34421880365` @ `597c218` | 108 passed, 2 warnings; ruff/mypy/container build ผ่าน; tiny analyze HTTP 200 | เป็น ancestor; diff ถึง HEAD ไม่มี API/production ML implementation change |
| Local Web audit | typecheck/lint ผ่าน; selected 80 tests/7 files ผ่าน | ไม่มี local full build/full suite |
| Local API targeted tests | 39 passed ใน 2.90s | upload validation, analysis concurrency, segmented store และ pipeline readiness สี่ไฟล์; ไม่ได้ครอบคลุม defects ทุกกรณี |
| Local ML allometric tests | 18 passed ใน 0.06s | formula/unit behavior; ไม่ใช่ real-cohort accuracy |
| Local truth checks | `sync_truth.py --check` และ `judge_demo_manifest.py check` exit 0 | integrity/consistency ไม่ใช่ raw-cohort rerun |
| Local safe web reproduction | W01–W04 reproduced | mocks จำกัดขอบเขตและไม่ส่งข้อมูลจริง |

CI links: [Web](https://github.com/Remote55/treeq/actions/runs/34421890904), [ML](https://github.com/Remote55/treeq/actions/runs/34421890849), [API](https://github.com/Remote55/treeq/actions/runs/34421880365). รายละเอียดเครื่องอ่านได้อยู่ใน [verification.json](2026-09-11-verification.json)

**ช่องว่าง Docker smoke:** `.github/workflows/ci-api.yml` ส่ง cloud 3 จุดและตัดสิน fail เฉพาะ HTTP 5xx; HTTP 4xx ยังผ่าน case statement ได้ อีกทั้ง 200 ที่วัดได้ศูนย์ต้นไม่พิสูจน์ว่าการวัดต้นไม้สำเร็จ ควร assert status/schema/provenance และเพิ่ม small synthetic fixture ที่ต้องได้ต้นอย่างน้อยหนึ่งต้น ไม่ต้องโหลด cohort ใหญ่เพื่อปิดช่องนี้

**ช่องว่าง scientific CI:** มีการตรวจ hash กับ per-tree artifact แต่การเปลี่ยน algorithm อาจทำให้ผล raw cloud เปลี่ยนโดย hash ของ artifact เดิมยังตรง ควรแยก scheduled/manual cohort job ที่ดึงข้อมูลตาม manifest และ fail เมื่อ expected cohort checks ถูก skip อย่าบังคับ full suite หนักกลับลงเครื่องที่มีข้อจำกัด

## 7. เอกสารที่ทำให้ตัดสินใจผิดได้ในตอนนี้

- `docs/PROJECT_SPEC.md` ยังระบุวันอัปเดต 16 ก.ค. แม้มีส่วนเพิ่มภายหลัง; §6/§7/§17 ยังมี database/async status, §12/§18 ยังมี photo roadmap ที่ขัด ADR 0007
- `AGENTS.md` ยังแนะนำ stack/worker และตัวอย่าง allometric เก่าบางส่วน แม้ `CLAUDE.md` มี working context ล่าสุดกว่า
- `apps/web/src/app/page.tsx:1` เป็น Client Component และ render `PointCloudViewer` ที่บรรทัด 257 ขัดกติกา landing server/Tailwind/no-canvas ใน repo; ไม่ได้หมายความว่า styled-jsx bug กลับมาแล้ว เพราะไม่พบหลักฐานนั้น
- `allometric.CARBON_VALIDATION_NOTE` ยังบอกว่าไม่เคยตรวจ tropical destructive cohort และอ้าง bias ของ default เก่า ทั้งที่ Cameroon evidence มีแล้ว ข้อความนี้ส่งออกในผลจริงด้วย
- `package.json` ยังมี metadata NSC และ `mobile:run` ที่ชี้ directory ซึ่งถูกลบ

ข้อเสนอคือทำ current-state summary สั้นเพียงจุดเดียวที่ระบุ source of truth และวันที่ ส่วน historical docs ให้คงเนื้อหาเดิมพร้อมสถานะ อย่าใช้ generated truth block เป็นเหตุผลว่า prose รอบข้างถูกทั้งหมด เพราะการตรวจปัจจุบันไม่ได้ครอบคลุมทุกประโยค

## 8. แผนพัฒนาที่ควรทำตามลำดับ

ประมาณเวลาเป็นการจัดสรรงานสำหรับผู้พัฒนาคนเดียว ไม่ใช่คำรับรองระยะเวลา ต้องปรับตามเวลาที่มีและผลทดลอง

| ระยะ | งานหลัก | เกณฑ์เสร็จ | สิ่งที่ยังไม่ต้องเพิ่ม |
|---|---|---|---|
| รอบ 1: ความถูกต้อง/ความปลอดภัย ประมาณ 3–5 วันทำงาน | token boundary, viewer generation guard, PLY/CHM allocation caps, redirect validation | regression tests ของ scenarios ใน audit ผ่าน; normal sample ยังทำงาน; ไม่มีผลปะปน | GPU/queue/database ใหม่ |
| รอบ 2: workflow ใช้งานครบ ประมาณ 1 สัปดาห์ | raw vs segmented copy, uncertainty/basis, partial totals, export JSON+provenance, readiness/error handling, align docs | เปิด sample → วิเคราะห์หนึ่ง run → แสดงรูป/ตัวเลข/เหตุผล → download ผลชุดเดียวกัน → rerun ได้ | PDF สวย/marketplace |
| รอบ 3: หลักฐานใหม่ ประมาณ 2–4 สัปดาห์ตามข้อมูล | verify data/labels/licenses, freeze splits/protocol, CPU baseline, error+coverage+sampling experiments | independent per-tree/site results พร้อม frozen config และ negative results | classifier หลายโมเดลพร้อมกัน |
| รอบ 4: deployment ที่วัดได้ | เลือก CPU host ตาม RAM/timeout/budget ที่วัด, single instance ตามข้อจำกัด state, cleanup+health, public smoke | production commit/config ตรง; actual upload มีผลและ resource logs; error/expiry paths ทดสอบ | distributed workers จนกว่าจะมีเหตุผลเชิงโหลด |
| รอบ 5: paper package | research question, related work, protocol, baselines, ablations, tables/plots, reproducibility instructions | ผู้อื่น derive published metrics ได้และเห็น exclusions/domain limits ครบ | คำเคลม certification หรือ universal accuracy |

ถ้าต้องเลือก **งานแรกงานเดียว** ให้เริ่มชุดแก้ W01/W02/W03 + CHM cap เพราะเป็นเงื่อนไขที่ทำให้ผลและสภาพเครื่องเชื่อถือได้ จากนั้นทำ uncertainty/export แล้วจึงทำ independent experiment

## 9. แนวทางวิจัยที่เหมาะที่สุดจากหลักฐานรอบนี้

เสนอให้เน้น **CPU TLS measurement ภายใต้ point budget พร้อม error-versus-coverage และการถ่ายโอนข้ามพื้นที่** ใช้ geometry/evidence ที่มีเป็นฐาน งานนี้มีคำถามที่ทดสอบได้และไม่ต้องรอ species classifier

ข้อมูลที่ควรศึกษาต่อ: tropical manual-label TLS 148 trees สำหรับ segmentation; Shivalik สำหรับ DBH ที่มี field references; ForestScan สำหรับ plot/census โดยแยก pseudo-label/QSM products ออกจาก ground truth ดู [research roadmap พร้อมแหล่งต้นทางและ protocol](2026-09-11-research-roadmap.md)

ไม่มีชุดใดกลายเป็น final test ใหม่ทันทีที่ดาวน์โหลด ต้องตรวจ tree/site overlap กับทุกการทดลองเดิม ชุดที่เปิดผลไปแล้วใช้พัฒนาต่อได้แต่ต้องเปลี่ยนสถานะเป็น development ไม่เรียก independent final cohort ซ้ำ

การเทรน species หรือเปลี่ยน PointNet++ ควรตามหลัง dataset protocol และ downstream metrics ถ้ายังปรับ geometry แล้วต้องใช้ test cohort เดิมเลือกค่าที่ดีที่สุด การเพิ่มโมเดลจะขยายปัญหา selection bias มากกว่าช่วยพิสูจน์งาน

## 10. ขอบเขตของการตรวจนี้

ตรวจ source/control flow, manifests/results, active และ historical docs, current Git/CI logs, public HTTP และ landing browser observation; ใช้ local reproducible mocks/targeted tests ไม่รัน full local suite หรือโหลดข้อมูลหลาย GB ตามข้อจำกัด `CLAUDE.md`

ไม่ได้ทำ full penetration test, infrastructure/Supabase policy audit, accessibility certification, performance/load certification, การล็อกอินส่งอีเมลจริง หรือ full field validation ของ checkout นี้ ข้อค้นพบจาก source/harness ระบุแยกจาก live behavior รายงานนี้จึงใช้จัดลำดับงานและออกแบบ checks รอบถัดไป ไม่ใช่ใบรับรองว่าทุกบรรทัดของระบบปราศจากข้อผิดพลาด
