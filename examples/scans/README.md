# The healthcare pillar: scans

**Educational tool, not a medical device.** These programs are for learning how medical scans are read. What they
measure is for learning, never for diagnosis.

| Program | What it does |
| --- | --- |
| `scan_viewer.alk` | Milestone 2: opens a public sample DICOM study and describes it (slices, size in millimetres, the value in the middle, a distance across). It marks the middle, saves the middle slice with lung contrast to `middle_slice.png`, and opens the viewer |

    cd examples/scans
    alankar run scan_viewer.alk                          (the sample scan)
    alankar run scan_viewer.alk "C:/scans/my phantom"    (a folder of DICOM files of your own)

The window needs `alankar install games`. In the viewer:
- the mouse wheel (or Up and Down) moves through the slices;
- dragging with the right button changes the contrast, and 1 to 4 choose lung, bone, soft tissue or brain;
- two clicks measure a distance in millimetres;
- the value under the mouse is shown (for CT, in Hounsfield units);
- A opens the About box: where the scan comes from, its licence and how to cite it;
- Escape closes it.

## The sample scan

The sample is the TAM-ARa phantom's supine CT: a scan of a model of a body made for testing scanners, not of a
person. It has 193 slices of 512 by 512 pixels.
- **Source:** Zenodo record 18927128.
- **Licence:** Creative Commons Attribution 4.0.
- **Size:** 40.5 MiB.

It isn't in the repository. The first time a program asks for `the sample scan`, it says how big the download is and
under which licence, and asks first. Then it downloads it, checks its MD5 and SHA-256, and keeps it in
`~/.alankar/cache/TAM-ARa-CT-Supine`, with a NOTICE.txt that gives the licence and citation. After that it works
offline. `alankar install --sample` fetches it on purpose.

Cite it as:

> Bakhtiari Moghaddam. (2026). DICOM Dataset of the TAM-ARa Dynamic Anthropomorphic Phantom: CT and CBCT
> Acquisitions in Supine and Upright Positions [Dataset]. Zenodo. https://doi.org/10.5281/zenodo.18927128

More is in `docs/healthcare-licences.md`.

## What Alankar reads

DICOM series whose pixels are uncompressed and little endian, with the value representation written out or not.
That is how most CT and MR scans and samples are stored. Each slice must be greyscale, 8 or 16 bits.
- A compressed series (JPEG, JPEG 2000, RLE) is refused with a message that says so.
- Values are rescaled into the scan's units: Hounsfield units for CT.
- Slices are put in order by their position along the scan.
- `a made up scan of 40 slices` makes a test object to learn with, without any data.
