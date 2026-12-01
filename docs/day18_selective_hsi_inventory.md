## Day 18–19 — Selective SWIR archive reconnaissance

The Day 18 workflow downloads one pinned SWIR ZIP archive, validates the Dataverse file record, exact byte size and publisher MD5, and inventories its ZIP members. Day 19 extends the same verified download: while the archive is still in temporary storage, it extracts one explicitly allow-listed pot-side folder for real header, binary, reconstructed-image and leaf-coordinate inspection.

### Verified archive

- Dataset DOI: 10.57745/WVP0FJ
- Dataverse file ID: 398067
- File: 20210401.zip
- Directory label: Data/SWIR
- Size: 1,773,701,391 bytes
- MD5: eceb22056ce83599add42305920c1500
- SHA-256 observed in the successful 1 December 2026 run: 5688cf1fb4300ba2b24fe933b93e6ac9de6a917accdbee00d7772227b798ec0d
- Date-to-DPI mapping: provisional; do not treat folder date as a verified biological timestamp

### Selected sample

- ZIP member directory: 20210401/14_G
- Expected members: 14_G.hdr, 14_G.hyspex, 14_G.jpg, and all matching 14_G_leafN.csv coordinate files
- Maximum extracted size: 150,000,000 bytes
- The extractor allows only these exact file classes from the exact configured directory, rejects unsafe paths and symlinks, checks extracted byte counts and records SHA-256 per member.
- The complete 1.77 GB archive is deleted after inventory and sample extraction. The workflow uploads the JSON inventory and selected sample as separate 30-day artifacts; no data are committed to Git.

### Run and outputs

Workflow: .github/workflows/day18-selective-hsi-inventory.yml

- terraspectra-swir-archive-inventory: ZIP member list and archive verification manifest
- terraspectra-swir-sample-14G: one header, one binary, one reconstructed JPG and leaf-coordinate CSV files, plus extraction manifest

### Scientific boundaries

The successful archive download and checksum establish archive-byte integrity, not ENVI semantic validity. The sample extraction is not yet proof of coordinate base/frame, ROI-to-image registration, calibrated reflectance, disease labels, spectra or model performance. The 20210401 folder-to-DPI mapping remains provisional until the experimental timetable is verified. Inspect the header, binary and coordinates together before extraction of any larger cohort.
