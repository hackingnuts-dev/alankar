# Board description files

Each `.toml` file here describes one board: which pins it has, what each pin can do, and which features it has.
Alankar reads these files to:

- turn names that mean the same on every board ("the built-in light", "analogue input 1") into that board's own pins;
- refuse, in plain English, what a board can't do ("The Arduino Uno has no Wi-Fi.", "Pin 13 of the Arduino Uno
  can't be dimmed. Only pins 3, 5, 6, 9, 10 and 11 can");
- wire up a simulated board for Wokwi (`alankar simulate`, or "Alankar: Watch on a Simulated Board" in VS Code).

The file's name is the board's key: `alankar build for KEY program.alk`, `alankar simulate program.alk --board KEY`.

To add a board, copy the closest file, change it, and put it here or in a folder named in the `ALANKAR_BOARDS`
environment variable (several folders, separated by `;` on Windows). A file there with the same name as one here
replaces it.

| Section | Key | Meaning |
|---|---|---|
| (top) | `name`, `fqbn`, `firmware` | the board's name; arduino-cli's name for it; the program file it takes (`hex`, `bin`, `uf2`) |
| | `index_url` | (optional) where arduino-cli finds the board's tools, when they don't come from Arduino itself (`alankar doctor` uses it) |
| `[pins]` | `digital` | pins that can be turned on and off, such as `"0-13, 14-19"` |
| | `built_in_light` | the pin of the light on the board |
| | `analogue_inputs` | the pins of analogue input 1, 2, 3 and so on, in order |
| | `dimmable` | the pins with PWM, or `"all outputs"` |
| | `analogue_outputs` | pins that can be given a voltage (a DAC); `[]` if none |
| | `input_only` | pins that can only be read |
| | `reserved` | pins used by something else, with what: `{ 0 = "the serial connection (RX)" }` |
| `[power]` | `volts`, `analogue_bits` | the voltage at the pins; readings go from 0 to 2 to the power of this, less 1 |
| | `deep_sleep` | how it sleeps: `deep sleep` (starts again from the top), `power down`, or `light` |
| `[buses]` | `i2c`, `spi`, `serial_speed` | the I2C and SPI pins; the serial speed |
| `[radios]` | `wifi`, `bluetooth` | `true` or `false` |
| `[large]` | `when`, `option`, `flash` | (optional) features that need a bigger program area, and arduino-cli's option for it |
| `[memory]` | `ram`, `flash` | bytes, for the memory report after a build |
| `[simulator]` | `part`, `power`, `ground`, ... | the Wokwi part, and the names it gives the pins (`pin_names`, `pin_prefix`) |

Wi-Fi works in the simulator (the network is called `Wokwi-GUEST`). Bluetooth and the ESP32's voltage output (DAC)
are not simulated, so they are built and checked but untested on a board.

## Staying up for a long time

The plan asks for a sensor program that runs for 24 hours without stopping. The free simulator plan can't run that
long, so there are two tests in `tests/test_board.py`:

- `test_100000_readings_in_one_short_simulation` (with `ALANKAR_SIMULATE=1`): `tests/hardware/soak.alk` takes the
  thermometer's reading 100,000 times as fast as a simulated Pico can, checking every reading and, with
  `the free memory`, that the program's memory use doesn't grow. The simulated Pico runs about 6 times slower than a
  real one, so it uses about 2.8 of the plan's minutes. Result (2026-12-01): 100,000 readings, none wrong; free memory
  fell 96 bytes in the first 40,000 readings as the memory allocator settled, then not at all in the next 60,000.
- `test_a_real_board_runs_for_24_hours`, for when there is a real board: it puts `tests/hardware/day_long.alk` on the
  board and listens on its port for 24 hours (see the test for the settings: `ALANKAR_BOARD_PORT`, `ALANKAR_BOARD`,
  `ALANKAR_SOAK_HOURS`, and `pip install pyserial`).
