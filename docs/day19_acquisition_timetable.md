# Day 19 — Calendar-date and DPI reconciliation

## Finding

The candidate inoculation date is now verified as **12 March 2021 (20210312 = 0 DPI)** by cross-checking the dataset paper's experimental timetable and folder-tree figure against the DPI headers in the actual version-1 annotation tables.

Sources:
- Latchoumane et al. (2025), *Data in Brief* 59, 111404, DOI: https://doi.org/10.1016/j.dib.2025.111404
- Full open-access paper: https://pmc.ncbi.nlm.nih.gov/articles/PMC11919375/
- Dataset DOI: https://doi.org/10.57745/WVP0FJ

The paper's Figure 1 identifies the 20210312 folder, and Figure 5 marks inoculation at 0 DPI. The VNIR/SWIR annotation tables explicitly list the 18 acquisition DPI values. Calendar subtraction from 2021-03-12 reproduces those values exactly for the 18 acquired dates.

## Verified acquisition mapping

| Folder date | Calendar date | DPI |
|---|---|---:|
| 20210311 | 2021-03-11 | -1 |
| 20210312 | 2021-03-12 | 0 |
| 20210316 | 2021-03-16 | 4 |
| 20210317 | 2021-03-17 | 5 |
| 20210318 | 2021-03-18 | 6 |
| 20210319 | 2021-03-19 | 7 |
| 20210320 | 2021-03-20 | 8 |
| 20210322 | 2021-03-22 | 10 |
| 20210323 | 2021-03-23 | 11 |
| 20210324 | 2021-03-24 | 12 |
| 20210325 | 2021-03-25 | 13 |
| 20210326 | 2021-03-26 | 14 |
| 20210327 | 2021-03-27 | 15 |
| 20210328 | 2021-03-28 | 16 |
| 20210329 | 2021-03-29 | 17 |
| 20210330 | 2021-03-30 | 18 |
| 20210331 | 2021-03-31 | 19 |
| 20210401 | 2021-04-01 | 20 |

No HSI acquisition dates:
- 20210313, 20210314, 20210315 = 1, 2, 3 DPI (bagging period)
- 20210321 = 9 DPI (technical problem)

The version-1 Dataverse file inventory contains the corresponding acquisition archives. The VNIR 20210401 acquisition is split across two ZIP parts; the SWIR 20210401 archive is file ID 398067.

## Selected sample identity cross-check

The configured reconnaissance sample is 20210401/14_G. The actual Data_description.csv records three leaves for pot 14, side G, genotype EPO_68, treatment assignment Infected, confidence level 1. The SWIR acquisition count table records three leaves for pot 14, side G at 20 DPI, consistent with the three leaf-coordinate CSV members listed in the verified archive inventory.

This is a cross-check of the static treatment/identity metadata and acquisition count, not independent evidence of date-specific disease status or cross-modal pixel registration.

## Scientific boundaries

- The calendar-to-DPI mapping is verified; it does not create per-leaf future symptom labels.
- Treatment remains the experimental inoculation assignment.
- The confidence level is a static confidence annotation derived from visual symptom evaluation; it is not a complete date-specific longitudinal outcome table.
- Day 20 is the paper's symptom-assessment endpoint. A forecasting experiment still requires a defensible prediction origin and future outcome labels linked to stable biological identities.

## Archive-to-table count reconciliation

The Day 18/19 GitHub workflow now downloads and checksum-verifies the three annotation CSVs, inventories the selected SWIR archive, then compares the number of leaf-coordinate CSV members in every pot-side folder with the source SWIR count table for the verified DPI. The result is written to data/hsi_inventory/sample_count_reconciliation.json. A successful count reconciliation is a file-count/metadata consistency check only; it does not inspect the coordinate values or prove that pixels are registered to the correct leaf.
