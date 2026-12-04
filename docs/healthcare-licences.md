# The healthcare pillar: the data it is shown with, and the terms that come with it

**Everything in the healthcare pillar is for learning and prototypes, never diagnosis.** Every program that uses it
shows "Educational tool, not a medical device" when it starts, and in each window and picture it makes. Alankar is
not a medical device, and nothing it finds in a heart signal or a scan is a diagnosis.

Reading heart signals, finding beats and the heart rate, and marking beats that look irregular use only Alankar's own
code (`alankar/bridges/healthcare`). No outside library is needed except raylib, the games pillar's, to draw.

Only public sample data is used. Before each dataset was downloaded its licence was read, and the person in charge
of the project agreed to it. No scan of a child is used.

## MIT-BIH Arrhythmia Database, records 100 and 119: the heart signals

- **What:** records 100 and 119 of the MIT-BIH Arrhythmia Database, version 1.0.0, from
  <https://physionet.org/files/mitdb/1.0.0/>. Each is half an hour of two leads (MLII and V5 for 100, MLII and V1
  for 119), 360 samples a second, with the beats marked by two cardiologists (the `.atr` file). They are in the
  repository, unchanged, in `examples/heart/mitdb/` (3.9 MB in all). Record 100 is a mostly regular rhythm with a few
  early beats; record 119 has frequent early, wide beats (ventricular).
- **Read on:** 3 December 2026 (UTC).
- **By:** George B. Moody and Roger G. Mark, the Beth Israel Hospital and MIT; published by PhysioNet.
- **Licence:** the Open Data Commons Attribution License v1.0 (ODC-By 1.0), as PhysioNet's page for the database
  gives it (<https://physionet.org/content/mitdb/view-license/1.0.0/>). It allows the data to be used, shared and
  changed, also in work that is sold, as long as it is attributed and the licence's notice is kept. The full text
  is `examples/heart/mitdb/LICENSE-ODC-By-1.0.txt`.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `100.atr` | 4,558 | `8d8a5349fb16638ebbf649f1779d12e96d91b736b2aafe59db43719ae583d471` |
| `100.dat` | 1,950,000 | `b2ea3c250e56e48f4b7b90697832b8ecd1afa1e0bb31f2dcfea4ed6e1075a639` |
| `100.hea` | 143 | `60ebc904c7bf3e04d142638d3fd5c903e8dc9f10f1ea3264e07926aa089ee75e` |
| `119.atr` | 4,812 | `fd919c8ea20eed4a22fb37984977f30ce48d382eefd2d90934bf947a88e0fd7b` |
| `119.dat` | 1,950,000 | `02a286a28e69b441568add915f16a2856b22bab893bf8729ee9654411ed3a5aa` |
| `119.hea` | 158 | `658f01382d7280a06e2f4c06363569d477394a6898c69ee788bb383f6092df63` |

They match PhysioNet's own `SHA256SUMS.txt`, and are pinned in `examples/heart/mitdb/SHA256SUMS`, which a test
checks. Git keeps the folder byte for byte (its `.gitattributes`).

### What this means for Alankar

| ODC-By 1.0 asks | What Alankar does |
|---|---|
| Keep the licence's notice with the data, and attribute it (§4.2, §4.3) | `examples/heart/mitdb/NOTICE.txt` gives the notice ODC-By suggests, the source and the citations below, beside `LICENSE-ODC-By-1.0.txt` |
| The same with work made from it that is shared (§4.3) | A program that reads heart signals from a folder with a `NOTICE.txt` (named in the program, or in the program's own folder) is built with `data-notices/FOLDER/` beside it: the notice and the licence |
| Don't suggest the licensor endorses you (§4.5 does not grant this) | The notice says only where the data comes from |

### Citations, as PhysioNet asks

> Moody, G., & Mark, R. (2005). MIT-BIH Arrhythmia Database (version 1.0.0). *PhysioNet*. RRID:SCR_007345.
> https://doi.org/10.13026/C2F305

PhysioNet also asks for the original publication:

> Moody GB, Mark RG. The impact of the MIT-BIH Arrhythmia Database. IEEE Eng in Med and Biol 20(3):45-50 (May-June
> 2001). (PMID: 11446209)

and for its own standard citation:

> Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T.
> (2026). PhysioNet as a global platform for biomedical research. Nature Health.
> https://doi.org/10.1038/s44360-026-00096-z

### How well the beats are found in them

The beats Alankar finds were compared with the cardiologists' marks (a beat counts as found within 150
milliseconds of one; the first and last half second of each recording are left out, where a beat may be cut off):

| Record | Marked | Found | Missed | Extra | Not-normal beats called irregular | Normal beats called irregular |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 100 | 2,273 | 2,273 | 0 | 0 | 34 of 34 (33 early atrial, 1 ventricular) | 0 of 2,237 |
| 119 | 1,987 | 1,988 | 0 | 0 | 444 of 444 (ventricular) | 6 of 1,543 |

(119's one beat more than its marks is found a tenth of a second before the recording ends, after the last mark.)
These are two records out of 48, chosen as examples: the numbers say the code works as meant on them, not how well
it would do on anyone's heart.

## The TAM-ARa phantom's CT: the sample scan

- **What:** `TAM-ARa-CT-Supine.zip` from Zenodo record [18927128](https://zenodo.org/records/18927128), DOI
  10.5281/zenodo.18927128.
  - It is the supine CT of the TAM-ARa dynamic anthropomorphic phantom: a model of a body made for testing scanners
    (a phantom), **not a person**.
  - It has 193 uncompressed DICOM slices of 512 by 512 pixels, 0.98 millimetres across and 3 millimetres apart.
- **Read on:** 3 December 2026 (UTC).
- **Why this one:** the instructions asked for the first of these that exists:
  1. a phantom scan;
  2. a small synthetic study;
  3. a small de-identified adult sample.

  It also had to have a clear licence that allows redistribution, be under 50 MB, and be downloadable on its own
  without a special tool.

  This is a phantom with a CC BY 4.0 licence, 40.5 MiB, downloadable over HTTPS. It was approved before it was
  downloaded. Scans of children (an earlier candidate) were turned down.
- **By:** Bakhtiari Moghaddam. The related paper is DOI 10.1088/1361-6560/ae54f8.
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0),
  <https://creativecommons.org/licenses/by/4.0/>. Zenodo's licence field for the record says so. It allows the data
  to be copied, shared and adapted for any purpose, including commercially, as long as it is credited, the licence
  is linked, and changes are indicated.

| File | Bytes | MD5 (Zenodo's) | SHA-256 (pinned) |
| --- | ---: | --- | --- |
| `TAM-ARa-CT-Supine.zip` | 42,462,485 | `f35aa1b22fbe8bf6601f79a416079ba0` | `c3716effb84b619c68c4ef75f935c02887dbb726ee07c1755712aa7483173d54` |

The values are pinned in `alankar/toolchain/healthcare.toml` and in `alankar/bridges/healthcare/healthcare_sample.c`,
and a test checks that they agree.

### Where it is kept, and how it is fetched

- **Not in the repository.** It is fetched on purpose with `alankar install --sample`, or the first time a program
  says `the sample scan`. Before downloading, that program says how big it is and under which licence, and asks.
- **Checked before use.** The archive is used only if its size, its MD5 and its SHA-256 all match. Otherwise it is
  deleted, unused.
- **Kept in the cache.** It is unpacked into `ALANKAR_HOME/cache/TAM-ARa-CT-Supine` (`~/.alankar/cache`), and after
  that it works offline.
- **The tests never download it.** They write their own DICOM files, and they check that a program told "no" leaves
  nothing behind.

### What this means for Alankar

| CC BY 4.0 asks | What Alankar does |
|---|---|
| Credit the creator, and give the citation | The folder's `NOTICE.txt` names the dataset, its record, its creator and the citation below. The viewer's About box (press A) shows that notice. |
| Link to the licence | `NOTICE.txt`, this page and the viewer's About box link to <https://creativecommons.org/licenses/by/4.0/> |
| Say if it was changed | It is used unchanged. `NOTICE.txt` says so. |
| Don't suggest endorsement | The notice says only where the scan comes from |

### Citation

> Bakhtiari Moghaddam. (2026). DICOM Dataset of the TAM-ARa Dynamic Anthropomorphic Phantom: CT and CBCT
> Acquisitions in Supine and Upright Positions [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.18927128

## Tests

The tests use no recording of a person beyond the two MIT-BIH records. For heart signals they write their own WFDB
and EDF files, and use `a made up heart signal of ... beats a minute`, which Alankar draws from P, Q, R, S and T
waves with noise. For scans they write their own DICOM files, and use `a made up scan of ... slices`, a test object
of water, air and four rods. They never download the sample scan.
