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
