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
