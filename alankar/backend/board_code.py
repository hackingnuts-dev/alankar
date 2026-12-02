"""The C++ the Arduino back end puts in a board's program for the hardware sentences: one piece per feature, and
only the pieces the program uses, so a small board isn't filled with code it never runs (a blink program on an
Uno has no I2C, Wi-Fi or timer code in it at all).

Each piece is written once for every board; what differs between boards comes from its description file
(alankar/boards/*.toml) as the ALK_ constants at the top, or from the board family's own macro
(ARDUINO_ARCH_ESP32, ARDUINO_ARCH_RP2040, ARDUINO_ARCH_AVR).
"""

from __future__ import annotations

from ..boards import Board

# Which pieces each text tool needs.
NEEDS = {
    "free_memory": ["free memory"], "board_pin": ["analogue pins"], "pin_reading": ["reading"], "pin_voltage": ["reading"],
    "pin_temperature": ["reading", "temperature"], "board_dim": ["dim"], "board_volts": ["volts"],
    "board_sleep": ["sleep"], "i2c_read": ["i2c"], "i2c_write": ["i2c"], "spi_transfer": ["spi"],
    "serial_line_ready": ["serial in"], "serial_line": ["serial in"], "timer_due": ["timers"],
    "pin_went": ["pin changes"], "wifi_connect": ["wifi"], "web_post": ["wifi", "post"],
    "get_page": ["wifi", "get"], "bluetooth_advertise": ["bluetooth"], "bluetooth_send": ["bluetooth"],
    "phone_event": ["bluetooth"], "serial_send": [], "board_idle": [],
}

PIECES = {
    "analogue pins": r"""
// 'analogue input 1' is the board's first analogue pin
static const long long alk_analogue_pins[] = {ALK_ANALOGUE_PINS};
static long long alk_analogue_input(long long n) {
  if (n < 1 || n > (long long)(sizeof alk_analogue_pins / sizeof alk_analogue_pins[0]))
    alk_stop(String("The ") + ALK_BOARD + " has no analogue input " + alk_text(n) + ".");
  return alk_analogue_pins[n - 1];
}
""",
    "free memory": r"""
// bytes free: on an AVR, between the top of the heap and the stack; elsewhere, the heap's own count
#if defined(ARDUINO_ARCH_AVR)
extern char *__brkval;
extern char __heap_start;
static long long alk_free_memory() {
  char here;
  return (long long)(&here - (__brkval ? __brkval : &__heap_start));
}
#elif defined(ARDUINO_ARCH_ESP32)
static long long alk_free_memory() { return (long long)ESP.getFreeHeap(); }
#elif defined(ARDUINO_ARCH_RP2040)
static long long alk_free_memory() { return (long long)rp2040.getFreeHeap(); }
#else
static long long alk_free_memory() { return -1; }
#endif
""",
    "reading": r"""
// a pin's reading, from 0 to 1, and its voltage
static double alk_reading(long long pin) { return analogRead((uint8_t)pin) / (double)ALK_ANALOGUE_TOP; }
static double alk_voltage(long long pin) { return alk_reading(pin) * ALK_VOLTS; }
""",
    "temperature": r"""
// a thermistor (10k, beta 3950) with a 10k resistor, as in most sensor kits: degrees Celsius
static double alk_temperature(long long pin) {
  double r = alk_reading(pin);
  if (r <= 0.0 || r >= 1.0) alk_stop(String("The temperature sensor isn't connected: its pin reads ") + alk_text(r) + ".");
  return 1.0 / (log(1.0 / (1.0 / r - 1.0)) / 3950.0 + 1.0 / 298.15) - 273.15;
}
""",
    "dim": r"""
// how bright, from 0 to 100 percent (PWM)
static void alk_dim(long long pin, double percent) {
  if (percent < 0) percent = 0;
  if (percent > 100) percent = 100;
  pinMode((uint8_t)pin, OUTPUT);
  analogWrite((uint8_t)pin, (int)(percent * 255.0 / 100.0 + 0.5));
}
""",
    "volts": r"""
// a voltage on a pin with a DAC
static void alk_volts(long long pin, double volts) {
  if (volts < 0) volts = 0;
  if (volts > ALK_VOLTS) volts = ALK_VOLTS;
  dacWrite((uint8_t)pin, (uint8_t)(volts / ALK_VOLTS * 255.0 + 0.5));
}
""",
    "sleep": r"""
// sleeping deeply: as little power as the board can use
#if defined(ARDUINO_ARCH_ESP32)
static void alk_sleep(double seconds) {
  alk_print_flush();
  esp_sleep_enable_timer_wakeup((uint64_t)(seconds * 1000000.0));
  esp_deep_sleep_start();  // wakes as if just switched on: the program starts again from the top
}
#elif defined(ARDUINO_ARCH_AVR)
#include <avr/sleep.h>
#include <avr/wdt.h>
ISR(WDT_vect) { wdt_disable(); }
static void alk_sleep(double seconds) {
  alk_print_flush();
  unsigned long left = (unsigned long)(seconds * 1000.0);
  static const unsigned int steps[] = {8000, 4000, 2000, 1000, 500, 250, 120, 64, 32, 16};
  while (left >= 16) {  // the watchdog wakes the chip after one of these times
    uint8_t which = 0;
    while (steps[which] > left) which++;
    uint8_t bits = 9 - which;
    noInterrupts();
    MCUSR &= ~(1 << WDRF);
    WDTCSR = (1 << WDCE) | (1 << WDE);
    WDTCSR = (1 << WDIE) | ((bits & 8) ? (1 << WDP3) : 0) | (bits & 7);
    interrupts();
    set_sleep_mode(SLEEP_MODE_PWR_DOWN);
    sleep_enable();
    sleep_cpu();
    sleep_disable();
    left -= steps[which];
  }
  delay(left);
}
#else
static void alk_sleep(double seconds) { alk_print_flush(); delay((unsigned long)(seconds * 1000.0)); }
#endif
""",
    "i2c": r"""
#include <Wire.h>
// I2C: devices found by their address (SDA on pin ALK_I2C_SDA, SCL on pin ALK_I2C_SCL)
static void alk_i2c_start() {
  static bool started = false;
  if (!started) { Wire.begin(); started = true; }
}
static void alk_i2c_missing(long long address) {
  alk_stop(String("No I2C device answered at address 0x") + String((unsigned long)address, HEX) +
           ". Check its wiring (SDA to pin " ALK_I2C_SDA_TEXT ", SCL to pin " ALK_I2C_SCL_TEXT ") and its address.");
}
static long long alk_i2c_read(long long address, long long reg, long long count) {
  alk_i2c_start();
  if (reg >= 0) {
    Wire.beginTransmission((uint8_t)address);
    Wire.write((uint8_t)reg);
    if (Wire.endTransmission(false) != 0) alk_i2c_missing(address);
  }
  if (Wire.requestFrom((uint8_t)address, (uint8_t)count) != count) alk_i2c_missing(address);
  long long value = 0;
  for (long long i = 0; i < count; i++) value = (value << 8) | (Wire.read() & 0xFF);  // first byte highest
  return value;
}
static void alk_i2c_write(long long address, long long reg, long long value) {
  alk_i2c_start();
  Wire.beginTransmission((uint8_t)address);
  if (reg >= 0) Wire.write((uint8_t)reg);
  Wire.write((uint8_t)value);
  if (Wire.endTransmission() != 0) alk_i2c_missing(address);
}
""",
    "spi": r"""
#include <SPI.h>
// SPI: one byte out, one back (the device's select pin, ALK_SPI_SELECT, is low while they pass)
static long long alk_spi(long long value) {
  static bool started = false;
  if (!started) { SPI.begin(); pinMode(ALK_SPI_SELECT, OUTPUT); digitalWrite(ALK_SPI_SELECT, HIGH); started = true; }
  SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
  digitalWrite(ALK_SPI_SELECT, LOW);
  long long got = SPI.transfer((uint8_t)value);
  digitalWrite(ALK_SPI_SELECT, HIGH);
  SPI.endTransaction();
  return got;
}
""",
    "serial in": r"""
// lines that come in over serial
static String alk_serial_part, alk_serial_got;
static bool alk_serial_from(Stream &port) {
  while (port.available()) {
    char c = (char)port.read();
    if (c == '\n') { alk_serial_got = alk_serial_part; alk_serial_part = ""; return true; }
    if (c != '\r') alk_serial_part += c;
  }
  return false;
}
static bool alk_serial_line_ready() {
#if ALK_ALSO_SERIAL1
  if (alk_serial_from(Serial1)) return true;
#endif
  return alk_serial_from(Serial);
}
""",
    "timers": r"""
// 'every 2 seconds:': each timer's next time (the first is straight away)
static unsigned long alk_timer_next[ALK_HANDLERS];
static bool alk_timer_started[ALK_HANDLERS];
static bool alk_timer_due(int which, double milliseconds) {
  unsigned long now = millis(), every = milliseconds < 1 ? 1 : (unsigned long)milliseconds;
  if (!alk_timer_started[which]) { alk_timer_started[which] = true; alk_timer_next[which] = now + every; return true; }
  if ((long)(now - alk_timer_next[which]) < 0) return false;
  alk_timer_next[which] += every;
  if ((long)(now - alk_timer_next[which]) >= 0) alk_timer_next[which] = now + every;  // (fell behind: catch up)
  return true;
}
""",
    "pin changes": r"""
// 'when pin 4 goes low:' (pins are held high, so a button to ground makes its pin go low). A change counts once
// the pin has stayed changed for 20 milliseconds: a button's contacts bounce for a few as it is pressed.
static int alk_pin_was[ALK_HANDLERS], alk_pin_seen[ALK_HANDLERS];
static unsigned long alk_pin_seen_at[ALK_HANDLERS];
static bool alk_pin_watched[ALK_HANDLERS];
static bool alk_pin_went(int which, long long pin, bool high) {
  int now = alk_pin_watched[which] ? digitalRead((uint8_t)pin) : 0;
  if (!alk_pin_watched[which]) {
    pinMode((uint8_t)pin, INPUT_PULLUP);
    alk_pin_watched[which] = true;
    now = digitalRead((uint8_t)pin);
    alk_pin_was[which] = alk_pin_seen[which] = now;
    return false;
  }
  if (now != alk_pin_seen[which]) { alk_pin_seen[which] = now; alk_pin_seen_at[which] = millis(); return false; }
  if (now == alk_pin_was[which] || millis() - alk_pin_seen_at[which] < 20) return false;
  alk_pin_was[which] = now;
  return (now == HIGH) == high;
}
""",
    "wifi": r"""
#include <WiFi.h>
static void alk_wifi_connect(const String &network, const String &password) {
  WiFi.mode(WIFI_STA);
  if (network == "Wokwi-GUEST") WiFi.begin(network.c_str(), password.c_str(), 6);  // (the simulator's network)
  else WiFi.begin(network.c_str(), password.c_str());
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED) {
    if (millis() - start > 30000) alk_stop(String("Couldn't connect to the Wi-Fi called ") + network + " in 30 seconds.");
    delay(100);
  }
}
static bool alk_online(const String &what) {
  if (WiFi.status() == WL_CONNECTED) return true;
  alk_print(what + " needs Wi-Fi: 'connect to the Wi-Fi called ...' first. Carrying on without it.");
  return false;
}
""",
    "post": r"""
#include <HTTPClient.h>
// sending a value to a web address (as plain text): a failure is said over serial, and the program carries on
static void alk_web_post(const String &address, const String &value) {
  if (!alk_online(String("Sending to ") + address)) return;
  HTTPClient http;
  http.begin(address);
  http.addHeader("Content-Type", "text/plain");
  int code = http.POST(value);
  http.end();
  if (code <= 0 || code >= 400)
    alk_print(String("Couldn't send to ") + address + " (" + (code <= 0 ? String("no answer") : String(code)) + "). Carrying on.");
}
""",
    "get": r"""
#include <HTTPClient.h>
static String alk_get_page(const String &address) {
  if (!alk_online(String("Getting ") + address)) return "";
  HTTPClient http;
  http.begin(address);
  int code = http.GET();
  String page = code > 0 ? http.getString() : String("");
  http.end();
  if (code <= 0 || code >= 400) alk_stop(String("Couldn't get the page at ") + address + ".");
  return page;
}
""",
    "bluetooth": r"""
#include <BLE.h>
// Bluetooth Low Energy (the ESP32 tools' own library, version 4), as a 'UART' service that phone apps such as
// nRF Connect and Serial Bluetooth Terminal know; what is sent goes to every phone listening
static const BLEUUID alk_ble_service("6E400001-B5A3-F393-E0A9-E50E24DCCA9E");
static const BLEUUID alk_ble_sent("6E400003-B5A3-F393-E0A9-E50E24DCCA9E");
static BLECharacteristic alk_ble_out;
static bool alk_ble_started = false;
static volatile int alk_ble_connects = 0, alk_ble_disconnects = 0;
static void alk_advertise(const String &name) {
  BLE.begin(name.c_str());
  BLEServer server = BLE.createServer();
  server.onConnect([](BLEServer &s, const BLEConnInfo &conn) { alk_ble_connects++; });
  server.onDisconnect([](BLEServer &s, const BLEConnInfo &conn, uint8_t reason) { alk_ble_disconnects++; });
  server.advertiseOnDisconnect(true);
  BLEService service = server.createService(alk_ble_service);
  alk_ble_out = service.createCharacteristic(alk_ble_sent, BLEProperty::Read | BLEProperty::Notify,
                                             BLEPermission::ReadOpen);
  server.start();
  BLE.getAdvertising().addServiceUUID(alk_ble_service);
  BLE.startAdvertising();
  alk_ble_started = true;
}
static void alk_bluetooth_send(const String &value) {
  if (!alk_ble_started) alk_stop("Nothing is listening over Bluetooth: 'advertise as ...' first.");
  alk_ble_out.setValue((const uint8_t *)value.c_str(), value.length());
  alk_ble_out.notify();
}
static bool alk_phone_event(bool connects) {
  volatile int &count = connects ? alk_ble_connects : alk_ble_disconnects;
  if (count <= 0) return false;
  count--;
  return true;
}
""",
}


def constants(board: Board, handlers: int) -> str:
    """The board's own numbers, from its description file."""
    i2c, spi = board.i2c, board.spi
    lines = [
        f'#define ALK_BOARD "{board.name}"',
        f"#define ALK_VOLTS {board.volts}",
        f"#define ALK_ANALOGUE_TOP {2 ** board.analogue_bits - 1}.0",
        f"#define ALK_ANALOGUE_PINS {', '.join(str(p) for p in board.analogue_inputs)}",
        f"#define ALK_I2C_SDA_TEXT \"{_pin_label(board, i2c['sda'])}\"",
        f"#define ALK_I2C_SCL_TEXT \"{_pin_label(board, i2c['scl'])}\"",
        f"#define ALK_SPI_SELECT {spi['select']}",
        f"#define ALK_SERIAL_SPEED {board.serial_speed}",
        f"#define ALK_ALSO_SERIAL1 {1 if board.simulator.get('serial') == 'usb' else 0}",
        f"#define ALK_HANDLERS {max(handlers, 1)}",
    ]
    return "\n".join(lines) + "\n"


def _pin_label(board: Board, pin: int) -> str:
    """How a pin is labelled on the board: A4 on an Uno, GP4 on a Pico, 21 on an ESP32."""
    return board.sim_pin(pin)


def pieces(used: set[str]) -> str:
    """The pieces the tools a program uses need, in a fixed order (some use others)."""
    wanted = {piece for tool in used for piece in NEEDS.get(tool, [])}
    return "".join(PIECES[name] for name in PIECES if name in wanted)
