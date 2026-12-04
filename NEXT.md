# Where the healthcare pillar stopped (branch wip-healthcare)

This branch is unfinished work and has not been fully tested. Don't merge it into master as it is.

## Part 1: heart signals (ECG). Written, and its own tests pass

- **Reading and beats:** `alankar/bridges/healthcare/healthcare_bridge.c` reads WFDB (formats 212, 16, 61, 80, with `.atr` marks) and EDF files. It finds beats (Pan–Tompkins), measures the heart rate, and marks irregular beats (early, after a long pause, an unusual shape, wide).
  - On MIT-BIH record 100: 2,273 of 2,273 beats found, 0 extra.
  - On record 119: all 1,987 beats found; all 444 ventricular beats flagged; 6 normal beats wrongly flagged.
- **Windows and pictures:** `healthcare_view.c` draws `show ecg in a window` (a live monitor) and `save ecg to "trace.png"`. Every program shows "Educational tool, not a medical device" when it starts, and so does every window and picture.
- **Language:** reader, checker and translator in `alankar/{reader,checker,translator}/healthcare.py`, with hooks in checker.py, translator.py and compiler.py.
- **Build fix:** AI and design detection now ignore the healthcare `save` and `show ... in a window` sentences. Before this, the build copied the LibTorch and OpenCASCADE DLLs into heart programs.
- **Data and licences:**
  - `examples/heart/mitdb/` holds MIT-BIH records 100 and 119 with their ODC-By licence, NOTICE.txt (with the citations) and pinned SHA256SUMS. Its `.gitattributes` keeps the files byte-exact.
  - When a program reads data from a folder with a NOTICE.txt, the build copies that notice and the folder's licence into `data-notices/` beside the program.
  - `docs/healthcare-licences.md` records the licence and citations.
- **Milestone 1:** `examples/heart/ecg_viewer.alk`, with a README. Run it from `examples/heart`.
- **Editor, rulebook, doctor, packaging:** the AI rulebook has a Healthcare entry (educational only, never diagnose). Also updated: the "viewing" pattern text, the editor grammar (regenerated), a doctor check, OWN_FILES and pyproject package data.
- **Benchmark:**
  - `bench/healthcare.alk`, `bench/healthcare.cpp`, `alankar/tools/bench_healthcare.py`, the `alankar bench --healthcare` flag, a bench README section and 2 test_bench tests.
  - Result: 0.97× C++, and both programs find the same beats.
- **Tests:** `tests/test_healthcare.py` (14 tests) passed.
- **Full suite (`pytest -q -x`):** it stopped at its first failure, after 879 passed and 8 skipped.
  - The failure was `tests/test_games.py::test_coin_run_plays_at_a_steady_60_frames_a_second`: 57.46 fps against a floor of 58.
  - It's a timing test, and C files were being compiled at the same time, so the load probably caused it. That isn't confirmed.
  - Because of `-x`, the rest of the suite didn't run. Run the whole suite again, alone, before merging.

## Part 2: scans (DICOM). Started, not wired in, not tested

New C files. They compile, but nothing calls them yet:
- `healthcare_scan.h` and `healthcare_scan.c` read a DICOM series:
  - explicit or implicit VR little endian; compressed and big-endian files are refused with a clear message;
  - slices sorted by position, with rescale to HU;
  - contrast presets (lung, bone, soft tissue, brain) and `with contrast from A to B`;
  - the value at a point, distance in mm, and marks;
  - a made-up phantom scan.
- `healthcare_scan_view.c`: the viewer (slices, contrast drag and presets, measuring, marks, and an About box that shows the NOTICE.txt and citation) and `save slice N of scan to "x.png"`.
- `healthcare_sample.c` provides `the sample scan`. On first use it:
  - asks before downloading, showing the size and licence;
  - downloads the TAM-ARa phantom CT (40.5 MiB, CC BY 4.0, Zenodo 18927128);
  - checks the MD5 and the pinned SHA-256;
  - unpacks with Windows' tar into `ALANKAR_HOME/cache`, adds a NOTICE.txt with the citation, and works offline after that.
- `alankar/toolchain/healthcare.toml` pins the sample's URL, size, MD5, SHA-256, licence and citation.

## What's left

1. **Wire in the scan files:**
   - pillar.py: a SCAN record kind (fields slices, rows, columns, width, height, depth, modality, description, low, high, pixels), a scan-mark kind, and the operations. The symbols are `alk_hc_scan_load`, `_made_up`, `_contrast`, `_range`, `_value`, `_distance`, `_mark`, `_marks`, `alk_hc_save_slice`, `alk_hc_view_scan` and `alk_hc_sample_scan`.
   - Reader sentences: `a scan from "folder"`, `a made up scan of 40 slices`, `scan with lung contrast`, `scan with contrast from minus 160 to 240`, `the value at X, Y on slice N of scan`, `the distance from X, Y to X, Y on scan`, `mark X, Y on slice N of scan as "label"`, `the marks on scan`, `save slice N of scan to "x.png"`, `the sample scan`.
   - Checker and translator dispatch, as for heart signals.
   - `__init__.py`: compile the new files. Link urlmon.lib and bcrypt.lib for the sample, and raylib for the view.
2. **`alankar install --sample`:** make `what` optional, and fetch the sample in Python into the same cache layout, with the same NOTICE text. Add a test that the C constants match healthcare.toml.
3. **Milestone 2:** an `examples/heart/scan_viewer.alk` (or `examples/scans/`) that uses `the sample scan`, with a README.
4. **Tests:** `tests/test_healthcare_scans.py`, using DICOM files written by Python. Cover:
   - explicit and implicit VR, sorting, rescale, a sequence of undefined length;
   - refusing compressed files, and MONOCHROME1;
   - contrast, value, distance and marks;
   - the window, the PNG, and the About box (`ALANKAR_SCAN_ABOUT=1`);
   - the sample refused when the answer is "no", with ALANKAR_HOME set to a temporary folder.

   Tests must never download.
5. **Encrypted patient records by default (security pillar):** planned in `database_bridge.c`, but nothing is written yet.
   - The file store seals each line with libsodium. A header holds the salt and a check value. The key is derived with Argon2id from ALANKAR_RECORDS_PASSWORD or from a hidden prompt.
   - Sealing is on by default in healthcare programs.
   - `keep what is remembered, unencrypted` turns it off, with a warning.
   - SQLite and PostgreSQL are refused for sealed records.
6. **Docs and the rest:** add the phantom (CC BY 4.0 and its citation) to docs/healthcare-licences.md. Update the rulebook, grammar and doctor for scans, add scan kinds to the benchmark (DICOM generated by the harness), then run the full suite alone, merge, and push.
