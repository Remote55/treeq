# TreeQ: ผลตรวจและ implementation S3 — checkpoint 7 ตุลาคม 2026

## ผลที่ทำจริง

ต่อจาก S1/S2 ใน working tree เดิม เพิ่ม **isolated-tree geometry producer** ที่คืน validated Run v2 report พร้อม provenance snapshot ในหน่วยความจำ วัด DBH candidate และ observed vertical extent แยกกัน ผลที่ใช้ได้ยังเป็น **provisional**; total-tree height ถูก refused และ biomass/density/carbon ยัง unsupported ตามเหตุจริง ไม่มี accepted biological totals หรือ empirical accuracy ใหม่

งานนี้เริ่ม 5 ต.ค. และตรวจ/ปิด checkpoint 7 ต.ค. หลังการใช้งานบัญชีทำให้การตรวจบางขั้นหยุดชั่วคราว ไม่แก้รายงาน 4 ต.ค. ย้อนหลังให้ดูเหมือนมี S3 อยู่แล้ว

## ภาพระบบที่ตรวจจากโค้ด

| ส่วน | มีจริงใน checkout นี้ | ยังขาด |
| --- | --- | --- |
| Legacy API | FastAPI synchronous `/api/v1/upload/analyze`, upload guard, species catalogue, bounded analysis slots, segmented artifact store, response/assessment validation | ยัง dispatch plot `pipeline.main process`; ไม่ใช่ isolated Run v2 route |
| Web | Next.js viewer/demo + route `/dashboard/run-v2` ที่แยกจาก legacy, declaration form, Run v2 transport/validation, provenance view และ validated JSON export | Full web test 496/39 files, TypeScript, lint, production build ผ่าน; Chrome render ผ่าน แต่ยังไม่ได้ submit ต่อ test API หรือ verify refusal/export/responsive browser flows |
| S1 | Shared `contracts/python/treeq_contracts`, generated browser boundary, identity/status/dependency validation | Contract validation ไม่ใช่ scientific validation |
| S2 | Bounded ASCII PLY reader, explicit units/axes/datum, float64, deterministic sample, hashes/source mapping | LAS/LAZ ใน protocol ใหม่ยังไม่รองรับ; budgets ไม่ใช่ measured capacity |
| S3 | New provisional geometry producer, raw fitting/QC, independent quantity refusal, exact parameters/labels/mapping snapshot | Snapshot ยังไม่ persist; caller ต้องจัด runtime capture; ไม่มี validated biological height หรือ accepted geometry |
| S3b | Explicit unsupported quantities และ dependency graph | Reviewed biomass/domain/density adapter ยังไม่ implement |
| S4 | CLI/API dispatch และ owned-process lifecycle มีใน checkout; opt-in/demo เท่านั้น | ยังไม่มี durable run retrieval หรือ user ownership; output ตอบกลับใน request แล้ว staging ถูกลบ |
| S5 | เพิ่ม route `/dashboard/run-v2`, declaration form, validated result/provenance view และ RunBundle JSON export | Full web test 496/39 files, TypeScript, lint, production build ผ่าน; Chrome render ผ่าน แต่ยังไม่ได้ submit ต่อ test API หรือ verify refusal/export/responsive browser flows |
| S6 | ยังไม่ผ่าน pilot | durable owner-bound lifecycle, target capacity/restart measurements |
| M5 | Historical evidence/development context ยังเก็บอยู่ | Independent final split/frozen evaluation ของ protocol ใหม่ยังไม่มี |

API ปัจจุบันไม่มี database/async queue ที่ทำงานตามคำอธิบายเก่าใน master spec; อย่าเพิ่มกลับโดยไม่มีงานใช้จริง PointNet++ ยัง Experimental; species classifier ยังไม่ได้กลายเป็นโมเดลที่ตรวจความถูกต้องแล้วจากงานรอบนี้

## ต่อจาก Claude อย่างไร

ตรวจ GitHub วันที่ 7 ต.ค.: repo `Remote55/treeq`, main `a7808f1816fd513e4355abe8374118a86b889864`, **ไม่มี open PR** Remote `claude/kind-noether-syenrm` อยู่ที่ `165b80482aa4ca6d05bbefe1f6a64a91971afbfe`, diverged จาก main: ahead 5 / behind 7 เป็น alternate S1 จาก 13 ก.ย. ใน `packages/run-contract` ที่ยังไม่ได้เชื่อม production

อ่าน handoff/models/semantics ของ branch นั้นแล้ว ไม่ได้ merge สอง contract ที่ต่างกันมาปนกัน Local S1 มี request/identity binding และ dependency/runtime safeguards ที่เส้นทางต่อไปใช้แล้ว ส่วนแนวคิด structured semantic violation, typed sensitivity basis และ source locator จากอีก branch เก็บเป็นแนวทางพัฒนาภายหลัง ไม่อ้าง test counts ของ Claude branch เป็นผลของ checkout นี้

Original checkout ยังเป็น branch `fix/publish-the-tropical-cohort`, HEAD `6ae2e4816afe80071d1b60f032d1677facfacee6` งาน M0/M1/S1/S2/S3 และ fixes ยัง **uncommitted** ไม่มี push/deploy และยังไม่ได้ integrate main ทุก patch ห้าม reset/clean/pull ทับเพื่อให้เริ่มใหม่

## ข้อผิดพลาดที่พบและแก้

1. **API cancellation/admission:** coroutine ที่ถูก cancel เคยคืน slot ขณะ worker/subprocess ยังทำงาน ทำให้มีงานเกิน limit Fix ให้ running worker ถือ permit จนจบ/timeout/cleanup; pending cancellation คืน permit และ guard ไม่ให้ callable ที่มาถึงช้าเริ่มงานอีก นี่ไม่ใช่การหยุด descendant process tree เมื่อ cancel
2. **Readiness burst:** public/demo cold probes หรือ runtime failure เคยเปิด probe ซ้ำ Fix shared owned Future กับหนึ่ง executor ต่อ API process, shield caller cancellation, success TTL 600 s และ failure backoff 5 s ทดสอบการเรียกพร้อมกันและ cancellation ไม่มี claim quota รวม deployment
3. **Run contract:** report เคยใส่ unrelated quantity ได้ Fix Python/TypeScript ให้ทุก quantity reachable จาก requested roots ผ่าน dependency IDs ในทุก execution state พร้อม positive recursive cases และ negative unrelated cases Shared corpus 55 → 62
4. **Web error:** HTTP สำเร็จแต่ payload invalid เคยแสดงเหมือน server/network ไม่พร้อม Fix ข้อความปฏิเสธข้อมูลให้ตรงสาเหตุ ไม่ leak operator payload
5. **Docker smoke:** gate เดิมยอม 4xx Fix require HTTP 200 และ parse response ด้วย `AnalyzeResponse` คำสั่ง validation expression ผ่าน local synthetic case แต่ไม่ได้พิสูจน์ built image เพราะไม่ได้ build/run Docker รอบนี้
6. **S3 input/config:** reject float32 measurement even when integer coordinates happen to hash identically, reject unsafe coordinate range, verify all-points mapping hash alongside sampled mapping; fresh reviewer พบ config-radius lower bound ไม่ตรง primitive เพิ่ม regression และแก้ constructor ให้ปฏิเสธตั้งแต่ต้น

## S3 ที่เพิ่มและขอบเขตวิทยาศาสตร์

- `pipeline/protocols/isolated_tree.py`: reader input เท่านั้น, validate precision/XYZ/source-index/context ก่อนประมวลผล, segmentation หนึ่งครั้ง, explicit datum หรือ opted-in percentile 1 แบบ linear ของ retained analysed Z
- `qsm.measure_dbh_candidate`: raw diameter/quality/center/residual/slice indices ใช้ shared fitter เดิมพร้อม search radius default 2 m ไม่ clip เป็น 120 cm; historical wrappers และ numerical allometry ไม่เปลี่ยน
- Reporting cap 120 cm และ fit floor 0.8 เป็น development/operational policies ที่บันทึกไว้ ไม่ใช่ universal biological boundaries และไม่ใช่ independently validated thresholds
- DBH ที่ไม่ผ่านเป็น null พร้อม reason/diagnostics; extent ของ retained points ยังอยู่ได้เมื่อ DBH refused ไม่ใช้ wood-mask maximum แทน total height
- Snapshot ผูก protocol/config/request/input/runtime/labels/mapping/reader budgets ด้วย canonical digest; source hash เป็น identity ไม่ใช่ retrieval URL และ memory snapshot ยังไม่ทำให้ export replay ได้
- อ่าน primary convention จาก [FAO National forest inventory §6.2](https://www.fao.org/4/ae578e/ae578e06.htm) แต่ยังไม่ได้ตรวจ irregular stem, buttress, lean หรือ capture completeness ครบ จึงไม่ให้ accepted DBH/H ดู [criteria ของ prototype](../ml/ISOLATED_TREE_PROTOCOL_V1.md)

## Verification ที่เห็นจาก tool output

**Counts overlap — ห้ามบวกเป็นยอด tests ทั้งโปรเจกต์** Browser/Python ใช้ shared cases และ ML combined มี S3 tests อยู่แล้ว

| Scope | ผลสุดท้ายของ root |
| --- | --- |
| Web unit suite, one worker, `--run` | 476 passed / 38 files, 29.69 s |
| Web TypeScript / Next lint | ผ่าน; no ESLint warnings/errors |
| API focused regression 9 files | 171 passed, 1.18 s; ML subprocess mocked ตาม test |
| API mypy / Ruff | 27 source files ผ่าน / ผ่าน |
| API v2 contract + both exporters | 89 passed, 0.22 s |
| ML installed-wheel v2 contract/exporter | 80 passed, 0.41 s; installed Python module hashes ตรง source ทุกไฟล์ที่ตรวจ |
| ML S2/S3 + legacy tiny geometry regression 5 files | 106 passed, 7.62 s |
| S3 alone after final whitespace normalization | 17 passed, 0.48 s |
| Exact ML CI Ruff scope / S3 formatter | ผ่าน / 2 files already formatted |
| Legacy/v2 generator checks | `stale: []` ทั้งคู่ |
| CI validator expression, local synthetic response | ผ่านจาก API working directory; ไม่ใช่ container test |
| `git diff --check` | ผ่าน; Git มี line-ending warnings ตาม Windows configuration |

Exact commands อยู่ใน [handoff](../handoffs/2026-10-07-claude-continuation.md) Python CLI ใน ML ใช้ wheel ปกติ แยกจาก API editable install: `scratch/s3-wheels/treeq_contracts-2.0.0-py3-none-any.whl`, 9,308 bytes, SHA-256 `3baffe099a0d84326c01346ff0c9d3463ef1b659aabe2d243b328b670fa99382` Local unreleased wheel ไม่ใช่ PyPI publication; old S1 wheel/report ยังเก็บเดิม

TDD: producer แรก RED เพราะยังไม่มี implementation; precision/range/mapping regression เห็น RED ก่อนเพิ่ม guards API/web/closure fixes มี RED→GREEN ตาม scoped agents รอบ 5 ต.ค. Fresh reviewer radius case เห็น `DID NOT RAISE` แล้ว combined regression GREEN หลัง guard

คำสั่งที่ผิดและแก้ invocation: รอบแรก Vitest เข้า watch mode ได้ 476 passed แต่ root หยุด watcher และ rerun `--run` จน exit 0; Ruff จาก root ใช้ scope/config ผิด (`evaluation` ไม่มี, TRY004 ต่างจาก ML config) แล้ว exact CI command จาก `services/ml` ผ่าน; local CI expression จาก root import `app` ไม่เจอ แล้วจาก API directory ผ่าน ไม่ใช้คำสั่งที่ fail มายืนยัน success

## Review

Fresh read-only reviewer ตรวจ S3, API ownership/readiness, closure, CI และ web error flow: **APPROVE_WITH_MINOR** ตาม scope ไม่พบ Critical/Important พบ P3 config radius `0.005 m` ผ่าน constructor แต่ primitive ปฏิเสธ แก้ตาม causal repro ด้วย constructor floor `0.01 m` และ regression Root green suite หลังแก้; reviewer ไม่ได้ตรวจซ้ำทั้ง branch หลัง one-line fix ไม่มี remaining deferred finding จาก review นี้

Independent reviewer tiny check: cm input + translated explicit datum ได้ DBH 30 cm, observed extent 10 m, total height null และ canonical snapshot/protocol refs ตรง แต่เป็น software test ไม่ใช่ scanner/field accuracy

Reviewer declined to judge empirical accuracy, scientific validity ของ thresholds, cohort performance, target capacity, durable replay/export, CLI/API/web v2 integration, Docker/remote CI/production behavior และ unrelated preexisting M0/M1/S1/S2

## ข้อจำกัดและงานถัดไป

ไม่รัน full ML suite, training, large cohorts, production web build, real browser/E2E, Docker หรือ remote CI ใหม่ ไม่มี capacity/SLA/accuracy claim ใหม่ Frozen evidence/demo และ original audit/experiment reports ไม่ถูกแก้ numerical formulas/calibration ไม่เปลี่ยน

อัปเดตหลังตรวจ S4 ใน checkout: CLI `services/ml/pipeline/run_cli.py`, route `POST /api/v1/runs/analyze`, bundle contract validation และ owned subprocess lifecycle อยู่แล้ว route ปิดเป็นค่าเริ่มต้นและมี demo-token gate; bundle ถูกตอบกลับตรง ๆ และ staging ถูกลบหลัง request จบ จึง **ยังไม่ใช่ durable/retrievable user report** หลักฐานการทดสอบรอบก่อนใน handoff มีทั้ง CLI+API synthetic integration แต่ไม่ได้พิสูจน์ web, persistence, target capacity หรือ production behavior

เพิ่ม request-body guard หน้า FastAPI multipart parser ใน `app/core/demo_security.py` สำหรับ route นี้: gate flag ล่วงหน้า, ตรวจ `Content-Length`, และนับ streaming bytes ก่อนส่งให้ parser. หลังรันนอก sandbox API focused suite ผ่าน 45 tests รวม guard `test_demo_security.py` 17 tests; reviewer ยังแนะนำ real FastAPI multipart integration test เพิ่ม ดู [S4 status/verification addendum](2026-10-07-s4-status-and-guard.md)

S5 มี first UI implementation ที่ `/dashboard/run-v2` แยกจาก legacy viewer: form บังคับประกาศ units/axes/tree isolation/datum และ quantity; view ใช้ response ที่ `analyzeIsolatedTree` ตรวจผ่านก่อน แสดง status/reasons/provenance และดาวน์โหลด bundle ที่ผ่าน validation เท่านั้น ไม่มี legacy fallback หรือ carbon calculation. Full web test suite 496 tests/39 files, full TypeScript, lint และ production build ผ่าน; API focused suite 45 tests รวม body guard 17 ผ่าน; Chrome ยืนยันหน้า render และไม่มี API runtime handoff/config ทำให้ submit disabled ตามคาด ไม่มีไฟล์หรือ request ส่งไป backend. **ยังไม่ปิด S5** จนกว่าจะตรวจ browser submit/refusal/export identity และ responsive flow กับ test API. ป้าย DBH/extent provisional, total height refused, biomass/density/carbon unsupported/null ตามจริง งาน durable retrieval/user ownership และ measured capacity เป็น S6 แยกต่างหาก ดู handoff ล่าสุด

S6 ต้องวัด actual target runtime และทดสอบ resource/owner/restart lifecycle; M5 ต้องหา verified independent final cohort แล้ว freeze policy/split ก่อน evaluation ผล Demol/Cameroon/Wan ที่ใช้พัฒนามาแล้วไม่ใช่ untouched final set ของ producer ใหม่
