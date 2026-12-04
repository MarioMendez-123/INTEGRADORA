// Herramienta de ID para los M0601 (mismo bus y pines que firmware/motor_control).
// No manda ninguna orden de movimiento. Órdenes por USB a 115200, una por línea:
//   BUSCAR   pregunta a los ID 1..10 y dice cuáles contestan
//   LEER n   pregunta al ID n y muestra la respuesta en hex
//   ID n     pone el ID n al motor que esté en el bus (CON UN SOLO MOTOR CONECTADO) y lo confirma
// El formato de las tramas viene del DDSM115 (sim/nucleo/m0601.py); que el M0601 sea igual NO está verificado.
#include <Arduino.h>

static const int PIN_DE = 4, PIN_RX = 16, PIN_TX = 17;   // guía rev. 3.21 / 3.29
HardwareSerial bus(2);

static uint8_t crc8maxim(const uint8_t* d, int n) {
  uint8_t crc = 0;
  for (int i = 0; i < n; i++) {
    crc ^= d[i];
    for (int b = 0; b < 8; b++) crc = (crc & 1) ? (uint8_t)((crc >> 1) ^ 0x8C) : (uint8_t)(crc >> 1);
  }
  return crc;
}

static void mandar(const uint8_t* t) {
  while (bus.available()) bus.read();
  digitalWrite(PIN_DE, HIGH);
  bus.write(t, 10);
  bus.flush();
  digitalWrite(PIN_DE, LOW);
}

static int recibir(uint8_t* r, unsigned long ms) {
  int n = 0;
  unsigned long t0 = millis();
  while (n < 10 && millis() - t0 < ms) {
    if (bus.available()) r[n++] = (uint8_t)bus.read(); else delayMicroseconds(100);
  }
  return n;
}

static void hex(const uint8_t* d, int n) {
  for (int i = 0; i < n; i++) Serial.printf("%02X ", d[i]);
}

// Consulta (0x74): no mueve nada. Devuelve true si contesta con su ID y CRC correcto.
static bool consultar(uint8_t id, bool detalle) {
  uint8_t t[10] = {id, 0x74, 0, 0, 0, 0, 0, 0, 0, 0};
  t[9] = crc8maxim(t, 9);
  mandar(t);
  uint8_t r[10];
  int n = recibir(r, 20);
  bool ok = n == 10 && r[0] == id && crc8maxim(r, 9) == r[9];
  if (detalle) {
    Serial.printf("ID %d -> ", id);
    if (n == 0) Serial.print("sin respuesta");
    else { hex(r, n); Serial.print(ok ? "(OK)" : "(llegó algo, pero mal formado)"); }
    if (ok) Serial.printf("  modo=%d rpm=%d error=0x%02X", r[1], (int16_t)((r[4] << 8) | r[5]), r[8]);
    Serial.println();
  }
  return ok;
}

static void buscar() {
  int hallados = 0;
  for (int id = 1; id <= 10; id++) {
    if (consultar(id, false)) { consultar(id, true); hallados++; }
    delay(5);
  }
  Serial.printf("BUSCAR: %d motor(es) contestaron\n", hallados);
}

static void ponerId(int id) {
  uint8_t t[10] = {0xAA, 0x55, 0x53, (uint8_t)id, 0, 0, 0, 0, 0, 0};
  for (int i = 0; i < 5; i++) { mandar(t); delay(20); }   // la guía del DDSM115 pide mandarlo 5 veces
  delay(100);
  Serial.printf("ID: mandado AA 55 53 %02X (5 veces). Confirmando...\n", id);
  if (consultar(id, true)) Serial.printf("ID: el motor ya contesta como ID %d\n", id);
  else Serial.println("ID: NO contesta con ese ID. Revisa A/B, 18 V y que haya un solo motor.");
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_DE, OUTPUT);
  digitalWrite(PIN_DE, LOW);
  bus.begin(115200, SERIAL_8N1, PIN_RX, PIN_TX);
  delay(300);
  Serial.println("M0601_ID listo. Ordenes: BUSCAR | LEER n | ID n (un solo motor en el bus)");
}

void loop() {
  if (!Serial.available()) return;
  String l = Serial.readStringUntil('\n');
  l.trim();
  l.toUpperCase();
  if (l == "BUSCAR") buscar();
  else if (l.startsWith("LEER ")) consultar(l.substring(5).toInt(), true);
  else if (l.startsWith("ID ")) {
    int id = l.substring(3).toInt();
    if (id < 1 || id > 10) Serial.println("ID: usa un numero de 1 a 10");
    else ponerId(id);
  } else if (l.length()) Serial.println("? Ordenes: BUSCAR | LEER n | ID n");
}
