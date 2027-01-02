# Where the accuracy numbers come from

Twenty-one figures describe how well this pipeline measures a tree: DBH MAE,
height MAE, volume MAPE and their spreads, biases and worst cases, over the 65
destructively harvested trees of the Demol cohort. They are the project's whole
accuracy claim. They appear in the proposal, both READMEs, `PROJECT_SPEC.md`,
`PIPELINE.md`, `WOODLEAF_RESULTS.md` and the web dashboard.

Until 2026-08-13, nothing produced them.

## What was wrong

Two separate failures, and the second was only possible because of the first.

**The block was never derived.** The numbers were averaged from a per-tree table
that had already been rounded for display. That is not a guess — it is visible
in the arithmetic. Every linear statistic in the block was an exact multiple of
1/65 of a two-decimal sum:

| field | published | × 65 |
|---|---:|---:|
| `dbh_mae_cm` | 1.1673846154 | 75.88 |
| `dbh_bias_cm` | −0.5166153846 | −33.58 |
| `height_mae_m` | 0.5446153846 | 35.40 |
| `height_bias_m` | −0.052 | −3.38 |
| `dbh_worst_abs_cm` | 13.54 | — already 2 dp |

The volume figures show the same pattern at four decimals, which is how m³ was
displayed. Rounding each tree's error to the width of a printed column and then
averaging is a real bias, not a cosmetic one, and it is the reason the published
DBH MAE was 3% higher than the pipeline's.

There was already evidence of this in the repository.
`docs/evidence/pointnet_independent_eval/result.json` — the one accuracy
artefact that carried provenance, with a recorded commit, a protocol hash and a
frozen tree list — measured the same cohort with the same tlsep backend and
recorded `dbh_mae_cm = 1.1339` and `volume_mape_pct = 18.93`. The manifest said
1.1674 and 18.77. **The two disagreed for as long as both existed**, and nothing
compared them.

**Then the block went stale.** Five commits between `c498739a` and 2026-08-13
rewrote `qsm.py` — stem tracking, measured volume constants, the crown work.
Nothing required the published figures to be re-derived afterwards, so the
project went on advertising a pipeline measurably worse than the one it shipped.

**And the guard could not have caught either.** `sync_truth.py` protected the
block with:

```python
if validation["demol_65"].get("dbh_mae_cm") != 1.1673846154:
    raise ValueError("Demol DBH MAE must equal 1.1673846154 cm")
```

A literal in a script, compared against a copy of itself in a JSON file. It
could catch someone editing one of the two. It certified as correct a number no
evaluation had ever produced, and it checked one field out of eighteen.

## What the chain is now

```
Demol cohort (65 trees, 691 MB, not in git)
   |
   |  services/ml/scripts/derive_demol_evidence.py
   |  frozen protocol: tree ids, 20,000-point cap, sampling seed, QSM seed
   v
docs/evidence/demol_65/result.json     <- per-tree table at full precision,
   |                                      aggregates rounded once, after
   |                                      averaging, to 6 decimals
   |  sha256 + field-by-field
   v
docs/evidence/core_demo_manifest.json  <- validation.demol_65
   |
   |  scripts/sync_truth.py --write
   v
proposal, READMEs, PROJECT_SPEC, PIPELINE, WOODLEAF_RESULTS, dashboard
```

Three checks hold it together, and they fail in different ways on purpose:

| check | runs | catches |
|---|---|---|
| `sync_truth.py --check` | every push (CI) | manifest edited by hand; artefact edited; documents out of step; any of the 18 fields disagreeing |
| `derive_demol_evidence.py --check` | locally, on demand | the pipeline no longer reproducing the artefact; loss of determinism |
| `tests/test_published_evidence_is_current.py` | locally, in the suite | the same, as part of a normal test run |

The second and third need the cohort, so they skip on CI along with every other
ground-truth test — see [WHAT_CI_DOES_NOT_CHECK.md](WHAT_CI_DOES_NOT_CHECK.md).
CI can prove the published numbers match their artefact. Only a machine with the
data can prove the artefact matches reality.

## What changed in the figures

**This section is about August 2026.** The figures moved again on 2 January 2027;
see [the end of this document](#2-january-2027-a-new-circle-fit).

Re-derived through the frozen protocol at HEAD:

| field | published before | derived | |
|---|---:|---:|---|
| `dbh_mae_cm` | 1.1674 | **0.8983** | −23% |
| `dbh_rmse_cm` | 2.0750 | 1.2110 | −42% |
| `dbh_bias_cm` | −0.5166 | **−0.7976** | worse |
| `dbh_within_10_pct` | 64/65 | **65/65** | |
| `dbh_worst_abs_cm` | 13.54 | **3.95** | −71% |
| `height_mae_m` | 0.5446 | 0.5433 | −0.2% |
| `volume_mape_pct` | 18.7651 | **11.5206** | −39% |
| `volume_within_10_pct` | 18/65 | **32/65** | |

### Where the improvement came from

Not from the fit-quality gate, which is the obvious guess and is wrong.
`MIN_DBH_FIT_QUALITY` was raised from 0.20 to 0.80 on 2026-08-10, but
`compute_qsm` does not read it — the gate is applied by `single_tree.py` and
`main.py`, and the Demol evaluation calls `compute_qsm` directly. All 65 trees
were measurable before and after; none was refused.

The cause was established by running both versions of `qsm.py` over the same
points, the same tlsep labels and the same seeds, changing nothing else:

| `qsm.py` | DBH MAE | volume MAPE |
|---|---:|---:|
| at `c498739a` | 1.1339 cm | 18.93% |
| at HEAD | 0.8983 cm | 11.52% |

The old figures reproduce `pointnet_independent_eval/result.json`'s baseline
exactly, and the new ones reproduce the derived artefact exactly, so the whole
difference sits inside `qsm.py`. It is the stem-tracking and measured
volume-constant work — `baa1128`, `6eab139` — not a threshold.

### The figure that got worse

DBH bias moved from −0.52 cm to −0.80 cm. The pipeline systematically
under-reads stem diameter, and by more than the project had been claiming.

That was chased down and it is not a defect in this code:
[DBH_BIAS_AND_BARK.md](DBH_BIAS_AND_BARK.md). It is not point density and it is
not tree size — it is bark, ordered exactly by how deeply fissured each species
is, from −0.67% on smooth-barked beech to −4.06% on Scots pine. The cohort
authors' own published QSM shows the same under-read in the same order and
slightly larger, and the two implementations' per-tree errors correlate at
+0.78. A tape rides on the bark ridges; a circle fitted to a laser scan settles
between ridge and furrow.

The old −0.52 cm was not a better pipeline. It was the same effect measured
through a table rounded to two decimals.

Carbon scales with DBH squared. A 0.8 cm under-read on a 30 cm stem is 5% of
basal area, which flows straight into the Chave estimate. That belongs in the
uncertainty discussion, not in a footnote.

## What an upload returns

Everything above is the measuring stage called directly on 20,000 points a tree.
An upload keeps up to 200,000 and goes through `process_points`, so until 2
January 2027 the published figures described something no user ran.
`services/ml/scripts/derive_upload_evidence.py` measures the path they do run:

| 65 Belgian trees | trees reported | DBH MAE | worst | height MAE | volume MAPE |
|---|---:|---:|---:|---:|---:|
| sent as a single tree | 61 | **1.00 cm** | 2.47 cm | 0.55 m | 11.0% |
| sent as a plot | 56 | 1.37 cm | 3.69 cm | 0.58 m | 12.0% |

The README and the landing page quote the first row. The result is
`docs/evidence/upload_path/result.json`, held to the manifest the same way as the
others. It needs both cohorts and takes about eight minutes:

```bash
cd services/ml && .venv/Scripts/python.exe scripts/derive_upload_evidence.py --check
```

Ten times the points makes little difference here. Over the 60 trees both ways
report, DBH error is 0.97 cm at 20,000 and 0.99 through the upload path, height
0.56 and 0.55 m, volume 11.0% and 11.2%. The tropical cohort moves more, 1.26 to
1.47 cm: see [CAMEROON_EVIDENCE_CHAIN.md](CAMEROON_EVIDENCE_CHAIN.md).

Choosing the wrong input mode costs more than the point count does. The same 56
trees read 0.99 cm as single trees and 1.37 as plots, and 5 more get no diameter.
Nothing in the product notices the wrong choice.

The 20,000-point run stays as it is. It was built to compare two wood/leaf
methods, and both sides pay the cap equally.

## Refreshing the figures

Any change to `qsm.py`, `wood_leaf_separation.py`, `single_tree.py` or the
protocol changes these numbers. The sequence is:

```bash
python services/ml/scripts/derive_demol_evidence.py
python services/ml/scripts/derive_cameroon_evidence.py
python services/ml/scripts/derive_upload_evidence.py
```

Then repin the manifest from each artefact — the hash and every field —
and run `python scripts/sync_truth.py --write` to carry them into the
documents. `sync_truth.py --check` will refuse anything typed by hand.

Do not edit `core_demo_manifest.json` directly. That is what produced the
figures this document exists to explain.

## 2 January 2027: a new circle fit

`qsm.measure_dbh` chooses and refuses circles differently from pipeline 0.5.1 on.
Two independent audits had shown it reporting wrong diameters at full confidence;
[DBH_SUPPORT.md](DBH_SUPPORT.md) has the rules and why. They were chosen on
synthetic stems and committed before this cohort was run. Everything above
describes the earlier fit, whose artefact is `docs/evidence/demol_65/result.json`
at commit `be17325`.

| field | earlier fit | now | |
|---|---:|---:|---|
| trees the product reports | 62 | **61** | |
| `dbh_gate_applied_mae_cm`, those trees | 0.847 | **0.971** | worse |
| `dbh_gate_applied_worst_abs_cm` | | **2.56** | |
| `dbh_mae_cm`, all 65 forced | 0.898 | **1.262** | worse |
| `dbh_bias_cm`, all 65 forced | −0.798 | **−0.635** | |
| `dbh_worst_abs_cm`, all 65 forced | 3.95 | **19.10** | worse |
| `volume_mape_pct`, all 65 forced | 11.52 | **12.71** | worse |
| height | | | unchanged |

On this cohort the new fit is a little worse, and that is the price, not a
mistake in the running of it. These are clean scans taken from all sides, where
the old habit of taking the circle with the most points did no harm.

Nearly all of the change over 65 trees is one of them. FEXC-14 is 39.8 cm by
tape; it read 35.8 and now reads 58.9. Its slice is too ragged for any circle,
its fit quality is 0, and the product refuses it. The protocol measures all 65
with the gate off, so it counts here. The published headline is now the gated
figure, with the forced one beside it, as it already was for Cameroon.

The other three refused trees are LXDC-04, PSYLB-12 and PSYLB-14. They read 0.6,
1.8 and 1.3 cm low: accurate trees, lost.
