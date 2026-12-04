# Map data licences

## Natural Earth (what 'alankar install maps' uses)

Natural Earth (naturalearthdata.com) is in the public domain:

> All versions of Natural Earth raster + vector map data found on this website are in the public domain. You may use
> the maps in any manner, including modifying the content and design, electronic dissemination, and offset printing.
> The primary authors, Tom Patterson and Nathaniel Vaughn Kelso, and all other contributors renounce all financial
> claim to the maps and invites you to use them for personal, educational, and commercial purposes.

(naturalearthdata.com/about/terms-of-use)

No permission is needed and credit is optional, so any program may use it, including ones that are sold. Alankar's
maps say "Made with Natural Earth" all the same, and the map data's `LICENCE.txt` (beside every program that uses it)
lists the files it was made from, their versions and their SHA-256:

| File                                  | Version | What                                          |
|---------------------------------------|---------|-----------------------------------------------|
| ne_10m_roads.zip                      | 5.0.0   | the world's major roads (1:10 million)        |
| ne_10m_populated_places_simple.zip    | 5.1.2   | 7,342 towns and cities                        |
| ne_50m_admin_0_countries.zip          | 5.1.1   | the countries' borders (1:50 million)         |
| ne_50m_land.zip                       | 4.1.0   | the land (1:50 million)                       |
| ne_50m_lakes.zip                      | 5.0.0   | the larger lakes (1:50 million)               |

Country borders are drawn as Natural Earth draws them; they are not a statement about any border.

## More detailed data

Other map data in the same form can take Natural Earth's place, and must be credited as its licence asks: its
`about.txt` holds the credit drawn on every map. OpenStreetMap data, for example, is under the Open Database Licence
(ODbL): a map made from it must say "© OpenStreetMap contributors", and a database made from it and shared must be
shared under the ODbL too. It may be used commercially.
