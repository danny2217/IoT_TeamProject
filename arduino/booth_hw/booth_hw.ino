// Smart Photo Booth - Arduino Uno hardware controller
// Connected to Node 1 (RPi 400) by USB serial, 115200 baud, one command per line.
//
// Libraries (Arduino IDE > Library Manager):
//   - "LiquidCrystal I2C" by Frank de Brabander
//
// Commands from RPi 1 (each answered with "ACK:<command>"):
//   PING                 -> PONG
//   STATE:SLEEP          screen off, all LEDs off
//   STATE:IDLE           welcome text, green LED
//   COUNT:<n>            countdown step (3 = red, 2 = yellow, 1 = green), beep
//   GAZE:WARN / GAZE:OK  start / stop red LED blinking + "Look at the lens"
//   SHUTTER              shutter sound, "Cheese!"
//   PROCESSING           "Processing..." + yellow LED
//   DONE                 "Scan the QR!" + melody
//   ERROR:<text>         error text, red LED, low beep
//   LCD:<line1>|<line2>  show custom text (ASCII only, 16 chars per line)
//   TEST                 self-test of every part
// Messages to RPi 1:
//   READY                after boot
//   BTN:START            start button pressed (debounced, max once per second)
//   ERR:UNKNOWN:<cmd>    command not recognised
//
// Hardware: no 8x8 dot matrix and no white flash LED in this build (removed 12/1).
// Note: HD44780 LCDs cannot show Korean, so texts are in English.

#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// ---------- Pins ----------
const uint8_t PIN_BUTTON     = 2;   // other leg to GND (internal pull-up)
const uint8_t PIN_LED_RED    = 5;   // via 220 ohm
const uint8_t PIN_LED_YELLOW = 6;   // via 220 ohm
const uint8_t PIN_LED_GREEN  = 7;   // via 220 ohm
const uint8_t PIN_BUZZER     = 9;   // passive buzzer
// LCD I2C backpack: SDA -> A4, SCL -> A5

// I2C LCD backpacks come as 0x27 (PCF8574) or 0x3F (PCF8574A); setup() picks the one that answers.
const long BAUD = 115200;

LiquidCrystal_I2C lcd27(0x27, 16, 2);
LiquidCrystal_I2C lcd3F(0x3F, 16, 2);
LiquidCrystal_I2C *lcdp = &lcd27;
#define lcd (*lcdp)


// ---------- State ----------
char rxBuf[64];
uint8_t rxLen = 0;

bool gazeBlink = false;
bool blinkOn = false;
unsigned long lastBlink = 0;

int lastReading = HIGH;
int buttonState = HIGH;
unsigned long lastChange = 0;
unsigned long lastPress = 0;

// ---------- Helpers ----------
void setLeds(bool red, bool yellow, bool green) {
  digitalWrite(PIN_LED_RED, red ? HIGH : LOW);
  digitalWrite(PIN_LED_YELLOW, yellow ? HIGH : LOW);
  digitalWrite(PIN_LED_GREEN, green ? HIGH : LOW);
}

void lcdShow(const char *line1, const char *line2) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(line1);
  lcd.setCursor(0, 1);
  lcd.print(line2);
}

void shutter() {
  tone(PIN_BUZZER, 2200, 40);
  delay(60);
  tone(PIN_BUZZER, 1300, 70);
  delay(110);
}

void doneMelody() {
  const int notes[] = {1047, 1319, 1568, 2093};
  for (uint8_t i = 0; i < 4; i++) {
    tone(PIN_BUZZER, notes[i], 90);
    delay(110);
  }
}

void stopGazeBlink() {
  gazeBlink = false;
  blinkOn = false;
  digitalWrite(PIN_LED_RED, LOW);
}

// ---------- States ----------
void stateSleep() {
  stopGazeBlink();
  setLeds(false, false, false);
  lcd.clear();
  lcd.noBacklight();
}

void stateIdle() {
  stopGazeBlink();
  lcd.backlight();
  lcdShow("Smart PhotoBooth", "Show your palm!");
  setLeds(false, false, true);
}

void countdown(int n) {
  stopGazeBlink();
  char line1[17];
  snprintf(line1, sizeof(line1), "      %d ...", n);
  lcdShow(line1, "Get ready!");
  setLeds(n >= 3, n == 2, n <= 1);
  tone(PIN_BUZZER, 1000, 80);
}

void gazeWarn() {
  lcdShow("Look at the lens", "   ( O    O )");
  setLeds(false, false, false);
  gazeBlink = true;
  lastBlink = 0;
}

void gazeOk() {
  stopGazeBlink();
  lcdShow("Good! Keep it", "   up...");
}

void doShutter() {
  stopGazeBlink();
  lcdShow("   Cheese!", "");
  shutter();
  setLeds(false, false, false);
}

void processing() {
  lcdShow("Processing...", "Please wait");
  setLeds(false, true, false);
}

void done() {
  lcdShow("Done!", "Scan the QR!");
  setLeds(false, false, true);
  doneMelody();
}

void error(const char *text) {
  stopGazeBlink();
  lcdShow("Error", text);
  setLeds(true, false, false);
  tone(PIN_BUZZER, 300, 400);
}

void customLcd(char *arg) {
  char *sep = strchr(arg, '|');
  if (sep != NULL) {
    *sep = '\0';
    lcdShow(arg, sep + 1);
  } else {
    lcdShow(arg, "");
  }
}

void selfTest() {
  lcd.backlight();
  lcdShow("Self test", "LEDs...");
  setLeds(true, false, false);  delay(400);
  setLeds(false, true, false);  delay(400);
  setLeds(false, false, true);  delay(400);
  setLeds(false, false, false);
  lcdShow("Self test", "Shutter sound");
  shutter();
  delay(400);
  lcdShow("Self test", "Press button...");
}

// ---------- Command parser ----------
void handleCommand(char *cmd) {
  char *arg = strchr(cmd, ':');
  if (arg != NULL) {
    *arg = '\0';
    arg++;
  }

  bool ok = true;
  if (strcmp(cmd, "PING") == 0) {
    Serial.println(F("PONG"));
    return;
  } else if (strcmp(cmd, "STATE") == 0 && arg != NULL && strcmp(arg, "SLEEP") == 0) {
    stateSleep();
  } else if (strcmp(cmd, "STATE") == 0 && arg != NULL && strcmp(arg, "IDLE") == 0) {
    stateIdle();
  } else if (strcmp(cmd, "COUNT") == 0 && arg != NULL) {
    countdown(atoi(arg));
  } else if (strcmp(cmd, "GAZE") == 0 && arg != NULL && strcmp(arg, "WARN") == 0) {
    gazeWarn();
  } else if (strcmp(cmd, "GAZE") == 0 && arg != NULL && strcmp(arg, "OK") == 0) {
    gazeOk();
  } else if (strcmp(cmd, "SHUTTER") == 0) {
    doShutter();
  } else if (strcmp(cmd, "PROCESSING") == 0) {
    processing();
  } else if (strcmp(cmd, "DONE") == 0) {
    done();
  } else if (strcmp(cmd, "ERROR") == 0) {
    error(arg != NULL ? arg : "");
  } else if (strcmp(cmd, "LCD") == 0 && arg != NULL) {
    customLcd(arg);
  } else if (strcmp(cmd, "TEST") == 0) {
    selfTest();
  } else {
    ok = false;
  }

  if (arg != NULL) {
    arg[-1] = ':';  // restore the original text for the reply
  }
  Serial.print(ok ? F("ACK:") : F("ERR:UNKNOWN:"));
  Serial.println(cmd);
}

void readSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      rxBuf[rxLen] = '\0';
      if (rxLen > 0) handleCommand(rxBuf);
      rxLen = 0;
    } else if (rxLen < sizeof(rxBuf) - 1) {
      rxBuf[rxLen++] = c;
    }
  }
}

void readButton() {
  int reading = digitalRead(PIN_BUTTON);
  unsigned long now = millis();
  if (reading != lastReading) {
    lastChange = now;
    lastReading = reading;
  }
  if (now - lastChange > 30 && reading != buttonState) {
    buttonState = reading;
    if (buttonState == LOW && now - lastPress > 1000) {
      lastPress = now;
      Serial.println(F("BTN:START"));
      tone(PIN_BUZZER, 1500, 50);
    }
  }
}

void updateBlink() {
  if (!gazeBlink) return;
  unsigned long now = millis();
  if (now - lastBlink >= 250) {
    lastBlink = now;
    blinkOn = !blinkOn;
    digitalWrite(PIN_LED_RED, blinkOn ? HIGH : LOW);
  }
}

// ---------- Main ----------
void setup() {
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_LED_YELLOW, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  Serial.begin(BAUD);

  // If the LCD is missing or miswired, I2C can block forever and the whole booth stops.
  // With a timeout the LCD calls just fail and LEDs, buzzer and button keep working.
  Wire.begin();
  Wire.setWireTimeout(3000, true);   // 3 ms, reset the I2C bus on timeout
  Wire.beginTransmission(0x3F);
  bool at3F = (Wire.endTransmission() == 0);
  Wire.beginTransmission(0x27);
  bool at27 = (Wire.endTransmission() == 0);
  lcdp = (at3F && !at27) ? &lcd3F : &lcd27;
  lcd.init();
  lcd.backlight();
  if (!at3F && !at27) {
    Serial.println(F("WARN:LCD_NOT_FOUND"));
  }
  Wire.clearWireTimeoutFlag();

  stateIdle();
  Serial.println(F("READY"));
}

void loop() {
  readSerial();
  readButton();
  updateBlink();
}
