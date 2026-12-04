# Maps and places

The maps and location pillar: places with their latitude and longitude, distances over the globe, routes by road,
GPX and GeoJSON files, and maps in a window or saved as pictures. It is built for Windows, and none of it uses the
network.

```
home is a place "Home" at latitude 51.5 and longitude minus 0.12      a place: latitude, longitude, height, name
paris is the place "Paris"                       a town or city in the map data (the biggest of that name)
portland is the place "Portland, United States of America"           ("Portland, US" too: a country chooses)
show the distance from home to paris             kilometres over the globe (WGS-84, Vincenty's formula)
show the distance from home to paris in miles
trip is the route from home to paris             by road: start, end, kilometres, description, points
show trip's description                          "about 460 km by major roads"
stops is the places in "walk.gpx"                waypoints from a GPX or GeoJSON file (or every point, if it has none)
walk is the route in "walk.gpx"                  its track (or route, or line), with its length along it
save trip to "trip.gpx"                          GPX, GeoJSON (.geojson) or a picture of the map (.png)
show trip in a window                            a map: drag to move, the wheel to come closer, R for all of it
```

`save` and `show ... in a window` take a place, a list of places (`a list of home, paris`) or a route. The map is
drawn over land, lakes and country borders, with a scale, and the map data's credit in the corner.

## The map data

Places given by latitude and longitude, distances, GPX and GeoJSON files, and maps of them need nothing installed.
Finding a town by name and finding a route by road need the map data:

```
alankar install maps
```

It says what it downloads, how big it is (about 11 MB) and its licence, and asks first. The files are Natural Earth's
(public domain: [licences](maps-licences.md)), pinned by their SHA-256 in `alankar/toolchain/maps.toml`, and kept in
`~/.alankar`, never in a program's folder or in Alankar's repository. From them it makes the map data (about 10 MB):
7,342 towns and cities, the world's major roads joined into a network, and the outlines of land, lakes and borders.
A program that needs it is built with a copy beside it, `map-data` (a hard link where the disk allows).

## Routes are approximate

The roads are Natural Earth's major roads (1:10 million scale): highways and main roads between towns, not streets.
A route follows them from the road nearest the start to the road nearest the end, by the shortest way, so its length
is roughly what a drive is, and every route's description says so: "about 1,350 km by major roads". Show the
description, not the kilometres alone. Ferries are left out. When no road joins two places (an island, or the sea
between them) the route fails and says how far apart they are; `try to ...; if that fails:` handles it.

The map data says what its roads are, and how to credit it, in its `about.txt`. More detailed data in the same form
(an OpenStreetMap extract of your own region, say, credited as its licence asks) can take its place later, and the
same programs will say "about 12 km by streets" with no change to them.

## Privacy

Nothing in this pillar uses the network: places are found, routes worked out and maps drawn on the computer, from the
files next to the program. No place, route or location is sent anywhere. A program that wants to send someone's
location somewhere must ask them first, and say where it goes.
