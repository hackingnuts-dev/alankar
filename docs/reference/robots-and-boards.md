---
title: "Reference: Robots and boards"
order: 23
description: "Robots, and boards such as an Arduino"
generated: true
---

# Robots and boards

Robots, and boards such as an Arduino.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [robot](#robot), [board](#board), [happens](#happens), [pin](#pin).

## robot

Drives a robot (the robotics pillar). "use the robot "rover"" says which, by its description file (alankar/robots: rover, camera rover, arm, balancer, or a file of your own next to the program); built for Windows, the robot is simulated, in the world "simulate the world ..." names (wall, oval track, red ball, flat, empty, or a file of your own), and "show the simulation" shows it in 3D; built for a board ("alankar build for esp32") the same steps drive a real one. Motors A and B are its left and right wheels; a speed is "at half speed", "at full speed", "at quarter speed" or "at 30 percent speed". "move forward 2 metres" and "turn left 90 degrees" speed up and slow down smoothly, keeping straight with the gyroscope; "move the hand to 20, 0, 15" works out the arm's joint angles for a point (centimetres forward, left and up) and moves them smoothly; "hold the robot level" keeps a balancing robot upright from then on. Steps that take time (these, "follow the line for 20 seconds", and "wait" in a robot program) let 10 milliseconds pass at a time, checking each "when something is closer than ...:" written before them. "this must run every 10 milliseconds", in a loop, waits until it is time to go round again (and counts the times it was late). "read the distance sensor" gives the centimetres to the nearest thing ahead the name distance ("... and call it gap" names it; "the distance sensor's reading" is it too). "find the red ball in the camera" looks for the biggest patch of that colour: then "the red ball was found", "the red ball's direction" (degrees to the right) and "the red ball's size" (percent of the picture's width) say where.

Examples:

```alankar fragment
use the robot "rover"
simulate the world "wall"
show the simulation
turn motor A forward at half speed
stop the motors
move forward 2 metres
turn left 90 degrees
move the arm to 90 degrees
move the hand to 20, 0, 15
hold the robot level
read the distance sensor
read the distance sensor and call it gap
find the red ball in the camera
drive towards the red ball at half speed
follow the line
this must run every 10 milliseconds
when something is closer than 10 centimetres:
```

Every way to write it (the first is the usual one):

- `use the robot {value}`
- `simulate the world {value}`
- `show the simulation`
- `turn motor {name} forward at {value} speed`
- `turn motor {name} backward at {value} speed`
- `turn motor {name} forward`
- `turn motor {name} backward`
- `stop motor {name}`
- `stop the motors`
- `drive towards the {words} ball at {value} speed`
- `drive towards the {words} ball`
- `drive forward at {value} speed`
- `drive backward at {value} speed`
- `drive forward`
- `drive backward`
- `spin left at {value} speed`
- `spin right at {value} speed`
- `spin left`
- `spin right`
- `move forward {value} at {value} speed`
- `move backward {value} at {value} speed`
- `move forward {value}`
- `move backward {value}`
- `turn left {value} degrees`
- `turn right {value} degrees`
- `move the hand to {value}`
- `move the arm to {value} degrees`
- `move the {name} to {value} degrees`
- `hold the robot level`
- `read the distance sensor and call it {name}`
- `read the distance sensor`
- `find the {words} ball in the camera`
- `follow the line for {value} seconds`
- `follow the line`
- `this must run every {value} milliseconds`
- `when something is closer than {value} centimetres:`
- `when something is further than {value} centimetres:`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them; `{words}` is one or more plain words (the name of a sentence you taught).

## board

Makes a board do something; the same sentence works on every board (Arduino Uno, ESP32, Raspberry Pi Pico), and a board that can't do it says so when the program is built. "the built-in light" is the light on the board itself. "dim the light on pin 5 to 40 percent" sets how bright (PWM); "set pin 25 to 1.5 volts" gives a pin a voltage (only boards with a DAC, such as the ESP32). "sleep deeply for 10 minutes" saves power: on an ESP32 the program then starts again from the top. I2C devices are read and written by their address ("read 2 bytes from register 0x75 of the I2C device at address 0x68 and call it id": the bytes as one whole number, first byte highest); SPI sends a byte and gets one back. "send ... over serial" writes a line to the serial connection (what 'show' does on a board). Wi-Fi and Bluetooth need a board with them (an ESP32): "connect to the Wi-Fi called "Home" with the password ...", "send reading to the web address "http://..."", "advertise as "Alankar Sensor"" (then "send ... over Bluetooth" tells a connected phone).

Examples:

```alankar fragment
turn the built-in light on
dim the light on pin 5 to 40 percent
set pin 25 to 1.5 volts
sleep deeply for 10 minutes
read 2 bytes from the I2C device at address 0x48 and call it data
read 1 byte from register 0x75 of the I2C device at address 0x68 and call it id
send 0 to register 0x6B of the I2C device at address 0x68
send 0x9F over SPI and call the answer reply
send "ready" over serial
connect to the Wi-Fi called "Wokwi-GUEST"
send "21.5" to the web address "http://example.com/readings"
advertise as "Alankar Sensor"
send "hello" over Bluetooth
```

Every way to write it (the first is the usual one):

- `turn the built-in light on`
- `turn the built-in light off`
- `dim the built-in light to {value} percent`
- `dim the light on pin {value} to {value} percent`
- `set pin {value} to {value} volts`
- `sleep deeply for {value} seconds`
- `sleep deeply for {value} second`
- `sleep deeply for {value} minutes`
- `sleep deeply for {value} minute`
- `read {value} bytes from register {value} of the I2C device at address {value} and call it {name}`
- `read {value} byte from register {value} of the I2C device at address {value} and call it {name}`
- `read {value} bytes from the I2C device at address {value} and call it {name}`
- `read {value} byte from the I2C device at address {value} and call it {name}`
- `send {value} to register {value} of the I2C device at address {value}`
- `send {value} to the I2C device at address {value}`
- `send {value} over SPI and call the answer {name}`
- `send {value} over SPI`
- `send {value} over serial`
- `send {value} over Bluetooth`
- `connect to the Wi-Fi called {value} with the password {value}`
- `connect to the Wi-Fi called {value}`
- `send {value} to the web address {value}`
- `advertise as {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## happens

The steps moved in below it run each time something happens on a board, after the program's other steps are done, for as long as the board runs: on a timer ("every 2 seconds:", "every 500 milliseconds:"), when a pin changes ("when pin 4 goes high:", wired to a button or sensor), when a line of text comes in over serial (the name line holds it), or when a phone connects or disconnects over Bluetooth (after "advertise as ..."). They are written at the left edge.

Examples:

```alankar fragment
every 2 seconds:
every 500 milliseconds:
when pin 4 goes high:
when a line comes in over serial:
when a phone connects:
```

Every way to write it (the first is the usual one):

- `every {value} milliseconds:`
- `every {value} seconds:`
- `every {value} minutes:`
- `every second:`
- `every minute:`
- `when pin {value} goes high:`
- `when pin {value} goes low:`
- `when a line comes in over serial:`
- `when a phone connects:`
- `when a phone disconnects:`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.

## pin

On a board ("alankar build for arduino"): turns a pin on (5 volts, which lights an LED wired to it) or off. Pin 13 is the LED on the board itself. "pin 2 is on" says whether a pin is getting a signal (a button wired from it to ground makes it off while pressed). On a computer, which has no pins, turning one does nothing, and "pin 2 is on" is no.

Examples:

```alankar fragment
turn pin 13 on
turn pin 13 off
```

Every way to write it (the first is the usual one):

- `turn pin {value} on`
- `turn pin {value} off`

Gaps: `{value}` is a value: quoted text, a number, a name, or maths with them.
