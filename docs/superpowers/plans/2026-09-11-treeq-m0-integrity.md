# TreeQ M0 Integrity Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development for independent implementation and review. Track actual execution below; do not repeat completed work after compaction.

**Goal:** แก้ defects ที่ยืนยันใน audit ซึ่งทำให้ credentials ไปผิดที่ ผลสลับไฟล์ หรือ input เล็กขอหน่วยความจำมหาศาล และทำให้ artifact TTL ใช้ได้หลัง restart

**Architecture:** ปรับ boundaries ที่ใช้อยู่ก่อนย้าย package/เปลี่ยนสมการ แบ่งงานให้เจ้าของไฟล์ไม่ทับกัน ใช้ targeted regression tests กับ mocks และ allocation spies; ไม่ใช้ข้อมูลจริงของผู้ใช้เป็น exploit fixture

**Tech Stack:** Next.js 14, TypeScript, React 18, Vitest, FastAPI/Python, NumPy, pytest

**Spec:** [TreeQ redesign](../specs/2026-09-11-treeq-evidence-workbench-design.md), เฉพาะ M0 ใน §13 และข้อกำหนด integrity/resource ใน §8/§10

## Global Constraints

- This implements M0, not all M1–M5; no new accuracy or production-readiness claim.
- Preserve original evidence/reports; no formula, sampling or benchmark edits.
- No full local ML suite, no training/GPU/dependency downloads, no production deployment.
- New Python source uses ASCII. Thai UI/docs remain Thai.
- Targeted tests single worker; if shell launch fails with transient CreateProcess error, retry sequentially rather than call it a product defect.
- The user authorized rebuilding the current project and said to continue. Work in the shared authorized checkout; leave a reviewable uncommitted diff and do not push/merge or erase history.

## Ownership and pre-flight

| Tasks | Shared interface | Ruling |
|---|---|---|
| Auth / Viewer | `analyzePointCloud(file, species, signal?)`, `fetchSegmentedCloud(id, signal?)` | Auth implementer owns api.ts; preserve optional signal arguments and root passes them |
| Parser / Viewer | `parsePly(buffer): PointCloud` | Keep signature and declaredCount/labelled semantics; parser errors handled by existing view |
| Spatial / other tasks | No files or interfaces shared | Independent Python helper safeguards |
| Store / other tasks | No files shared | Preserve put/get interface and random artifact identifiers |
| All tasks | Production code versus historical audit | New follow-up record reports fixed/remaining; original repro reports remain untouched |

Ruling: split design migration from M0 bug fixes so regression results can be interpreted; a formula or input-mode change belongs to a later slice, even if the new design recommends it.

## Task 1: Credential routing and redirects

**Files:** `apps/web/src/lib/api.ts`, `api.test.ts`, `apps/web/src/app/auth/callback/route.ts`, associated new callback test and a small shared redirect helper if login also needs it. Do not edit viewer/parser.

**Interface:** existing API exports/signatures remain; optional signal parameters remain usable. Runtime handoff may supply demo traffic, but must never gain permission to request or forward the Supabase session bearer. Authenticated requests use the exact trusted configured origin. Caller-supplied Authorization must not bypass this boundary.

- [x] Add fake-session fetch tests: runtime attacker tunnel gets no bearer and no getSession access; trusted permanent origin can still authenticate; demo token remains distinct; origin redirect is not credential delegation.
- [x] Run the focused failing test before changes.
- [x] Resolve backend together with credential policy; obtain session only in trusted non-demo path; use safe redirect behavior for auth requests.
- [x] Normalize callback/login return paths with URL parsing and same-origin path rules. Test `@example.invalid`, `//example.invalid`, backslashes and a normal dashboard path.
- [x] Run relevant client/callback/login tests once after fixes; report exact commands/results and changed files for review.

Required behavioral assertion shape:

```ts
expect(new Headers(fetchOptions.headers).has('Authorization')).toBe(false);
expect(getSession).not.toHaveBeenCalled();
expect(new URL(redirectResponse.headers.get('location')!).origin).toBe(appOrigin);
```

## Task 2: Bounded PLY parsing

**Files:** `apps/web/src/lib/ply-loader.ts`, `ply-loader.test.ts`; read `upload-limits.ts` constants, do not edit viewer/API.

**Interface:** `parsePly(buffer: ArrayBuffer): PointCloud` remains. Reject unsupported/unsafe headers before creating output arrays. Keep intentional truncated-body behavior for bounded valid headers, with declaredCount distinct from actual count.

- [x] Add safe tests for billion-count/negative/NaN/non-integer header, oversized header/body, nonfinite binary coordinates and finite doubles overflowing float32.
- [x] Observe expected failures with guarded constructors/spies (never actually request giant buffers).
- [x] Cap bytes/header/count before allocation; validate vertex layout; derive safe body-supported capacity; reject malformed metadata and discard/reject non-finite coordinates consistently without fake zero points.
- [x] Run parser and related upload/frozen/demo-pointcloud tests. Preserve fixture compatibility or explain deliberate rejection of previously malformed inputs.

Expected API behavior:

```ts
expect(() => parsePly(overdeclaredTinyBuffer)).toThrow();
expect(Number.isFinite(parsed.positions[0])).toBe(true);
```

## Task 3: Spatial allocation limits

**Files:** `services/ml/pipeline/canopy_height_model.py`, `services/ml/pipeline/single_tree.py`, targeted existing/new tests; tiny shared resource helper only if used by both.

**Interface:** existing signatures preserved or optional bounded keyword added. Reject invalid resolution/coordinates/shape/extent/bin count before np.full/np.arange. Valid small clouds keep prior numeric output.

- [x] Add no-allocation tests for the audit two-point large-extent CHM, invalid resolution and extreme Z histogram; test boundary conditions with a small injected budget if exposed.
- [x] Run red tests with NumPy allocation spies.
- [x] Add finite/domain/dimension budget checks with descriptive ASCII ValueError; account for CHM intermediate arrays in budget rationale, not only one raster.
- [x] Run only CHM and single-tree targeted tests with `--no-cov`; do not run data-dependent/full ML suite.

Safe assertion pattern:

```python
with pytest.raises(ValueError):
    compute_chm_array(np.array([[0., 0., 5.], [100000., 100000., 10.]]))
allocation_spy.assert_not_called()
```

## Task 4: Active-file/run ownership in viewer

**Files:** `apps/web/src/app/(dashboard)/dashboard/viewer/page.tsx`, new/associated viewer tests. API signatures owned by Task 1.

- [x] Add asynchronous regression for analyze A → load B → resolve A, delayed segmented A, reverse file reads and reset during pending work.
- [x] Observe red assertions that old completion changes current state.
- [x] Store generation + abort controller in refs; increment on every input/reset/new-analysis invalidation; guard every awaited continuation and finally block; clear prior report/classification before new analysis; ignore superseded errors. Dispose on unmount.
- [x] Pass existing optional AbortSignal to API helpers and ensure changing species invalidates evidence for the previous species.
- [x] Run viewer regression and current truth-semantics tests; do not change scientific input mode/copy to promise isolated-tree execution in this patch.

Guard implementation shape:

```ts
const generation = ++generationRef.current;
const stillCurrent = () => generationRef.current === generation;
const result = await analyzePointCloud(file, species, controller.signal);
if (!stillCurrent()) return;
setAnalysis(result);
```

## Task 5: Expiry survives store restart

**Files:** `services/api/app/services/segmented_cloud_store.py`, `services/api/tests/test_segmented_cloud_store.py`

- [x] Add fake-clock restart-instance test from audit and orphan-file tests without using user files.
- [x] Observe expiry failure on old implementation.
- [x] Preserve put/get caller interface; persist timestamp/expiry metadata safely and only serve files with valid metadata; enforce disk-aware expiry/eviction for stored IDs; make restart orphan policy explicit.
- [x] Run store tests and directly related API tests with `--no-cov`.

## Integration and follow-up

- [x] Root reviews each task diff for spec compliance and code quality, then performs cross-task tests/typecheck/lint as appropriate.
- [x] New evidence record states red/green tests, commands, limitations and no-deploy status. No full local ML test rerun.
- [x] Update this execution ledger with completed tasks and unresolved scope. Leave architecture design as proposed; do not report M1–M5 implemented from M0 tests.

## Execution ledger

- 2026-09-11: Tasks 1-5 implemented in the shared checkout. Root reviewed integration; API and ML reviewers checked store/spatial helpers. Parser and auth implementations received root follow-up corrections.
- Red evidence: auth/redirect, parser, spatial allocation and viewer regressions failed before fixes. Store expiry failure was reproduced in the original audit; do not infer a separate pre-fix red run for every new store case.
- Final integrated web run on 2026-09-11: 178 tests in 13 files passed. API focused store/endpoint/upload run: 33 passed. ML implementer reported 59 focused tests passed with warnings treated as errors; no full local ML suite.
- 2026-09-12: reviewed viewer-stage copy and removed unconditional segmentation/colour promises; 3 existing stage tests passed. Current TypeScript and Next lint passed, API store Ruff passed, git diff --check passed. sync_truth.py --check and judge_demo_manifest.py check both returned status ok.
- A sandbox escalation initially failed due to automatic-review usage quota. The same focused API test command was approved after the reset and completed; this is resolved, not a remaining product blocker.
- A final review agent returned a partial review then hit a usage limit; do not report complete independent approval. Root completed the source integration review and addressed its viewer-stage finding.
- Store keeps the existing 30-minute TTL/32-entry policy. It is transient storage, can evict earlier, and has no owner binding or durable research archive. This does not implement the future M1 retention/quota design.
- Historical audit reports are preserved. See ../../audits/2026-09-12-m0-implementation-report.md for the new follow-up record and limitations.
- M0 complete within this plan's five bounded tasks; streaming ingress/process-tree quotas, new scientific RunReport and M2 isolated-tree dispatch remain future work. No deployment, push, full ML rerun or new accuracy benchmark occurred.
