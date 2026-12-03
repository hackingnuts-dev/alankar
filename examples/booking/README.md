# Booking: a web app written entirely in Alankar

Three rooms (Garden, Harbour and Loft), booked a night at a time. Everything is Alankar:

- `booking.alk`: the website. It keeps its bookings with `keep what is remembered`, so they last after it
  stops. It books (`POST /book`, refusing a taken room, a room that isn't there, a missing name or a night that
  isn't year-month-day), cancels (`POST /cancel`), and answers `/list` (text, a line per booking), `/bookings`
  (JSON) and `/all` (the page `all.html`, filled in with every value made safe to show).
- `booking_page.alk`: the page people use. It is a window program built for the web, so it runs in the
  browser as WebAssembly. It lists the bookings, sends new ones with `send booking to the page at "/book"`, and
  cancels the one chosen.
- `all.html`: the page `/all` answers with, filled in by the website.

To try it:

    alankar build for web booking_page.alk     (makes booking_page_web/, which the website serves)
    alankar run booking.alk                    (then open http://localhost:8000)

The website listens only on this computer. Its bookings are kept in `booking.data` beside the program,
one per line. To keep them in SQLite or PostgreSQL instead, set `ALANKAR_DATABASE` (for example
`sqlite:bookings.db`); the program doesn't change.

`tests/test_booking.py` runs the website for real and uses the page in Node. `alankar bench --web` times the
website against the same website written in C++ (`bench/booking.cpp`).
