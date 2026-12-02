# Day 21 — Cross-date SWIR ROI registration validation

## Objective

Test whether the provisional SWIR coordinate base, image frame and crop-origin hypotheses observed on the 20210401/14_G sample are consistent on an adjacent acquisition date for the same pot-side identifier.

This is a spatial-registration experiment, not a longitudinal disease-label or prediction experiment.

## Pinned second-date acquisition

| Field | Value |
|---|---|
| Dataset | Recherche Data Gouv DOI 10.57745/WVP0FJ, version 1 |
| Modality | SWIR |
| Archive | 20210331.zip |
| Dataverse file ID | 398066 |
| Advertised bytes | 1,774,392,303 |
| Publisher/Dataverse MD5 | 6d9c76ce74a77f2f0460fa15eeee4971 |
| Calendar date | 31 March 2021 |
| DPI | 19 |
| Sample | 14_G |
| Expected coordinate CSV count | 3 |

The 20210331-to-19-DPI mapping is taken from the verified dataset paper timetable and the actual SWIR acquisition table. The SWIR table records three leaves for pot 14, side G at both 19 and 20 DPI.

## Reproducible workflow

The workflow:
1. Downloads the three annotation CSVs and verifies their pinned checksums.
2. Fetches the Dataverse dataset record and verifies the selected archive's file ID, filename, directory label, byte size and MD5 against the pinned configuration.
3. Downloads the 20210331 SWIR archive, verifies byte count and MD5, computes SHA-256, inventories ZIP members and extracts only the allow-listed 14_G header, binary, JPG and leaf-coordinate CSVs.
4. Reconciles the archive leaf-coordinate CSV counts against the source SWIR table for 19 DPI.
5. Deletes the full raw ZIP after inventory and sample extraction.
6. Inspects the actual ENVI header/binary and creates cube/JPG ROI overlays.
7. Runs the source-frame base sensitivity diagnostic and reframed crop-origin sweeps under both the paper-reported 420 × 306 shape and an explicitly exploratory 420 × 307 candidate shape.

## Why test 420 × 307?

The publisher reports a reframed SWIR shape of 420 × 306. In the real 20210401/14_G coordinate CSVs, 15 points have second-column coordinate 307. Under a one-based convention, those become index 306, one greater than the maximum index 305 for a 306-column frame.

A local exploratory re-evaluation of the 20210401 real cube found that an explicit 420 × 307 candidate shape makes the base-1/column-offset-13 mapping frame-valid for that one sample. This is not evidence that the published shape is wrong. The alternate shape is a sensitivity hypothesis to test on the adjacent 19-DPI sample.

## Acceptance criteria for this milestone

- Archive file ID, size and MD5 match Dataverse.
- 14_G sample extraction yields exactly one header, one HYSPEX binary, one JPG and three leaf-coordinate CSVs.
- The archive-to-SWIR-table count reconciliation reports zero discrepancies for 19 DPI.
- ENVI binary size and sensor profile validate.
- Both 420 × 306 and 420 × 307 candidate reports preserve every coordinate and report strict frame-valid counts separately from diagnostic contrast ranks.
- No coordinate base/frame/offset is promoted to final without cross-date visual evidence and a documented explanation of the 306/307 discrepancy.

## Scientific boundaries

The pot-side identifier is useful for comparing spatial coordinate conventions across dates, but it does not prove that leaf1/leaf2/leaf3 are persistent biological identities. Treatment assignment is not observed disease status. No disease classifier, real model metric or forecast is produced by this workflow.


## Date-provenance correction

The first successful Day 21 run exposed a metadata-provenance defect in the base-sensitivity report: it read the date from the primary selected-archive configuration (20210401) even when the input header/sample came from 20210331. The extracted binary, header and archive reconciliation were correctly dated 20210331/19 DPI, but the base-sensitivity JSON and CSV carried the primary-config date. The follow-up now derives YYYYMMDD from the nested sample path when present, validates it against the verified date-to-DPI map, and accepts an explicit --date-folder override. The Day 21 workflow passes 20210331 explicitly. The earlier mislabeled sensitivity report must not be used as a dated 19-DPI result; a corrected workflow run is required.


## Corrected Day 21 execution results — 2 December 2026

The corrected workflow completed successfully on PR #15 head `8ef47eb9f5346dcb0c5b1a1f36e9a41acaafdadf`.

- Workflow: [Day 21 cross-date SWIR ROI validation, run #46903258866](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46903258866)
- Artifact: [terraspectra-swir-20210331-14G-cross-date-roi-audit, artifact 15616683056](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46903258866/artifacts/15616683056)
- Artifact ZIP size: 52,285,934 bytes.

### Archive and sample integrity

| Field | Verified result |
|---|---|
| Archive | `20210331.zip`, Dataverse file ID 398066 |
| Download bytes | 1,774,392,303 |
| MD5 | `6d9c76ce74a77f2f0460fa15eeee4971` |
| SHA-256 | `71711957f0231be99ca05459ffec98f34f8ea13517fe7bcbcce87a5780a38e08` |
| Extracted sample | `20210331/14_G` |
| Extracted files | 6: one HDR, one HYSPEX, one JPG, three leaf-coordinate CSVs |
| Extracted bytes | 70,914,237 |
| Raw archive retained | No; deleted after inventory and sample extraction |

The archive-to-source SWIR table reconciliation compared 96 pot/side cells: 36 observed-count cells all matched, 60 no-acquisition cells correctly had no folder, zero technical-missing cells occurred at 19 DPI, and zero discrepancies were reported. The archive contained 102 leaf-coordinate CSVs across 36 pot-side folders. This validates archive file counts, not pixel registration or biological identity.

### Header and binary

The actual `14_G.hdr` records acquisition date/time 2021-03-31 09:10:32. The cube is 420 rows × 320 columns × 256 bands, unsigned 16-bit, BIL, little-endian, with a 1,974,272-byte header offset. The HYSPEX binary is exactly 70,787,072 bytes, matching the header-derived payload plus offset. Wavelengths span 964.181280–2494.388419 nm in 256 strictly increasing bands.

### Reconstructed-JPG display transform

For the 19-DPI sample, the best full-image display transform was `transpose_flip_columns`, with zero row/column shift and Pearson r = 0.9991190494 over 134,400 valid pixels. The runner-up `transpose` transform scored r = 0.8586147040. The 20-DPI sample independently produced the same best transform family (`transpose_flip_columns`, r = 0.999101 in the Day 20 report).

This is consistent sample-level evidence for the JPG display orientation. It is not proof of the coordinate index base or crop origin and must not be applied to the ENVI cube coordinates.

### Coordinate and crop-shape sensitivity

The 19-DPI coordinate CSVs contain 2,627, 2,292 and 2,141 unique pixels for leaves 1–3, respectively, with no duplicate coordinate pairs.

| Candidate reframed shape | Total candidates | Diagnostic candidates | Fully frame-valid candidates |
|---|---:|---:|---:|
| 420 × 306 (paper-reported) | 30 | 27 | 0 |
| 420 × 307 (explicit exploratory override) | 28 | 27 | 14 |

All 14 fully frame-valid candidates under 420 × 307 use coordinate base 1 and column crop origins 0 through 13. Their worst-leaf ROI-minus-annular-background contrast values are all negative (approximately −35.89 to −30.99 intensity units); none has positive contrast for every leaf. Therefore, the geometric validity result does not identify a unique crop origin or prove semantic ROI registration.

The Day 20 workflow was extended in PR #16 to run the same full crop-origin contrast sweep on the 20210401/20-DPI sample under the explicit 420 × 307 hypothesis. The PR workflow completed successfully:

- Workflow: [Day 20 real SWIR sample audit, run #46906490791](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46906490791)
- Artifact: [terraspectra-swir-14G-header-roi-audit, artifact 15619285893](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46906490791/artifacts/15619285893)

| 20210401 / 20-DPI candidate shape | Total candidates | Diagnostic candidates | Fully frame-valid candidates |
|---|---:|---:|---:|
| 420 × 306 (paper-reported) | 30 | 27 | 0 |
| 420 × 307 (explicit exploratory override) | 28 | 27 | 14 |

Under 420 × 307, all 14 fully frame-valid candidates use coordinate base 1 and column crop origins 0–13. All 14 also have positive worst-leaf ROI-minus-annular-background contrast at the selected 994.185342 nm band (range 6.96–17.04 dark-current-corrected intensity units). The diagnostic rank-1 candidate is base 1, column offset 13, with worst-leaf contrast 17.0378 and mean leaf contrast 262.7988. This is a ranking heuristic, not proof that offset 13 is the correct crop origin; 14 geometrically valid offsets remain.

The 19-DPI 420 × 307 sweep has the same 14 geometrically valid base-1 offsets, but every candidate's worst-leaf contrast is negative (approximately −35.89 to −30.99), and none has positive contrast for every leaf. Among base-1 candidates, the highest worst-leaf contrast is at offset 0, unlike the 20-DPI diagnostic's offset 13. The date-dependent disagreement shows that the single-band contrast ranking is not a stable crop-origin selector. It may reflect date/sample intensity and background differences; it does not establish that the physical crop origin changed.

The 306/307 discrepancy therefore remains unresolved. The 420 × 307 hypothesis is coordinate-bounds-consistent on both inspected 14_G dates, but is not publisher-reported and is not yet a validated dataset-wide shape. No coordinate base, frame or crop origin is selected.

### Cross-date interpretation

The same pot-side folder identifier `14_G` exists at 19 and 20 DPI, but the per-date coordinate masks have different pixel counts. The source paper describes repeated acquisitions and removal of leaves due to sampling, senescence, mechanical injury or technical issues; it does not establish that the per-image labels `leaf1`, `leaf2` and `leaf3` are persistent physical-leaf identifiers. This two-date comparison is consequently a spatial-convention test only, not evidence of a longitudinal biological trajectory or a forecasting-ready outcome table.

### Day 21 conclusion

- Archive checksum, selected sample extraction, 19-DPI count reconciliation and ENVI header/binary structure are verified.
- The reconstructed-JPG display transform is consistent across the two inspected dates.
- The 420 × 307 shape is a plausible coordinate-bounds hypothesis on both inspected dates.
- The crop origin remains ambiguous across 14 source-cube offsets.
- ROI registration is not approved for cohort extraction; reflectance calibration is not validated.
- No pot-date spectra cohort, observed disease classifier, real model metric or future forecast is produced.

## Next gate

1. Repeat the two-date test on additional pot-side samples across the four genotype/treatment assignment combinations. The verified SWIR table and both archive inventories contain three leaves for each of these candidates at 19 and 20 DPI: 14_G (EPO_68/Infected), 18_G (EPO_68/Non-infected), 20_G (EPO_67/Infected) and 22_G (EPO_67/Non-infected). All three static leaf entries in these four groups have confidence level 1 in the source annotation. These are treatment assignments, not observed disease labels. The source SWIR table has 36 observed G-side cells and no D-side acquisitions at either 19 or 20 DPI, so this panel cannot test D-side registration at these dates.
2. Compare per-sample crop-origin hypotheses without pooling pixel masks or assuming that leaf1/leaf2/leaf3 are persistent physical leaves. Require a common documented coordinate convention and sample-specific crop-origin evidence before cohort extraction.
3. Resolve whether the 306/307 discrepancy is a paper dimension typo, a CSV index convention issue or a crop/reframing implementation detail. Preserve the publisher-reported value until evidence supports a correction.
4. Obtain or validate the exact Spectralon SRS99 reference mask/curve and the per-line calibration axis before calling any output reflectance.
5. Only after these gates pass, run cohort extraction and construct the pot-date feature table.
