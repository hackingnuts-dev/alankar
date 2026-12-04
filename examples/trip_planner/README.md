# Trip planner

The maps and location pillar's milestone. Give it two towns or cities: it shows how far apart they are as the crow
flies, how far by road, and the route on a map.

```
alankar install maps                    once: the map data (Natural Earth, public domain, about 11 MB; it asks first)
alankar build trip_planner.alk
trip_planner Delhi Mumbai               the route in a window: drag to move, the wheel to come closer, Esc to close
trip_planner Paris Berlin trip.png      the map saved as a picture instead
trip_planner "Portland, United States of America" Seattle      a country (or its two-letter code) chooses between towns
```

```
From Delhi to Mumbai:
  as the crow flies: 1158 km (719 miles)
  by road: about 1,350 km by major roads
  that is 16% further than a straight line
The map is saved in trip.png.
```

The roads are Natural Earth's major roads, not streets, so the distance by road is approximate, and it always says
so ("about 1,350 km by major roads"). Towns with no road between them in the map data (London and Paris: the sea is
between them) are said to be so, with the distance over the globe.

Everything is worked out on the computer, from the map data next to the program: nothing is sent over the network,
and no place is sent anywhere.
