# When will the space station pass over? (in Alankar)

`passes.alk` predicts every pass of the International Space Station over the Royal Observatory, Greenwich, in the
week after its elements were published (2 to 9 December 2026), at least 10 degrees up: when it rises, when it is
highest and how high, when it sets, and from which direction to which. Then it lists the passes that can be seen
from Sydney: the station in sunlight while the sky there is dark (none can be seen from Greenwich that week: they
are all in daylight).

    alankar run passes.alk

`iss.tle` holds the station's elements, as Celestrak publishes them (fetched on 2 December 2026):

    https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=tle

Elements get less accurate as they age (by a few kilometres a day for the station), so for passes in a later week,
fetch new ones into `iss.tle` and change the dates in the program. Times are in UTC.

How it works: Alankar follows the orbit with SGP4 (David Vallado's reference code, the model the elements are
made for), turns the Earth under it, and looks from the place on the WGS-84 ellipsoid every minute, finding each
rise, highest point and set to a millisecond.

Checked against published data: `tests/test_science.py` runs this program, and the same predictions for Greenwich
and Sydney match Skyfield's (an independent astronomy library) pass for pass, every time within a second, every
highest elevation within a hundredth of a degree, and every "visible" the same; its SGP4 matches all 588 of
Vallado's published verification positions within a centimetre.
