# Day 22 — Repository status assessment and hosted research console

**Date:** 2026-12-25  
**Scope:** an evidence-qualified assessment of the repository as handed over, and a new hosted
user interface built on the repository's own artefacts.  
**Scientific status:** unchanged — no real-data model metric, detection score or forecast exists.

## 1. Status assessment

### 1.1 What the repository is

A reproducible *research scaffold* for the public wheat–Septoria hyperspectral dataset
(DOI [10.57745/WVP0FJ](https://doi.org/10.57745/WVP0FJ)): 21 documented days of provenance work,
annotation parsing, ENVI validation, ROI-registration audits, grouped modelling utilities, a
fail-closed forecasting audit and a guarded inference contract. It is not a reproduced biological
experiment and does not publish a model.

### 1.2 Software state at assessment

| Check | Result |
|---|---|
| Test suite (`python -m pytest -q`) | 143 passed, 6 warnings |
| Streamlit smoke test | 1 passed |
| Compilation (`python -m compileall scripts tests`) | passed |
| Static test-function count | 144 across `tests/`, `demo/` and `web/tests/` |
| CI workflows | 10 focused workflows (`day10` … `day21`) |
| Python runtime | 3.11 (`.python-version`) |
| Dependencies | direct requirements, **not** a lockfile |

The six warnings are the known scikit-learn 1.9 `SVC(probability=True)` deprecation surfaced in the
Day 15 handover. They do not fail the suite, but the SVM path needs migration before
scikit-learn 1.11.

### 1.3 Evidence ledger

Ten gates are reproduced and recorded, four are open, three are blocked. The console renders this
ledger live; the summary is:

| Status | Gate | Basis |
|---|---|---|
| Verified | Annotation acquisition and checksums | three CSVs matched Dataverse and publisher MD5 |
| Verified | Annotation schema and pot/side/leaf inventory | 279 unique pot-side-leaf keys, 48 pots |
| Verified | Calendar date → DPI timetable | 18 dates, −1 to 20 DPI, four never acquired |
| Verified | SWIR archive byte/MD5 integrity | 20210401 and 20210331 archives |
| Verified | ENVI header/binary consistency | 420 × 320 × 256 uint16 BIL, exact size equation |
| Verified | Archive ↔ SWIR table reconciliation | 36/36 observed cells, zero discrepancies at 19 DPI |
| Verified | Reconstructed-JPG display transform | r = 0.999119 (19 DPI), r = 0.999101 (20 DPI) |
| Verified | Synthetic test suite and layered CI | 10 workflows, full-suite run recorded |
| Verified | Guarded inference contract | `scripts/predict.py`, synthetic tests only |
| Verified | Reproducibility and handover | Python 3.11, CI environment artifact |
| Open | ROI coordinate index base | base 1 plausible, no export source found |
| Blocked | SWIR reframed shape and crop origin | 0 frame-valid under 420 × 306; 14 under exploratory 420 × 307 |
| Open | Spectralon reflectance calibration | candidate patch only; intensity stays uncalibrated |
| Open | VNIR archive verification | no VNIR sample inspected |
| Blocked | Real pot-date spectral table | blocked by registration, not by software |
| Open | Real-data model evaluation | no verified cohort to evaluate |
| Blocked | Future disease-state forecasting | NO-GO, no future symptom-status table |

### 1.4 The critical-path finding

The registration experiment is the bottleneck for every downstream scientific claim:

- Under the publisher-reported 420 × 306 shape, **no** candidate mapping survives the frame bounds.
  Fifteen one-based coordinate points carry a column value of 307.
- Under an explicitly exploratory 420 × 307 shape, 14 base-1 column origins are frame-valid on both
  sampled dates — but all 14 remain geometrically plausible, so geometry does not select one.
- The single-band 994.185 nm contrast ranking picks offset 13 at 20 DPI (positive contrast, +6.96 to
  +17.04) and offset 0 at 19 DPI (negative contrast, −35.89 to −30.99). A selector that reverses
  between adjacent dates is not a selector.

Consequently, batch ROI extraction, the pot-date spectral table, real model metrics and any
forecast remain blocked. Any interface that showed disease predictions today would be fabricating
the missing evidence.

### 1.5 Recommended next actions, in order

1. Resolve the 306/307 discrepancy from the paper's reframing step rather than from contrast scores.
2. Validate the coordinate base and crop origin on a second pot-side identifier and an independent
   date, with a physically motivated registration score (not a single band).
3. Validate the Spectralon mask and per-line axis, then state reflectance explicitly.
4. Download and inspect one VNIR archive sample; reconcile the 12 VNIR/SWIR inventory disagreements.
5. Only then build the pot-date spectral cohort, and only then run grouped model evaluation.

## 2. Why the previous interface was not enough

The Day 16 Streamlit demo was a correct but narrow artefact: two uploaders, a button and a table. It
served a guarded inference demonstration, not the project. Reading the actual state required the
README, the handover, 37 notes and the CI history. That is a documentation problem, and it carried
usability consequences:

| Problem | Consequence |
|---|---|
| Single-purpose page had no status, evidence or roadmap | A visitor could not tell what was verified versus aspirational |
| Raw Streamlit defaults (warning blocks, plain tables) | Hard to scan; no visual hierarchy or data typography |
| No navigation into 37 research notes | The reasoning behind each gate was effectively hidden |
| Registration evidence lived in prose tables | The 306/307 disagreement was hard to see and easy to misread |
| Inference produced only an error or a table | The value of the guard rails was invisible when they worked |
| No mobile, keyboard or theme affordances | Poor reach and poor accessibility |

## 3. The console

`web/` contains a FastAPI service plus a dependency-free, single-page front end.

### 3.1 Information architecture

1. **Overview** — claim headline, evidence ledger dial, project facts, scope.
2. **Claim boundaries** — treatment assignment vs observed status vs forecasting, stated separately.
3. **Evidence board** — 17 gates with status filter, free-text search, detail, evidence links and a
   caveat on every card.
4. **Dataset** — pot identity map, treatment allocation per genotype (12/12), side codes, sensor
   coverage chart with the 964–993 nm overlap, and provenance counts.
5. **Calendar** — 18 acquisition dates with DPI, the four never-acquired days, and both pinned SWIR
   archives with copyable MD5/SHA-256 and their verification runs.
6. **ROI lab** — date and shape controls that recompute candidate counts, frame validity, contrast
   range and the rank-1 heuristic, next to the cube, wavelength, JPG-transform, leaf-coordinate and
   white-reference facts.
7. **Inference** — seven demo scenarios that exercise the real guard, an upload path for trusted
   bundles, the input contract, and an explicit synthetic-fixture banner.
8. **Build history** — 22 milestones grouped into four phases, each linked to its note.
9. **Research notes** — all docs rendered in place with search, deep links (`#docs/<slug>`) and
   GitHub fallback.

### 3.2 Design decisions

- **Honesty constraints are enforced in the interface.** The demo model is fitted on generated
  spectra and labelled as such; the pot grid deliberately does **not** colour pots by genotype or
  treatment, because the per-pot map is not established; problem/shape highlights are labelled
  "publisher-reported" versus "exploratory".
- **Everything is derived, not duplicated.** Counts, dates, sensors, archives and roadmap entries come
  from `config/dataset.yaml`, `docs/` and CI records at request time. The only curated content is
  evidence text with explicit source links, checked against `docs/` at import time.
- **Data-dense, not decorative.** Charts are hand-built SVG with accessible labels; the only purely
  decorative element is the hero spectrum curve.
- **Progressive disclosure.** Cards summarise, `<details>` carries the full basis, and every gate links
  to its note or CI run.
- **Accessibility.** Semantic landmarks, skip link, visible focus rings, keyboard shortcuts
  (`1`–`7`, `/`, `t`, `?`, `Esc`), `aria-live` result regions, `aria-pressed`/`aria-checked` on
  toggles, reduced-motion support, and a light theme for daylight review.
- **Failure UX.** Blocked validation returns the guard's exact message plus the rule and the reason it
  exists — the same information a reviewer needs to fix the input.

### 3.3 Architecture

```
web/
  app.py          FastAPI routes, guarded inference bridge, in-memory CSV exports
  status.py       derived status: config, docs index, test/workflow inventory
  content.py      curated evidence ledger, cube/ROI facts, roadmap overrides
  synthetic.py    seeded synthetic bundle + seven contract scenarios
  static/         index.html, styles.css, app.js (no third-party requests)
  tests/          API-level tests for payload shape, filters, downloads and the guard
```

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | liveness plus version/commit |
| `GET /api/overview` | complete console payload assembled from repository artefacts |
| `GET /api/docs` | note index with derived metadata |
| `GET /api/docs/{slug}` | one note as markdown |
| `GET /api/inference/demo?scenario=` | real `run_inference` call on a synthetic fixture |
| `POST /api/inference/run` | upload a trusted CSV + joblib bundle |
| `GET /api/inference/download/{token}` | predict export (in-memory, one-hour TTL) |

The inference bridge imports `scripts/predict.py` directly, so the console cannot drift from the
documented contract. Uploads are capped at 25 MB per file and joblib payloads are treated as
trusted artefacts.

### 3.4 Run and host

```bash
python -m pip install -r requirements.txt -r web/requirements.txt
python -m uvicorn web.app:app --host 0.0.0.0 --port 8000
```

The Streamlit demo remains available at `demo/app.py`; it is unchanged and still smoke-tested.

## 4. Verification

- `web/tests/test_web_console.py` asserts the overview payload, gate counts and status vocabulary,
  documentation endpoints, roadmap coverage, every synthetic scenario (one accepted, six rejected by
  the real guard), and prediction-export download behaviour.
- A dedicated workflow (`.github/workflows/day22-web-console.yml`) installs core and console
  requirements, compiles `web/`, runs the console tests and boots the server for a health check.
- The core suite (`tests/`) is unchanged and remains green: 150 tests under
  `pytest.ini` (`testpaths = tests demo`).
- Minimal-dependency workflows (Day 15, 17, 21) run `pytest -q` without the console extras.
  `pytest.ini` keeps the optional suite out of that run, and `web/tests/test_web_console.py`
  additionally skips itself when FastAPI/httpx are genuinely absent, so a missing extra can
  never turn into a collection error.

## 5. Limitations and non-claims

The console is a presentation and contract-testing layer. It adds **no** scientific evidence:

- no real model artefact, spectrum, reflectance value, accuracy or forecast;
- the demo bundle's predictions are synthetic and must never be quoted as biology;
- verdicts and counts are only as current as the research notes they are derived from — regenerate
  them by updating the notes and configuration, not the UI;
- the console has no database, no accounts and no persistence beyond a one-hour in-memory prediction
  export;
- joblib deserialisation remains a code-execution boundary; only trusted bundles should be loaded.
