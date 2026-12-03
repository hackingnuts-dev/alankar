# A wing section from the NACA 2412 aerofoil (in Alankar)

`wing.alk` makes a 600 mm section of a tapered, swept-back aircraft wing:
- **At its root** (where it meets the body), its cross-section is the NACA 2412 aerofoil with a 200 mm chord.
- **At its tip**, it is the same aerofoil with a 120 mm chord, 40 mm further back.
- **Between them**, a loft goes smoothly from one outline to the other.

NACA 2412 is one of the most used aerofoils: a Cessna 172's wing is a NACA 2412. The four digits say how it is
drawn:
- **2**: a camber (curve) of 2% of the chord;
- **4**: highest 40% of the way back;
- **12**: a thickness of 12% of the chord.

    alankar run wing.alk

It shows the root outline and its area, the wing, its volume and surface area, and whether it is ready to print.
Then it saves `wing.step` (the exact shape, for CAD programs) and `wing.stl` (for a slicer).

The outline is drawn by the formula of NACA Report 460 (Jacobs, Ward and Pinkerton, 1933), with its original,
slightly open trailing edge. That is why the root is 200.032 mm long, not 200: the trailing edge is 0.5 mm thick, and
the upper surface ends a little behind the chord.

Checked: `tests/test_design.py` runs this program. It checks the outline against the NACA formula written
independently in the test:
- **The root's outline:** its area, length and thickness agree with the formula to a millionth. Every point of the
  saved wing's root end lies within 0.001 mm of the formula's curve.
- **The volume:** every section of this wing is the root's outline made smaller and moved back. So its volume is
  600 × the root's area × (1 + k + k²) / 3, where k = 0.6 is how much smaller the tip is. The program's volume
  agrees with that to a millionth, and so does the STEP file read back.
- **The STL file:** it is watertight, and its volume is within meshing tolerance.
