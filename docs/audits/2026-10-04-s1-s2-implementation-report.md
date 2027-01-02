# S1/S2 implementation report — 4 ตุลาคม 2026

## ผลที่ทำจริง

สร้าง shared `treeq-contracts==2.0.0` และ bounded ASCII PLY reader สำหรับ isolated-tree protocol ใน working tree เดิม โดยไม่รัน full ML suite/training และไม่เปลี่ยน numerical allometry/calibration หรือ frozen evidence ไม่ได้สร้าง API v2, scientific producer, หน้าเว็บ v2 หรือ deployment ใหม่

S1 กำหนด request/report version, units/datum declaration, canonical hashes, original-file identity, per-quantity status, mandatory dependencies, completeness และ single-tree aggregate semantics ทั้ง Python/browser ใช้ shared synthetic fixtures และตรวจ runtime payload ก่อนใช้งาน Unknown context เป็น null พร้อม reason ไม่เติม provenance ให้ historical reports

S2 อ่านไฟล์แบบจำกัดทรัพยากรและ streaming, แปลง units ครั้งเดียวโดยคง origin, แยก source/finite/analysed counts, เก็บ source-row mapping/rejection summary และทำ Algorithm R sampling ครั้งเดียว รูปแบบที่รองรับและข้อจำกัดอยู่ใน [reader specification](../ml/POINT_CLOUD_INPUT_V2.md)

## ไฟล์ที่เปลี่ยนในรอบนี้

| ส่วน | ขอบเขต |
| --- | --- |
| `contracts/python/treeq_contracts/*` + pyproject | installable package, request/report/scalars/canonical/semantics/binding |
| `contracts/schema/run-*-v2.schema.json`, `contracts/fixtures/run-v2-cases.json` | generated schemas และ 55 synthetic positive/negative cases |
| `scripts/export_run_contract.py`, `scripts/tests/{run_fixture_data,test_run_contract,test_export_run_contract}.py` | generation, parity/identity/semantics tests |
| `scripts/export_analysis_contract.py` | named roots สำหรับ v2 และ Unicode code-point string length; regenerate legacy Zod โดยไม่แก้ legacy JSON schema/fixtures |
| `apps/web/src/lib/run-contract{,.test}.ts`, `lib/generated/run-*-v2.ts` | Web Crypto digest, semantic parser, expected input/request binding |
| API/ML pyproject + README, root README, API Dockerfile, CI API/ML, `.gitignore` | local package installation/import probes, drift/tests/lint gates; เพิ่ม Open3D EGL/USB runtime dependencies ที่ main แก้แล้ว |
| `services/ml/pipeline/io/*`, `tests/test_point_cloud_input.py` | bounded reader และ 20 tiny tests; ไม่เปลี่ยน historical loaders |
| `CLAUDE.md` + เอกสารใหม่วันที่ 4 ต.ค. | current entry point, ledgers, reader/contract semantics, handoff/checkpoint |

งาน M0/M1 ที่มีอยู่ก่อนยังอยู่ใน working tree อ่าน [รายงาน 13 ก.ย.](2026-09-13-m1-implementation-report.md) เพื่อแยก scope ไม่อ้างว่าการตรวจ S1/S2 เป็นการ re-audit ทุกไฟล์เดิม

## Verification ที่รันจริง

นับแต่ละชุดตาม scope **ห้ามบวกเป็นจำนวน tests ทั้งโปรเจกต์** เพราะ contract cases ซ้ำในสอง Python environments และ browser ใช้ corpus เดียวกัน

| Scope | ผลที่เห็นจาก tool output |
| --- | --- |
| API Python: v2 contract/exporter + legacy exporter | 81 passed, 0.21 s |
| ML Python: wheel-backed v2 contract/exporter | 72 passed, 0.18 s |
| ML bounded reader | 20 passed, 0.29 s; largest synthetic file 50 source rows |
| Web unit suite | 463 passed / 38 files, 27.57 s |
| Web TypeScript + Next lint | ผ่าน |
| API focused legacy regression | 156 passed, 0.68 s; ML subprocess mocked ตามแต่ละ test |
| API mypy | ผ่าน 27 source files |
| Legacy/v2 generator drift | ผ่านทั้งสองคำสั่ง, stale `[]` |
| Ruff ตามขอบเขต CI ML รวม shared package | ผ่าน; แก้ import ordering และใช้ pytest fixture ให้ผลไม่ขึ้นกับ working directory |

Exact repeat commands อยู่ใน [handoff](../handoffs/2026-10-04-claude-continuation.md) Python runtime ที่ตรวจคือ 3.11.9 ML import แบบ `python -I` ชี้ไปที่ `services/ml/.venv/Lib/site-packages/treeq_contracts` ซึ่งติดตั้งจาก normal wheel; API ใช้ editable package

Wheel ที่ทดสอบ: `scratch/s1-wheels/treeq_contracts-2.0.0-py3-none-any.whl`, 9,256 bytes, SHA-256 `1710457874d520825a3dbfa9d3ca8800837a31b9db56bd5d92a0795ac6f0f843` เป็น local build artifact ไม่ใช่ package ที่ publish บน PyPI หรือ immutable release ที่แจกแล้ว

## Review และขอบเขตความถูกต้อง

S1 fresh-context read-only review พบ Important 2 ข้อและแก้แล้วพร้อม RED→GREEN: Python/JavaScript string-length ไม่ตรงกันเมื่อมี non-BMP characters และ diagnostic datum ถูกบังคับเป็น nonnegative ทั้งที่ค่าติดลบได้ เพิ่มการตรวจ model instance ที่ถูก mutate ก่อน publication ด้วย ไม่พบ Critical ใน scope ที่ review

S2 review ไม่พบ Critical/Important; Minor คือ `0.35 m` กับ `35 cm` อาจต่าง 1 ULP หลัง float64 conversion จึง hash ต่างกัน บันทึก policy และเพิ่ม tolerance-based characterization testแล้ว คง conversion เดิม ไม่ปัดพิกัดให้ hash ตรงด้วยวิธีที่ซ่อนอยู่

Reviewer ไม่รับรอง scientific accuracy/QC, maximum capacity, concurrent mutation ทุกกรณี, producer/API integration, Docker หรือ remote CI Tests/hash/import ที่ผ่านพิสูจน์ behavior ใน scope ที่ตรวจ ไม่ใช่ validation วัดต้นไม้จริงหรือ cloud→carbon

## ข้อจำกัดและสิ่งที่ยังไม่รัน

- S3/S3b/S4/S5/S6 และ independent final evaluation ยังไม่ implement ตาม protocol ใหม่นี้ S1/S2 ไม่ทำให้ legacy inherit input provenance ใหม่
- Reader internal result มี byte/header/line caps, mapping และ rejection summary; serialized InputLineage ปัจจุบันมี effective point caps เท่านั้น ต้องเก็บ configuration/mapping artifacts ที่ค้นคืนได้ก่อนอ้าง complete provenance
- ไม่มี production web build, browser E2E, Docker build, remote CI ของ patch นี้, live upload/report smoke, large-cohort benchmark, hardware capacity measurement หรือ full ML suite
- Contract `accepted` เป็น reporting/QC status ตาม policy ไม่ใช่ empirical accuracy หรือ certification; ตอนนี้ไม่มี producer ที่สร้างผลวัด accepted จาก S1/S2
- Current checkout ยัง dirty บน feature branch ที่ HEAD `6ae2e4816afe80071d1b60f032d1677facfacee6`; ไม่มี commit/push/deploy รอบนี้

GitHub ที่ตรวจแบบ read-only วันที่ 4 ต.ค. main อยู่ที่ `a7808f1816fd513e4355abe8374118a86b889864` และไม่มี open PR งาน cleanup 21 ก.ย. ถูก merge แล้ว แต่ original checkout ยังไม่ได้รวม main ทั้งหมด ต้อง integrate อย่างระมัดระวังและตรวจ CI ใหม่ก่อน publish ห้ามใช้ CI เก่ารับรอง patch นี้
