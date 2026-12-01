// 부품 점검용 스케치 — 라이브러리 없이 바로 업로드 가능
// 핀 번호는 booth_hw.ino 와 같음. 배선 확인이 끝나면 booth_hw.ino 를 올린다.
//
// 사용법: 업로드 → 도구 > 시리얼 모니터 (115200) → 아래 순서대로 자동 점검
//   1) 빨강 → 노랑 → 초록 LED 가 1초씩 켜짐 (흰색 플래시 LED 는 없어서 뺌) (안 켜지면 LED 방향·저항·GND 확인)
//   2) 부저 "삑-삑-삑" (소리 없으면 + 다리가 D9 인지, 패시브 부저인지 확인)
//   3) I2C 장치 찾기 → LCD 가 있으면 0x27 또는 0x3F 가 나옴 (안 나오면 SDA=A4, SCL=A5, VCC, GND 확인)
//   4) 버튼을 누를 때마다 "버튼 눌림" + 짧은 삑 (10초 동안 확인 후 처음부터 반복)
// 도트 매트릭스는 라이브러리가 필요해서 여기서는 점검하지 않음 → booth_hw.ino 의 TEST 로 확인

#include <Wire.h>

const uint8_t PIN_BUTTON = 2;
const uint8_t PIN_LED_RED = 5;
const uint8_t PIN_LED_YELLOW = 6;
const uint8_t PIN_LED_GREEN = 7;
const uint8_t PIN_BUZZER = 9;

void ledStep(uint8_t pin, const char *name) {
  Serial.print(F("[LED] "));
  Serial.print(name);
  Serial.println(F(" 켜짐"));
  digitalWrite(pin, HIGH);
  delay(1000);
  digitalWrite(pin, LOW);
}

void scanI2C() {
  Serial.println(F("[I2C] 장치 찾는 중..."));
  uint8_t found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.print(F("[I2C] 찾음: 0x"));
      if (addr < 16) Serial.print('0');
      Serial.println(addr, HEX);
      found++;
    }
  }
  if (Wire.getWireTimeoutFlag()) {
    Serial.println(F("[I2C] 응답 없이 막힘 → SDA·SCL이 GND/5V에 닿았거나 LCD 전원이 빠짐. 선 4개 다시 확인"));
    Wire.clearWireTimeoutFlag();
  }
  if (found == 0) {
    Serial.println(F("[I2C] 없음 → LCD 선 4개(SDA=A4, SCL=A5, VCC=5V, GND) 확인"));
  } else {
    Serial.println(F("[I2C] booth_hw.ino 의 LCD_ADDR 를 위 주소로 맞추기 (보통 0x27 또는 0x3F)"));
  }
}

void setup() {
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_LED_YELLOW, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  Serial.begin(115200);
  Wire.begin();
  Wire.setWireTimeout(3000, true);  // LCD 선이 잘못돼도 멈추지 않게
  delay(500);
  Serial.println(F("=== 포토부스 부품 점검 시작 ==="));
}

void loop() {
  ledStep(PIN_LED_RED, "빨강 (D5)");
  ledStep(PIN_LED_YELLOW, "노랑 (D6)");
  ledStep(PIN_LED_GREEN, "초록 (D7)");

  Serial.println(F("[부저] 삑 3번 (D9)"));
  for (uint8_t i = 0; i < 3; i++) {
    tone(PIN_BUZZER, 1000 + i * 500, 150);
    delay(300);
  }

  scanI2C();

  Serial.println(F("[버튼] 10초 동안 버튼을 눌러 보세요 (D2)"));
  unsigned long start = millis();
  int last = HIGH;
  while (millis() - start < 10000) {
    int now = digitalRead(PIN_BUTTON);
    if (now == LOW && last == HIGH) {
      Serial.println(F("[버튼] 눌림"));
      tone(PIN_BUZZER, 1500, 50);
      delay(30);  // 떨림 무시
    }
    last = now;
  }
  Serial.println(F("=== 한 바퀴 끝, 처음부터 다시 ===\n"));
}
