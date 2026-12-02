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

Manual header parsing and NumPy memory mapping verified:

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

The reconstructed JPG has PIL dimensions 420 × 320 (width × height), hence an array shape of 320 × 420. This is transposed relative to the ENVI cube's 420 × 320 row/column axes; a JPG overlay therefore requires swapped display axes. Do not change cube coordinates because of the JPG orientation.

## Unresolved registration decisions

- Both zero-based and one-based coordinate candidates remain within cube bounds; they differ by one pixel. MATLAB R2021a processing makes one-based indexing plausible, but this is not sufficient by itself to finalize the base.
- The paper reports a reframed SWIR shape of 420 × 306, while the stored header is 420 × 320 and the largest CSV column coordinate is 307. The crop origin/offset and exact frame convention must be resolved before batch extraction.
- The overlay is sample-level visual evidence, not proof of registration for all 1,175 SWIR images or VNIR/SWIR cross-modal registration.

The repository workflow Day 20 downloads the prior verified sample artifact (without re-downloading the 1.77 GB archive), runs the repository ENVI header inspector, generates both index-base overlays, and uploads JSON/PNG audit evidence. It deliberately does not set coordinate_base or coordinate_frame automatically.


## Reconstructed-JPG overlay validation

The Day 20 audit now emits a second overlay on the reconstructed JPG, in addition to the ENVI-cube overlay. The mapping is derived from the actual spatial dimensions: the ENVI cube is 420 rows × 320 columns, while the JPG is 420 pixels wide × 320 pixels high (array shape 320 × 420). Therefore a cube coordinate `(row, column)` is displayed on this transposed JPG at `(x=row, y=column)`. This is a display transform only; it does not change the coordinates used to index the ENVI cube.

Both zero-based and one-based candidates are retained in both overlays. The candidate masks follow the three visible leaf strips after the axis transform, supporting the cube row/column interpretation for this sample. The one-pixel index-base difference remains unresolved; visual overlap alone is not treated as proof of the correct base. The crop origin and the 420×306 versus 420×320 frame discrepancy also remain unresolved.

The Day 20 artifact now contains:
- `14G_header_report.json`
- `14G_roi_registration.json`
- `14G_roi_overlay.png` (ENVI cube)
- `14G_roi_jpg_overlay.png` (reconstructed JPG with dimension-derived axis mapping)


## Candidate spectra sensitivity extraction

The Day 20 workflow now invokes `scripts/audit_roi_base_sensitivity.py` on the extracted 14_G SWIR sample. It calls the repository's existing leaf-ROI extraction routine twice, once with candidate index base 0 and once with candidate index base 1, using the explicitly provisional `source_image`/zero-offset assumption. It writes a long-form CSV containing both candidates and a JSON report with per-leaf spectral correlations and absolute/relative band differences.

The workflow derives the sample's date folder (20210401) and DPI (20) from the verified configuration timetable. These are candidate acquisition metadata, not disease-outcome labels. The script deliberately leaves index base, coordinate frame and crop offsets unselected. Spectra remain dark-current-corrected intensity, not reflectance, because the white-reference file/ROI has not yet been validated.

The outputs are sensitivity evidence for one sample only. They must not be merged into the final pot-date cohort or used for model evaluation until coordinate registration is resolved.
