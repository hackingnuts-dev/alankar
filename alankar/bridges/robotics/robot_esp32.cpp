/* A real robot's hw_ functions, on an ESP32: what robot_core.c talks to when a robot program is built for a board
   ('alankar build for esp32 program.alk'). The Arduino back end copies this file, robot_core.c and robot_core.h into
   the board's program, with robot_wiring.h, which it writes from the [esp32] section of the robot's file
   (alankar/robots/NAME.toml): which pins the motors, encoders, sensors and servos are on. Only the parts the robot
   has are built in.

       motors        a DRV8833 (or any driver with two inputs a motor): PWM on one input, the other low
       encoders      one signal each, counted on its rising edge; which way the wheel turns is the way its motor is
                     driven (a single-channel encoder can't tell)
       gyroscope     an MPU-6050 on I2C (21 and 22, address 0x68), mounted flat: its x forward, y left, z up
       distance      an HC-SR04: a 10 microsecond trigger every 30 milliseconds, the echo timed by an interrupt
                     (so a step never waits for the sound to come back)
       line sensors  TCRT5000 modules on analogue pins: a higher reading over the dark line
       camera        an ESP32-CAM (AI Thinker): 160 by 120 pictures, RGB565, turned into rows of red, green, blue
       servos        50 Hz pulses, 0.5 to 2.5 milliseconds for 180 degrees

   Time is the board's own: hw_advance_to waits for it. */

#include <Arduino.h>
#include <math.h>

#include "robot_core.h"
#include "robot_wiring.h"

#if defined(ROB_GYRO_MPU6050)
#include <Wire.h>
#endif
#if defined(ROB_CAMERA_AI_THINKER)
#include "esp_camera.h"
#endif

static unsigned long started_us;
static double metres_per_step = 0;

double hw_now(void) { return (double)(micros() - started_us) / 1e6; }
double hw_wall_clock(void) { return hw_now(); }

void hw_advance_to(double seconds) {
  for (;;) {
    double left = seconds - hw_now();
    if (left <= 0) return;
    if (left > 0.002) delay(1);  // (lets the board look after its own work, and its watchdog)
    else delayMicroseconds((unsigned int)(left * 1e6));
  }
}

void hw_say(const char *text) { Serial.println(text); }
double hw_truth(int which) { (void)which; return 0; }  // (only the simulator knows the truth)
void hw_started(void) {}

/* --- motors and encoders -------------------------------------------------------------------------------------- */
#if defined(ROB_MOTOR_A1)
static const int motor_pins[2][2] = {{ROB_MOTOR_A1, ROB_MOTOR_A2}, {ROB_MOTOR_B1, ROB_MOTOR_B2}};
static double driven[2];
#endif

void hw_motor(int which, double power) {
#if defined(ROB_MOTOR_A1)
  if (which < 0 || which > 1) return;
  if (power > 1) power = 1;
  if (power < -1) power = -1;
  driven[which] = power;
  uint32_t duty = (uint32_t)(fabs(power) * 1023 + 0.5);
  ledcWrite(motor_pins[which][0], power > 0 ? duty : 0);
  ledcWrite(motor_pins[which][1], power < 0 ? duty : 0);
#else
  (void)which, (void)power;
#endif
}

#if defined(ROB_ENCODER_A)
static volatile long steps[2];
static void IRAM_ATTR step_a(void) { steps[0] += driven[0] < 0 ? -1 : 1; }
static void IRAM_ATTR step_b(void) { steps[1] += driven[1] < 0 ? -1 : 1; }
#endif

double hw_wheel(int which) {
#if defined(ROB_ENCODER_A)
  if (which < 0 || which > 1) return 0;
  noInterrupts();
  long counted = steps[which];
  interrupts();
  return counted * metres_per_step;
#else
  (void)which;
  return 0;
#endif
}

/* --- the gyroscope and accelerometer -------------------------------------------------------------------------- */
#if defined(ROB_GYRO_MPU6050)
static double gyro[3], accel[3], read_at = -1;

static void read_imu(void) {
  double now = hw_now();
  if (now - read_at < 0.002) return;  // (once a tick is plenty)
  read_at = now;
  Wire.beginTransmission(0x68);
  Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return;
  if (Wire.requestFrom(0x68, 14) != 14) return;
  int16_t raw[7];
  for (int i = 0; i < 7; i++) raw[i] = (int16_t)((Wire.read() << 8) | Wire.read());
  for (int i = 0; i < 3; i++) {
    accel[i] = raw[i] / 16384.0 * 9.80665;        // (+-2 g)
    gyro[i] = raw[4 + i] / 131.0 * (M_PI / 180);  // (+-250 degrees a second)
  }
}
#endif

double hw_gyro(int axis) {
#if defined(ROB_GYRO_MPU6050)
  read_imu();
  return axis >= 0 && axis < 3 ? gyro[axis] : 0;
#else
  (void)axis;
  return 0;
#endif
}

double hw_accel(int axis) {
#if defined(ROB_GYRO_MPU6050)
  read_imu();
  return axis >= 0 && axis < 3 ? accel[axis] : 0;
#else
  return axis == 2 ? 9.80665 : 0;
#endif
}

/* --- the distance sensor -------------------------------------------------------------------------------------- */
#if defined(ROB_DISTANCE_TRIGGER)
static volatile unsigned long echo_rose, echo_width;
static volatile bool echo_done;
static unsigned long triggered_us;
static bool waiting;
static double last_distance = -1;

static void IRAM_ATTR echo_changed(void) {
  if (digitalRead(ROB_DISTANCE_ECHO)) echo_rose = micros();
  else {
    echo_width = micros() - echo_rose;
    echo_done = true;
  }
}
#endif

double hw_distance(void) {
#if defined(ROB_DISTANCE_TRIGGER)
  unsigned long now = micros();
  if (waiting && echo_done) {
    last_distance = echo_width * 343.0 / 2e6;
    waiting = false;
  } else if (waiting && now - triggered_us > 30000) {
    last_distance = -1;  // (no echo: nothing in range)
    waiting = false;
  }
  if (!waiting && now - triggered_us > 30000) {
    echo_done = false;
    digitalWrite(ROB_DISTANCE_TRIGGER, HIGH);
    delayMicroseconds(10);
    digitalWrite(ROB_DISTANCE_TRIGGER, LOW);
    triggered_us = micros();
    waiting = true;
  }
  return last_distance;
#else
  return -1;
#endif
}

/* --- the line sensors ----------------------------------------------------------------------------------------- */
#if defined(ROB_LINE_COUNT)
static const int line_pins[ROB_LINE_COUNT] = {ROB_LINE_PINS};
#endif

double hw_line(int which) {
#if defined(ROB_LINE_COUNT)
  if (which < 0 || which >= ROB_LINE_COUNT) return 0;
  return analogRead(line_pins[which]) / 4095.0;
#else
  (void)which;
  return 0;
#endif
}

/* --- the camera ----------------------------------------------------------------------------------------------- */
#if defined(ROB_CAMERA_AI_THINKER)
static uint8_t *picture;  // (160 by 120, red, green, blue: on the heap)
static bool camera_ready;

static void start_camera(void) {
  camera_config_t c = {};
  c.pin_pwdn = 32, c.pin_reset = -1, c.pin_xclk = 0, c.pin_sccb_sda = 26, c.pin_sccb_scl = 27;
  c.pin_d7 = 35, c.pin_d6 = 34, c.pin_d5 = 39, c.pin_d4 = 36, c.pin_d3 = 21, c.pin_d2 = 19, c.pin_d1 = 18,
  c.pin_d0 = 5, c.pin_vsync = 25, c.pin_href = 23, c.pin_pclk = 22;
  c.xclk_freq_hz = 20000000;
  c.ledc_timer = LEDC_TIMER_3, c.ledc_channel = LEDC_CHANNEL_7;  // (the motors' PWM has the others)
  c.pixel_format = PIXFORMAT_RGB565;
  c.frame_size = FRAMESIZE_QQVGA;
  c.fb_count = 1;
  c.fb_location = CAMERA_FB_IN_DRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;
  picture = (uint8_t *)malloc(160 * 120 * 3);
  camera_ready = picture && esp_camera_init(&c) == ESP_OK;
  if (!camera_ready) hw_say("The camera didn't start: check its ribbon cable.");
}
#endif

int hw_camera(const uint8_t **rgb, int *width, int *height) {
#if defined(ROB_CAMERA_AI_THINKER)
  if (!camera_ready) return 0;
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return 0;
  int n = fb->width * fb->height;
  if (n > 160 * 120) n = 160 * 120;
  for (int i = 0; i < n; i++) {
    uint16_t p = (uint16_t)((fb->buf[2 * i] << 8) | fb->buf[2 * i + 1]);
    picture[3 * i] = (uint8_t)(((p >> 11) & 31) * 255 / 31);
    picture[3 * i + 1] = (uint8_t)(((p >> 5) & 63) * 255 / 63);
    picture[3 * i + 2] = (uint8_t)((p & 31) * 255 / 31);
  }
  *width = fb->width, *height = fb->height;
  esp_camera_fb_return(fb);
  *rgb = picture;
  return 1;
#else
  (void)rgb, (void)width, (void)height;
  return 0;
#endif
}

/* --- servos --------------------------------------------------------------------------------------------------- */
#if defined(ROB_SERVO_PINS)
static const int servo_pins[3] = {ROB_SERVO_PINS};
static const double servo_middle[3] = {ROB_SERVO_MIDDLE};
#endif
static double servo_sent[3];

void hw_servo(int joint, double radians) {
  if (joint < 0 || joint > 2) return;
  servo_sent[joint] = radians;
#if defined(ROB_SERVO_PINS)
  double degrees = radians * 180 / M_PI - servo_middle[joint] + 90;  // (0 to 180 on the servo itself)
  if (degrees < 0) degrees = 0;
  if (degrees > 180) degrees = 180;
  double pulse_us = 500 + degrees * 2000 / 180;
  ledcWrite(servo_pins[joint], (uint32_t)(pulse_us / 20000 * 16383));
#endif
}

double hw_servo_angle(int joint) { return joint >= 0 && joint < 3 ? servo_sent[joint] : 0; }

/* --- starting --------------------------------------------------------------------------------------------------- */
void hw_start(const char *description) {
  (void)description;
  started_us = micros();
  metres_per_step = M_PI * rob_setting("wheels_diameter", 0.066) / rob_setting("wheels_encoder_steps", 360);
#if defined(ROB_CAMERA_AI_THINKER)
  start_camera();  // (first: it takes its LEDC timer before the motors take theirs)
#endif
#if defined(ROB_MOTOR_A1)
  for (int m = 0; m < 2; m++)
    for (int k = 0; k < 2; k++) {
      ledcAttach(motor_pins[m][k], 20000, 10);
      ledcWrite(motor_pins[m][k], 0);
    }
#endif
#if defined(ROB_ENCODER_A)
  pinMode(ROB_ENCODER_A, INPUT);
  pinMode(ROB_ENCODER_B, INPUT);
  attachInterrupt(digitalPinToInterrupt(ROB_ENCODER_A), step_a, RISING);
  attachInterrupt(digitalPinToInterrupt(ROB_ENCODER_B), step_b, RISING);
#endif
#if defined(ROB_GYRO_MPU6050)
  Wire.begin();
  Wire.setClock(400000);
  Wire.beginTransmission(0x68);
  Wire.write(0x6B);
  Wire.write(0);  // (wake it up)
  if (Wire.endTransmission() != 0) hw_say("The MPU-6050 didn't answer at address 0x68: check its wires.");
#endif
#if defined(ROB_DISTANCE_TRIGGER)
  pinMode(ROB_DISTANCE_TRIGGER, OUTPUT);
  digitalWrite(ROB_DISTANCE_TRIGGER, LOW);
  pinMode(ROB_DISTANCE_ECHO, INPUT);
  attachInterrupt(digitalPinToInterrupt(ROB_DISTANCE_ECHO), echo_changed, CHANGE);
#endif
#if defined(ROB_LINE_COUNT)
  for (int i = 0; i < ROB_LINE_COUNT; i++) pinMode(line_pins[i], INPUT);
#endif
#if defined(ROB_SERVO_PINS)
  for (int j = 0; j < 3; j++) ledcAttach(servo_pins[j], 50, 14);
#endif
}
