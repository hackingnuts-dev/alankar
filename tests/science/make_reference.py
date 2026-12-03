"""Makes iss_passes_skyfield.txt: the ISS's passes over two places in the week after its elements (iss.tle), as
Skyfield (an independent astronomy library, https://rhodesmill.org/skyfield/) predicts them. tests/test_science.py
checks Alankar's predictions against this file, so the tests don't need Skyfield.

    python tests/science/make_reference.py      (needs: pip install skyfield; downloads de421.bsp the first time)

A pass counts as visible if, at some moment of it (looked at every 10 seconds), the station is in sunlight while
the Sun is more than 6 degrees below the horizon at the place.
"""

from pathlib import Path

from skyfield.api import EarthSatellite, load, wgs84

HERE = Path(__file__).parent
PLACES = {"greenwich": (51.4769, -0.0005, 46.0), "sydney": (-33.8688, 151.2093, 0.0)}
START, END, ABOVE = (2026, 12, 2, 20), (2026, 12, 9, 20), 10.0


def stamp(t) -> str:
    year, month, day, hour, minute, second = t.utc
    return f"{int(year)}-{int(month):02}-{int(day):02}T{int(hour):02}:{int(minute):02}:{second:06.3f}"


def main() -> None:
    ts = load.timescale(builtin=True)
    eph = load("de421.bsp")
    name, one, two = (HERE / "iss.tle").read_text().splitlines()[:3]
    satellite = EarthSatellite(one, two, name.strip(), ts)
    lines = [f"# Made by make_reference.py with Skyfield: passes above {ABOVE:g} degrees, UTC.",
             "# place rises rise_azimuth highest elevation azimuth sets set_azimuth visible"]
    for place, (lat, lon, height) in PLACES.items():
        here = wgs84.latlon(lat, lon, elevation_m=height)
        times, events = satellite.find_events(here, ts.utc(*START), ts.utc(*END), altitude_degrees=ABOVE)
        found = []
        for t, event in zip(times, events):
            altitude, azimuth, _ = (satellite - here).at(t).altaz()
            found.append((event, t, altitude.degrees, azimuth.degrees))
        while found and found[0][0] != 0:  # (a pass already under way at the start isn't one that rises in it)
            found.pop(0)
        for i in range(0, len(found) - 2, 3):
            (_, rise, _, rise_az), (_, top, elevation, top_az), (_, sets, _, set_az) = found[i:i + 3]
            seen = False
            for k in range(int((sets.tt - rise.tt) * 86400 / 10) + 1):
                t = ts.tt_jd(rise.tt + k * 10 / 86400)
                sun = (eph["earth"] + here).at(t).observe(eph["sun"]).apparent().altaz()[0].degrees
                if sun < -6 and satellite.at(t).is_sunlit(eph):
                    seen = True
                    break
            lines.append(f"{place} {stamp(rise)} {rise_az:.3f} {stamp(top)} {elevation:.4f} {top_az:.3f} "
                         f"{stamp(sets)} {set_az:.3f} {'yes' if seen else 'no'}")
    (HERE / "iss_passes_skyfield.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
