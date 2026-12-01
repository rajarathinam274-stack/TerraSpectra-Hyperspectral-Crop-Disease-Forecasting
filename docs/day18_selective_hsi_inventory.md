## Day 18 — Selective hyperspectral archive inventory

This milestone is deliberately limited to **one pinned SWIR ZIP archive**. The archive is downloaded on a manually triggered GitHub-hosted runner, matched against the current Dataverse dataset-version metadata, checked against its pinned byte size and MD5, and inventoried with Python's ZIP directory reader. The archive is deleted after inventory; no raw cube is stored in the repository or uploaded as a workflow artifact.

### Selected archive

- Dataset DOI: 10.57745/WVP0FJ
- Dataverse file ID: 398067
- File: 20210401.zip
- Directory label: Data/SWIR
- Size: 1,773,701,391 bytes (~1.77 GB)
- MD5: eceb22056ce83599add42305920c1500
- Date-to-DPI mapping: provisional; verify against the experiment timetable
- Purpose: structural inspection of archive member paths and file types only

### Run

Manually start **Day 18 selective HSI archive inventory** from GitHub Actions. It validates the inventory helper tests, downloads the selected file, verifies size and MD5, reads the ZIP directory, and uploads only:

- zip_inventory.json — paths, sizes, compressed sizes, CRC values and extension counts
- archive_download_manifest.json — pinned selection and download verification record

### Failure handling

- The Dataverse metadata request and the archive download are each retried up to four times with linear backoff.
- A partial download is resumed with an HTTP `Range` request; if the server ignores the range, the transfer restarts from byte 0.
- A stream that closes before the pinned byte size is reached fails the job instead of producing a short archive.
- Progress is logged every 256 MiB and after each retry, so a slow transfer is visible in the job log.
- Digests are computed over the completed file, so resumed downloads are still checked against the pinned size and MD5.
- A transfer that fails the integrity check is discarded and downloaded again, up to three times, before the job fails.
- A concurrency group keeps two dispatches from competing for the same bandwidth.

### Scientific and storage boundaries

- This is not HSI header validation, binary validation, ROI registration or spectral extraction.
- No image data is retained in the artifact.
- The selected archive is a final acquisition date candidate; date-to-DPI remains provisional.
- The approximate 610.8 GB total for all version-1 hyperspectral ZIP archives makes a selective, staged acquisition strategy necessary. Full dataset download is not planned for a hosted runner.
