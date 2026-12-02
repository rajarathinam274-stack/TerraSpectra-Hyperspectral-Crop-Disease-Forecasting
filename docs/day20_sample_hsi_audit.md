# Day 20 — Real SWIR sample header and ROI reconnaissance

## Source archive and inventory

The Day 18 workflow downloaded Dataverse file ID 398067 (Data/SWIR/20210401.zip) from dataset version 1, checked the exact 1,773,701,391-byte size and publisher MD5, then computed SHA-256:

- MD5: eceb22056ce83599add42305920c1500
- SHA-256: 5688cf1fb4300ba2b24fe933b93e6ac9de6a917accdbee00d7772227b798ec0d

The archive contains 210 files: 36 headers, 36 HYSPEX binaries, 36 reconstructed JPGs and 102 leaf-coordinate CSVs across 36 pot-side folders (13_G through 48_G).

The reproducible count reconciliation compared all 96 SWIR pot/side cells at 20 DPI:
- 36 observed-count cells; all 36 matched the number of leaf-coordinate CSVs in the ZIP.
- 60 no-acquisition cells; none had a corresponding folder.
- 0 technical-missing cells at 20 DPI.
- 102 leaf-coordinate CSVs total.
- 0 discrepancies.

This validates file-count consistency only, not pixel identity or registration.

## Selected sample 20210401/14_G

The selected pot-side folder contains:
- 14_G.hdr — 4,036 bytes
- 14_G.hyspex — 70,787,072 bytes
- 14_G.jpg — 69,320 bytes
- 14_G_leaf1.csv — 20,816 bytes
- 14_G_leaf2.csv — 17,907 bytes
- 14_G_leaf3.csv — 17,301 bytes

The static Data_description.csv maps pot 14, side G, leaves 1–3 to genotype EPO_68, treatment assignment Infected, confidence level 1. This is not a date-specific disease outcome label.

## Header and binary validation performed on the extracted sample

| Field | Observed |
|---|---|
| Acquisition date/time | 2021-04-01 09:15:52 |
| Lines × samples × bands | 420 × 320 × 256 |
| Data type | ENVI 12 (unsigned 16-bit) |
| Interleave | BIL |
| Byte order | 0 (little-endian) |
| Header offset | 1,974,272 bytes |
| Binary size | 70,787,072 bytes |
| Exact size equation | offset + 420 × 320 × 256 × 2 = binary size |
| Wavelength units | nm |
| Wavelength range | 964.181280–2494.388419 nm |
| Wavelength count/order | 256, strictly increasing |

The binary size exactly matches the header-derived payload plus offset. The sensor profile matches the paper-reported SWIR band count and wavelength range.

## Coordinate observations

The three coordinate files contain 2,717, 2,329 and 2,260 unique numeric pixel pairs respectively, with no duplicate pairs in this sample. The paper defines the columns as vertical row (y), then horizontal column (x). Interpreting them in that order produces a visual overlay aligned with the three leaf strips in the ENVI cube at approximately 994 nm.

The reconstructed JPG has PIL dimensions 420 × 320 (width × height), hence an array shape of 320 × 420. It is transposed and column-flipped relative to the ENVI cube's 420 × 320 row/column axes. A full-resolution local NumPy check compared the 994.185342 nm cube band with the grayscale JPG over all pixels and small shifts: the best transform was `transpose_flip_columns`, row shift 0, column shift 0, Pearson r = 0.999101; the next transform family (`transpose`) reached r = 0.852935. This is strong sample-level evidence for the display transform `x_JPG = row_cube`, `y_JPG = 319 - column_cube`. Do not change cube coordinates because of the JPG orientation.

## Important correction: coordinate frame

The source paper's Methods section states that the hyperspectral images were **reframed to focus on the inoculated area before pixel coordinates were extracted**. It reports reframed SWIR dimensions of 420 × 306, then describes extraction of pixels in the inoculated leaf area and storage of their coordinates in CSV files. Therefore, the coordinate CSVs should currently be treated as **reframed-image coordinates**, not assumed to be source-image coordinates.

Source: [Latchoumane et al. (2025), Data in Brief, DOI 10.1016/j.dib.2025.111404](https://pmc.ncbi.nlm.nih.gov/articles/PMC11919375/), Experimental Design, Materials and Methods §4.3.

This changes the interpretation of the earlier Day 20 overlays and spectra sensitivity output:
- The source-image/zero-offset extraction in `audit_roi_base_sensitivity.py` is only a baseline sensitivity case.
- Its successful execution proves that a candidate mapping can be read and extracted; it does not prove that the coordinate frame is correct.
- The stored cube is 420 × 320, while the paper-reported reframed shape is 420 × 306. The exact crop origin is not published in the paper.
- The largest second-column CSV coordinate is 307. Under the one-based candidate this maps to 306, one greater than the maximum valid index 305 for a 306-column crop. This one-pixel discrepancy must remain visible in the audit; do not clip or silently discard it.

## Reconstructed-JPG overlay validation

The Day 20 audit emits a second overlay on the reconstructed JPG. The mapping is derived from the actual spatial dimensions: the ENVI cube is 420 rows × 320 columns, while the JPG is 420 pixels wide × 320 pixels high (array shape 320 × 420). Therefore a cube coordinate (row, column) is displayed on this transposed JPG at (x=row, y=column). This is a display transform only; it does not change the coordinates used to index the ENVI cube.

Both zero-based and one-based candidates are retained. The candidate masks follow the three visible leaf strips after the axis transform. The one-pixel index-base difference and crop origin remain unresolved. Visual overlap alone is not treated as proof of the correct base or offset.

## Candidate spectra sensitivity extraction

The Day 20 workflow invokes `scripts/audit_roi_base_sensitivity.py` on the extracted 14_G SWIR sample. It calls the existing leaf-ROI extractor twice, once with coordinate base 0 and once with base 1, using the explicitly provisional `source_image`/zero-offset assumption. It writes a long-form CSV containing both candidates and a JSON report with per-leaf spectral correlations and absolute/relative band differences.

The output is a source-frame baseline sensitivity diagnostic for one sample. It is not a validated cohort spectra table, reflectance product, disease classifier or forecasting result. Spectra remain dark-current-corrected intensity because the white-reference workflow has not been validated.

## Reframed crop-origin sensitivity audit

The new `scripts/audit_roi_crop_offset_sensitivity.py` evaluates every non-negative row/column crop origin compatible with the configured source and paper-reported reframed shapes, under both coordinate-base candidates. It masks the ENVI data-ignore value, then scores each candidate on the actual cube band nearest 994 nm using per-leaf ROI intensity minus an annular background region between 5- and 18-iteration dilations. Candidates are ranked by worst-leaf contrast first, then mean contrast, so one bright leaf cannot dominate the score. It reports per-leaf finite-pixel counts, source-cube bounds, and violations of the paper-reported reframed dimensions.

The score is a spatial-alignment heuristic, not a coordinate-convention proof. The script does not select a base, frame or offset. It explicitly preserves the shape-axis assumption and the one-pixel CSV/reframed-dimension discrepancy. ROI pixels containing the ENVI data-ignore value invalidate that candidate rather than being silently dropped. The Day 20 workflow uploads both a candidate CSV and JSON report.

An earlier exploratory JPG check using a two-pixel ring ranked a different offset than wider background annuli, demonstrating that the score is sensitive to how the local background is defined. That JPG result is not used to select a mapping. The new cube-band audit uses a fixed 5–18-pixel annulus and worst-leaf-first ranking; its CI artifact is the next verification gate. Even a stable top-ranked candidate remains provisional for this one sample until checked on additional pot-side images and dates.


## Interpretation of the PR14 real-sample crop-origin audit (2 December 2026)

The Day 20 run on PR #14 completed successfully: [workflow run #46898214352](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46898214352). Its artifact is [terraspectra-swir-14G-header-roi-audit](https://github.com/rajarathinam274-stack/TerraSpectra-Hyperspectral-Crop-Disease-Forecasting/actions/runs/46898214352/artifacts/15614706118).

The artifact contains 30 candidate combinations (two index bases × 15 column origins; row origin 0 under the assumed 420 × 306 rows-by-columns reframed shape). Twenty-seven combinations have source-cube bounds and finite data sufficient for a contrast diagnostic; three are source-bounds-invalid. **None is fully valid under the configured reframed dimensions:** the one-based candidates each retain 15 reframed-bound violations, while the zero-based candidates each retain 37. The one-based violations are the 15 CSV points with second-column coordinate 307; subtracting one gives 306, outside the valid 0–305 index range of a 306-column frame.

The highest-ranked contrast diagnostic is coordinate base 1, row offset 0, column offset 13. Its worst-leaf ROI-minus-annulus contrast is 17.0378 and its mean leaf contrast is 262.7988 dark-current-corrected intensity units at 994.185342 nm. **It still has 15 reframed-bound violations and is not an accepted mapping.** The score is a single-band, single-sample heuristic; it does not prove the crop origin or index convention.

The audit code now distinguishes diagnostic candidates and their contrast ranks from strict candidate validity. A strict candidate must satisfy source-cube bounds, finite ROI/background data, and zero violations of the configured reframed-image dimensions. Diagnostic ranking is retained to compare hypotheses, but it must never be reported as a count of valid mappings. No coordinate base, frame or offset is selected automatically.

## Remaining registration gates

- Validate coordinate base and crop origin on multiple pot-side images and dates.
- Establish whether the paper-reported 420 × 306 shape is stored in rows × columns order; the configuration treats it as that order only for candidate generation.
- Explain the one-pixel maximum-coordinate discrepancy without clipping.
- Confirm the same frame and crop rules for VNIR; do not assume they match SWIR.
- Identify and validate the Spectralon SRS99 white-reference data before calling spectra reflectance.
- Only then run cohort extraction and build the pot-date table.


## Candidate SRS99 white-reference region

The source paper states that each sample was imaged beside a certified SRS99 Spectralon reflectance standard and that reflectance was calculated from dark-current-corrected sample intensity divided by the standard intensity per line (Methods §4.1). The 14_G reconstructed image contains a large, bright, spatially uniform rectangular panel at the bottom of the ENVI cube image. This is a plausible candidate for the in-frame SRS99 standard, but it has not yet been independently identified from a calibration mask or across other images.

A manual NumPy BIL spot-check of the real 14_G binary at the band nearest 994 nm found:
- Candidate interior patch: cube rows 375:405, columns 60:250 (zero-based, half-open).
- 5,700 pixels in that patch.
- Median intensity at 994.185342 nm: 1,360 (dark-current-corrected intensity).
- Median per-band spatial coefficient of variation across the 256 bands: 6.56%.
- A separate black-background patch had median 994 nm intensity 126.

A larger candidate patch (rows 370:410, columns 30:270) contained 9,600 pixels and had median 994 nm intensity 1,352. These are exploratory uniformity statistics, not proof that the patch is the SRS99 standard or a certified reflectance curve.

The paper's phrase "per line" has not yet been mapped unambiguously to ENVI rows versus columns. The exact standard mask, per-line aggregation axis, and any manufacturer certificate correction must be validated before reflectance calibration. Until then, all extracted spectra remain dark-current-corrected intensity.


## Exploratory 420 × 307 shape sensitivity (2 December 2026)

The paper-reported reframed SWIR shape is 420 × 306. The 20210401/14_G coordinate CSVs contain 15 points with second-column value 307; under the one-based candidate these become index 306, outside a 306-column frame. A separate local NumPy/SciPy re-evaluation of the same real cube tested an explicitly exploratory 420 × 307 candidate shape (not a publisher-reported dimension). Under that alternative, 14 base-1 crop offsets are in-bounds; the top 994.185342 nm contrast diagnostic is base 1, row offset 0, column offset 13, with zero frame-bound violations and the same worst-leaf contrast of 17.0378 intensity units. This is only a coordinate-bounds sensitivity result on one sample. It does not establish that the actual reframed width is 307 or validate the crop origin. Day 21 therefore tests both 420 × 306 and 420 × 307 hypotheses on an adjacent 19-DPI acquisition before any batch extraction.
