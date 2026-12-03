# A shelf bracket to 3D print (in Alankar)

`bracket.alk` makes an L-shaped shelf bracket and saves it ready to print:

- a 60 by 40 mm base for the shelf to rest on, and a 60 by 40 mm plate to screw to the wall, both 5 mm thick;
- a curved brace in each corner, so the angle holds without a sharp inside corner;
- two 5 mm screw holes through each;
- the upright corners rounded by 2 mm.

It checks the bracket is ready to print, then saves it three ways:

    alankar run bracket.alk

- `bracket.stl` goes into any slicer (PrusaSlicer, Cura, Bambu Studio, ...).
- `bracket.3mf` is the newer printing format, in millimetres.
- `bracket.step` is the exact shape, for a CAD program (FreeCAD, Fusion, SolidWorks, ...).

Print it lying on its back, with the wall plate flat on the bed and the braces standing up. Then no part hangs over
empty space.

To look at it from every side first, change `show bracket` to `show bracket in a window` (this needs
`alankar install games` as well as `alankar install design`).

Checked: `tests/test_design.py` runs this program.
- The bracket's volume is the one worked out by hand, to 10 digits: the plates, less their rounded corners, plus
  the braces, less the holes.
- Python reads the STL and 3MF files back itself. In both, every edge is shared by exactly two triangles, once each
  way round, so the surface is closed and faces outward.
- No triangle has zero area.
- The size is exactly 60 by 40 by 40 mm.
- The volume is within the meshing tolerance of the exact one.
- Reading the STEP file back gives the exact volume again.
