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

An independent bounds check of the actual 20-DPI CSVs and the corrected 19-DPI CSVs shows the same geometric pattern under a 420 × 307 candidate: base-1 coordinates fit the reframed shape and all 14 source-cube crop origins 0–13 remain in bounds. This is a coordinate-bounds check only. A full 420 × 307 contrast sweep was executed for 19 DPI, not for 20 DPI; the 20-DPI repository report still uses the 420 × 306 paper-reported shape and has zero fully frame-valid candidates.

The 306/307 discrepancy therefore remains unresolved. The 420 × 307 hypothesis is coordinate-bounds-consistent on these two samples, but is not publisher-reported and is not yet a validated dataset-wide shape.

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

1. Run the full 420 × 307 contrast/crop-origin sweep on the 20-DPI sample, using the same scoring implementation as the 19-DPI run.
2. Repeat the two-date test on additional pot-side samples, including a different side/pot, to test whether the coordinate convention and crop-origin rule generalize.
3. Resolve whether the 306/307 discrepancy is a paper dimension typo, a CSV index convention issue or a crop/reframing implementation detail. Preserve the publisher-reported value until evidence supports a correction.
4. Obtain or validate the exact Spectralon SRS99 reference mask/curve and the per-line calibration axis before calling any output reflectance.
5. Only after these gates pass, run cohort extraction and construct the pot-date feature table.
