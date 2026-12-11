// Firmware del ESP32 del carrito Aether: ejecuta las órdenes de la Jetson (DRV, TRN, APR, MAN), hace la
// odometría, cuida los obstáculos y el paro, y reporta por USB. El MISMO archivo compila para:
//   pio run -e esp32dev -t upload   -> el ESP32 real
//   pio run -e native               -> la PC conectada al simulador (necesita gcc)
//
// Protocolo (líneas de texto, 115200 baud):
//   Jetson -> ESP32:  HB | STOP | VMAX v | RES | REARME | DRV id dist v rumbo | TRN id rumbo wmax
//                     APR id dist v frente_cm [esperado_cm] | MAN vIzq vDer
//   ESP32 -> Jetson:  ODO t_ms sIzq sDer rumbo vIzq vDer | MOT rpmIzq rpmDer freno | RNG frente izq der pila
//                     PWR bateria_mV paro_mV | EVT id DONE|BLOCKED mm|CLEAR|FAULT motivo|REARMADO
// (MOT, PWR, MAN y el 5.º parámetro de APR son propuestas nuevas; falta que la Jetson real las adopte.)
//
// Torre (5-dic-2026, pedido por Mario: elevador y empujador SIN finales de carrera):
//   Jetson -> ESP32:  TORQUE id 1|0 | CERO id ELEV|EMP [altura_m] | ELEV id altura_m [v_m/s] | EMP id pos_m [v_m/s]
//                     JOG id ELEV|EMP mm [v_mm/s] | UNA id ARRIBA|ABAJO|grados
//   ESP32 -> Jetson:  TWR elev_mm emp_mm ceroE ceroP en una | EVT id DONE torque|suelto|cero|elev|emp|jog|una|stop
//                     EVT id FAULT sin_cero|empujador_fuera|elevador_moviendose|empujador_moviendose|una_abajo|fuera_de_rango
//                                  |ocupado|muy_largo|eje_desconocido
// Sin finales, el ESP32 no sabe dónde está la torre: la persona la lleva abajo/atrás (JOG) y declara ese punto con CERO.
// Desde ahí cuenta pasos (lazo abierto): si un motor pierde pasos, la posición queda mal y nadie lo detecta.
#include <Adafruit_BNO055.h>
#include <Arduino.h>
#include <VL53L0X.h>
#include <Wire.h>
#ifndef SIM_NATIVO
#define TORRE 1                                    // el entorno native (simulador) todavía no emula FastAccelStepper
#include <FastAccelStepper.h>
#endif
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// ------------------------------------------------------------------ pines (guía rev. 3.21; no cambiaron desde la 3.17c)
static const int PIN_DE = 4, PIN_RX = 16, PIN_TX = 17, PIN_PARO = 34, PIN_BAT = 39;
static const int XSHUT[3] = {32, 33, 15};          // frente, izquierdo, derecho

// ------------------------------------------------------------------ constantes (medir en el carrito real)
static const float R_RUEDA = 0.051f, VIA = 0.259f;
// 3-dic-2026, medido con las ruedas en el aire: con el mismo +rpm la izquierda avanza y la derecha retrocede
// (los dos M0601 giran como si fueran del mismo lado). El signo del motor derecho se invierte aquí, al mandar y al leer.
// 7-dic-2026 (Mario, con el ESP32 nuevo: "izquierda es derecha y derecha es izquierda"; adelante ya iba bien):
// la rueda izquierda es el ID 1 y la derecha el ID 2. El signo invertido se queda con el motor ID 1 (así adelante no cambia).
static const int SIGNO_IZQ = -1, SIGNO_DER = 1;
static const uint8_t ID_IZQ = 1, ID_DER = 2;
static const float RPM_A_RADS = 2.0f * PI / 60.0f;
static const float CICLO_S = 0.02f;                // 50 Hz: los M0601 sueltan la rueda si llegan menos tramas
static const float LATIDO_MAX_S = 1.0f;
static const int MARGEN_ESPERADO_MM = 450;         // las bocas de las guías en V quedan hasta ~40 cm antes de la estación y el sensor las ve
static const int REFLEJO_MM = 400;                 // frena si el sensor frontal ve algo más cerca
static const float TOLERANCIA_DIST = 0.003f;
static const int PARO_MV_PRESIONADO = 1000;
// 4-dic-2026: rampa de velocidad de las ruedas (antes saltaban de golpe y frenaban con 0xFF a cualquier velocidad).
// El freno del M0601 (0xFF) solo se pone cuando la rampa ya llegó a 0, para sostener la rueda. El paro NO pasa por
// aquí: corta la energía con el relé. De 0.35 m/s a 0: 0.6 s y ~10 cm (el reflejo frena a 40 cm del obstáculo).
static const float A_ACEL = 0.5f, A_FRENO = 0.6f;  // m/s² (a ajustar en el carrito real)

static HardwareSerial bus(2);
static VL53L0X vl[3], pila;
static Adafruit_BNO055 bno(55, 0x28);

// ------------------------------------------------------------------ estado
struct Prim {
  char tipo = 0;                                   // 'D', 'T', 'A', 'M' o 0 si no hay
  int id = 0;
  float dist = 0, v = 0, rumbo = 0, wmax = 0.6f, frente = 0, esperado = 0, s0 = 0, tLento = 0, vL = 0, vR = 0, hasta = 0;
};
static Prim prim;
static float sIzq = 0, sDer = 0, vmax = 0.35f;
static float vRampaIzq = 0, vRampaDer = 0;         // lo que de verdad se manda, después de la rampa
static int rpmIzq = 0, rpmDer = 0, objIzq = 0, objDer = 0;
static bool falla = false, bloqueado = false, sensoresOk = false, imuOk = false;
static float tHb = -1e9f, tCiclo = 0, tOdo = 0, tRng = 0, tPwr = 0;
static uint16_t rng[4] = {8190, 8190, 8190, 8190};  // frente, izquierdo, derecho, pila
static int turno = 0;
static char linea[96];
static int nLinea = 0;

static float ahora() { return millis() / 1000.0f; }
static float angDif(float a, float b) { float d = a - b; while (d > 180) d -= 360; while (d < -180) d += 360; return d; }

static uint8_t crc8maxim(const uint8_t* d, int n) {   // CRC-8/MAXIM: "123456789" da 0xA1
  uint8_t crc = 0;
  for (int i = 0; i < n; i++) {
    crc ^= d[i];
    for (int b = 0; b < 8; b++) crc = (crc & 1) ? (uint8_t)((crc >> 1) ^ 0x8C) : (uint8_t)(crc >> 1);
  }
  return crc;
}

// Manda una trama al M0601 y lee su respuesta. Devuelve false si no contesta o llega corrupta.
static bool intercambiar(uint8_t id, int16_t rpm, bool frenar, int& rpmLeido) {
  uint8_t t[10] = {id, 0x64, (uint8_t)(rpm >> 8), (uint8_t)rpm, 0, 0, 0, (uint8_t)(frenar ? 0xFF : 0x00), 0, 0};
  t[9] = crc8maxim(t, 9);
  while (bus.available()) bus.read();
  digitalWrite(PIN_DE, HIGH);                      // el MAX485 habla
  bus.write(t, 10);
  bus.flush();
  digitalWrite(PIN_DE, LOW);                       // y escucha
  uint8_t r[10];
  int n = 0;
  unsigned long t0 = millis();
  while (n < 10 && millis() - t0 < 6) {
    if (bus.available()) r[n++] = (uint8_t)bus.read(); else delayMicroseconds(100);
  }
  if (n < 10 || r[0] != id || crc8maxim(r, 9) != r[9]) return false;
  rpmLeido = (int16_t)((r[4] << 8) | r[5]);        // respuesta: ID modo iH iL vH vL pH pL err CRC
  return true;
}

static void modoVelocidad(uint8_t id) {
  uint8_t t[10] = {id, 0xA0, 0, 0, 0, 0, 0, 0, 0, 0x02};   // sin CRC: el byte 9 es el modo
  digitalWrite(PIN_DE, HIGH);
  bus.write(t, 10);
  bus.flush();
  digitalWrite(PIN_DE, LOW);
}

static uint16_t leerVl(VL53L0X& s) {
  uint16_t d = s.readRangeContinuousMillimeters();
  return (s.timeoutOccurred() || d > 8190) ? 8190 : d;
}

static bool leerRumbo(float& th) {                 // el BNO055 crece en sentido horario; el mapa, antihorario
  sensors_event_t ev;
  if (!imuOk || !bno.getEvent(&ev)) return false;
  th = angDif(-ev.orientation.x, 0);
  return true;
}

static void terminar(const char* evento) {
  if (prim.tipo) Serial.printf("EVT %d %s\n", prim.id, evento);
  else if (strncmp(evento, "FAULT", 5) == 0) Serial.printf("EVT 0 %s\n", evento);
  prim.tipo = 0;
}

#ifdef TORRE
// ------------------------------------------------------------------ torre: elevador (2 NEMA) y empujador (1 NEMA), A4988
// Pines de la placa rev. 3.29: los A4988 #1 y #2 del elevador comparten STEP y DIR; el #3 es el empujador; un solo ENABLE
// (con 10 kΩ a 3.3 V: sueltos mientras arranca el ESP32). Los pulsos los genera FastAccelStepper con el hardware del
// ESP32, así el ciclo de 50 Hz de las ruedas (que espera hasta 6 ms por motor) no los frena.
static const int STEP_E = 25, DIR_E = 26, STEP_P = 27, DIR_P = 14, EN_PASOS = 13;
// Qué nivel de DIR sube el elevador y adelanta el empujador: CALIBRAR con JOG de 5 mm la primera vez y cambiar aquí.
static const bool DIR_SUBIR_ALTO = true, DIR_ADELANTE_ALTO = true;
// Micropaso 1/16 = 3200 pasos/vuelta. Husillo TR8 de 1 entrada: 2 mm/vuelta (A VERIFICAR: si es de 8 mm, poner 400).
static const float PASOS_MM_E = 3200.0f / 2.0f;
static const float PASOS_MM_P = 3200.0f / (PI * 30.0f);   // piñón m1.5 de 20 dientes (Ø 30 mm): 33.95 pasos/mm
static const float H_CERO_MM = 375.0f, H_MAX_MM = 806.0f; // medido por Mario 6-dic: topes a 37.0 y 81.1 cm del piso, 5 mm de margen en cada uno
static const float EMP_MAX_MM = 280.0f, EMP_DENTRO_MM = 5.0f;   // recorrido medido 290 mm, 5 mm de margen en cada tope
static const float V_E_MAX = 12.0f, A_E = 20.0f;          // mm/s y mm/s²: tope con VMOT a 12 V (modelo del simulador, margen ×2)
static const float V_P_MAX = 80.0f, A_P = 300.0f;
static const float JOG_MAX_MM = 50.0f, V_JOG_E = 5.0f, V_JOG_P = 20.0f;   // movimientos a mano: cortos y lentos

// Uña (servo MG90S de 180° en el carro del empujador, J11): acostada libra el fixture; colgada cae detrás de su travesaño
// trasero y lo jala hacia la torre. PWM de 50 Hz en GPIO 5; 5 V del XL4005, nunca del ESP32. Sin sensor: el ESP32 no sabe
// si la uña llegó, solo espera UNA_ESPERA_S. Ángulos a CALIBRAR con "UNA id <grados>" con el carrito armado.
static const int PIN_UNA = 5;
static const int UNA_ARRIBA_GRADOS = 0, UNA_ABAJO_GRADOS = 90;
static const int UNA_US_0 = 500, UNA_US_180 = 2500;      // ancho de pulso del MG90S en 0° y 180° (típico; revisar)
static const float UNA_ESPERA_S = 0.5f;                  // 90° a ~0.1 s/60° más margen
static int unaGrados = -1;                               // -1 = todavía no se le ha mandado nada (no se sabe dónde está)
static float tUna = 0;

static FastAccelStepperEngine motorPasos;
static FastAccelStepper *elev = nullptr, *emp = nullptr;
static bool ceroE = false, ceroP = false, fuerzaOn = false;
struct TareaTorre { int id = 0; const char* tipo = nullptr; };   // tipo = nullptr si el eje está libre
static TareaTorre tareaE, tareaP, tareaU;
static float tTwr = 0;

static void fuerza(bool si) { fuerzaOn = si; digitalWrite(EN_PASOS, si ? LOW : HIGH); }
static float elevMm() { return H_CERO_MM + elev->getCurrentPosition() / PASOS_MM_E; }
static float empMm() { return emp->getCurrentPosition() / PASOS_MM_P; }

static void arrancarTorre() {
  pinMode(EN_PASOS, OUTPUT);
  fuerza(false);
  motorPasos.init();
  elev = motorPasos.stepperConnectToPin(STEP_E);
  emp = motorPasos.stepperConnectToPin(STEP_P);
  if (!elev || !emp) { Serial.println("EVT 0 FAULT torre_sin_generador"); return; }
  elev->setDirectionPin(DIR_E, DIR_SUBIR_ALTO);
  emp->setDirectionPin(DIR_P, DIR_ADELANTE_ALTO);
  // La uña no recibe pulsos hasta la primera orden UNA: al encender no se mueve sola (queda floja).
  ledcAttach(PIN_UNA, 50, 16);
  ledcWrite(PIN_UNA, 0);
}

static void moverUna(int grados) {
  uint32_t us = UNA_US_0 + (uint32_t)grados * (UNA_US_180 - UNA_US_0) / 180;
  ledcWrite(PIN_UNA, us * 65535UL / 20000UL);            // periodo de 20 ms, resolución de 16 bits
  unaGrados = grados;
}

// Mueve un eje a una posición en pasos. v y a en mm/s y mm/s².
static void irA(FastAccelStepper* m, float pasosMm, long objetivo, float v, float a) {
  m->setSpeedInHz((uint32_t)(v * pasosMm));
  m->setAcceleration((int32_t)(a * pasosMm));
  m->moveTo(objetivo);
}

static void avisarFin(TareaTorre& t, const char* evento) {
  if (t.tipo) Serial.printf("EVT %d %s\n", t.id, evento);
  t.tipo = nullptr;
}

static void pararTorre(bool enSeco, const char* evento) {
  if (!elev) return;
  if (enSeco) { elev->forceStop(); emp->forceStop(); } else { elev->stopMove(); emp->stopMove(); }
  avisarFin(tareaE, evento);
  avisarFin(tareaP, evento);
}

// Paro: sin pulsos, motores sueltos y ceros perdidos (con el relé abierto los NEMA no tienen fuerza y pudieron moverse).
static void fallaTorre() {
  pararTorre(true, "FAULT paro");
  fuerza(false);
  ceroE = ceroP = false;
}

// Devuelve true si la línea era una orden de la torre (aunque se haya negado).
static bool ordenTorre(char* l) {
  char eje[8] = "";
  int id;
  float a = 0, b = 0;
  if (!elev) return false;
  if (sscanf(l, "TORQUE %d %f", &id, &a) == 2) {
    if (a > 0.5f) { fuerza(true); Serial.printf("EVT %d DONE torque\n", id); return true; }
    pararTorre(true, "DONE stop");
    fuerza(false);
    ceroE = ceroP = false;                         // sueltos se pueden mover a mano: lo contado ya no vale
    Serial.printf("EVT %d DONE suelto\n", id);
    return true;
  }
  int n = sscanf(l, "CERO %d %7s %f", &id, eje, &a);
  if (n >= 2) {
    bool esE = strcmp(eje, "ELEV") == 0 || strcmp(eje, "TODO") == 0, esP = strcmp(eje, "EMP") == 0 || strcmp(eje, "TODO") == 0;
    if (!esE && !esP) { Serial.printf("EVT %d FAULT eje_desconocido\n", id); return true; }
    if ((esE && tareaE.tipo) || (esP && tareaP.tipo)) { Serial.printf("EVT %d FAULT ocupado\n", id); return true; }
    float h = (n == 3 && esE) ? a * 1000 : H_CERO_MM;   // la altura medida con flexómetro, si se da; si no, abajo del todo
    if (esE && (h < H_CERO_MM || h > H_MAX_MM)) { Serial.printf("EVT %d FAULT fuera_de_rango\n", id); return true; }
    fuerza(true);                                  // con fuerza: que no se mueva después de declarar el cero
    if (esE) { elev->setCurrentPosition(lroundf((h - H_CERO_MM) * PASOS_MM_E)); ceroE = true; }
    if (esP) { emp->setCurrentPosition(0); ceroP = true; }
    Serial.printf("EVT %d DONE cero\n", id);
    return true;
  }
  if (sscanf(l, "JOG %d %7s %f %f", &id, eje, &a, &b) >= 3) {
    bool esE = strcmp(eje, "ELEV") == 0;
    if (!esE && strcmp(eje, "EMP") != 0) { Serial.printf("EVT %d FAULT eje_desconocido\n", id); return true; }
    if (fabsf(a) > JOG_MAX_MM) { Serial.printf("EVT %d FAULT muy_largo\n", id); return true; }
    TareaTorre& t = esE ? tareaE : tareaP;
    if (t.tipo) { Serial.printf("EVT %d FAULT ocupado\n", id); return true; }
    FastAccelStepper* m = esE ? elev : emp;
    float ppm = esE ? PASOS_MM_E : PASOS_MM_P, vMax = esE ? V_JOG_E : V_JOG_P;
    float v = (b > 0 && b < vMax) ? b : vMax;
    long objetivo = m->getCurrentPosition() + lroundf(a * ppm);
    float destino = esE ? H_CERO_MM + objetivo / ppm : objetivo / ppm;   // con cero, el JOG tampoco sale del rango
    if ((esE && ceroE && (destino < H_CERO_MM || destino > H_MAX_MM)) || (!esE && ceroP && (destino < 0 || destino > EMP_MAX_MM))) {
      Serial.printf("EVT %d FAULT fuera_de_rango\n", id);
      return true;
    }
    fuerza(true);
    irA(m, ppm, objetivo, v, esE ? A_E : A_P);
    t.id = id; t.tipo = "DONE jog";
    return true;
  }
  if (sscanf(l, "UNA %d %7s", &id, eje) == 2) {
    int g = strcmp(eje, "ARRIBA") == 0 ? UNA_ARRIBA_GRADOS : strcmp(eje, "ABAJO") == 0 ? UNA_ABAJO_GRADOS : atoi(eje);
    bool numero = eje[0] >= '0' && eje[0] <= '9';
    if (!numero && strcmp(eje, "ARRIBA") != 0 && strcmp(eje, "ABAJO") != 0) Serial.printf("EVT %d FAULT eje_desconocido\n", id);
    else if (g < 0 || g > 180) Serial.printf("EVT %d FAULT fuera_de_rango\n", id);
    else if (tareaU.tipo) Serial.printf("EVT %d FAULT ocupado\n", id);
    else if (tareaP.tipo) Serial.printf("EVT %d FAULT empujador_moviendose\n", id);   // podría pegarle al travesaño
    else if (tareaE.tipo) Serial.printf("EVT %d FAULT elevador_moviendose\n", id);
    else { moverUna(g); tUna = ahora(); tareaU.id = id; tareaU.tipo = "DONE una"; }
    return true;
  }
  if (sscanf(l, "ELEV %d %f %f", &id, &a, &b) >= 2) {
    float h = a * 1000, v = (b > 0 && b * 1000 < V_E_MAX) ? b * 1000 : V_E_MAX;
    if (tareaE.tipo) Serial.printf("EVT %d FAULT ocupado\n", id);
    else if (!ceroE) Serial.printf("EVT %d FAULT sin_cero\n", id);
    else if (!ceroP || tareaP.tipo || empMm() > EMP_DENTRO_MM) Serial.printf("EVT %d FAULT empujador_fuera\n", id);  // chocaría con la pila
    else if (unaGrados < 0 || abs(unaGrados - UNA_ARRIBA_GRADOS) > 10 || tareaU.tipo) Serial.printf("EVT %d FAULT una_abajo\n", id);   // colgada o sin posición conocida atoraría la pila: antes, UNA id ARRIBA
    else if (h < H_CERO_MM || h > H_MAX_MM) Serial.printf("EVT %d FAULT fuera_de_rango\n", id);
    else { fuerza(true); irA(elev, PASOS_MM_E, lroundf((h - H_CERO_MM) * PASOS_MM_E), v, A_E); tareaE.id = id; tareaE.tipo = "DONE elev"; }
    return true;
  }
  if (sscanf(l, "EMP %d %f %f", &id, &a, &b) >= 2) {
    float p = a * 1000, v = (b > 0 && b * 1000 < V_P_MAX) ? b * 1000 : V_P_MAX;
    if (tareaP.tipo) Serial.printf("EVT %d FAULT ocupado\n", id);
    else if (!ceroP) Serial.printf("EVT %d FAULT sin_cero\n", id);
    else if (tareaE.tipo) Serial.printf("EVT %d FAULT elevador_moviendose\n", id);
    else if (tareaU.tipo) Serial.printf("EVT %d FAULT ocupado\n", id);
    else if (p < 0 || p > EMP_MAX_MM) Serial.printf("EVT %d FAULT fuera_de_rango\n", id);
    else { fuerza(true); irA(emp, PASOS_MM_P, lroundf(p * PASOS_MM_P), v, A_P); tareaP.id = id; tareaP.tipo = "DONE emp"; }
    return true;
  }
  return false;
}

static void cicloTorre(float t) {
  if (!elev) return;
  if (tareaE.tipo && !elev->isRunning()) avisarFin(tareaE, tareaE.tipo);
  if (tareaP.tipo && !emp->isRunning()) avisarFin(tareaP, tareaP.tipo);
  if (tareaU.tipo && t - tUna >= UNA_ESPERA_S) avisarFin(tareaU, tareaU.tipo);
  if (t - tTwr >= 0.2f) {
    tTwr = t;
    char e[16] = "-1", p[16] = "-1";
    if (ceroE) snprintf(e, sizeof e, "%.1f", elevMm());
    if (ceroP) snprintf(p, sizeof p, "%.1f", empMm());
    Serial.printf("TWR %s %s %d %d %d %d\n", e, p, ceroE ? 1 : 0, ceroP ? 1 : 0, fuerzaOn ? 1 : 0, unaGrados);
  }
}
#else
static void arrancarTorre() {}
static bool ordenTorre(char*) { return false; }
static void pararTorre(bool, const char*) {}
static void fallaTorre() {}
static void cicloTorre(float) {}
#endif

// ------------------------------------------------------------------ órdenes de la Jetson
static void orden(char* l) {
  tHb = ahora();                                   // cualquier línea cuenta como latido
  float a, b, c, d, e;
  int id;
  float s = (sIzq + sDer) / 2;
  if (strncmp(l, "HB", 2) == 0) return;
  if (strncmp(l, "STOP", 4) == 0) { terminar("DONE stop"); pararTorre(false, "DONE stop"); return; }
  if (sscanf(l, "VMAX %f", &a) == 1) { vmax = a; return; }
  if (strcmp(l, "RES") == 0) { sIzq = sDer = 0; return; }
  if (strncmp(l, "REARME", 6) == 0) {
    if (analogReadMilliVolts(PIN_PARO) > 1500) { falla = false; Serial.println("EVT 0 REARMADO"); }
    else Serial.println("EVT 0 FAULT paro_presionado");
    return;
  }
  if (falla) { if (sscanf(l, "%*s %d", &id) == 1) Serial.printf("EVT %d FAULT falla_paro\n", id); return; }
  if (ordenTorre(l)) return;
  Prim p;
  if (sscanf(l, "DRV %d %f %f %f", &id, &a, &b, &c) == 4) { p.tipo = 'D'; p.id = id; p.dist = a; p.v = b; p.rumbo = c; p.s0 = s; }
  else if (strncmp(l, "TRN", 3) == 0) {
    b = 0.6f;
    if (sscanf(l, "TRN %d %f %f", &id, &a, &b) < 2) return;
    p.tipo = 'T'; p.id = id; p.rumbo = a; p.wmax = b;
  }
  else if (sscanf(l, "APR %d %f %f %f %f", &id, &a, &b, &c, &d) >= 4) {
    e = 0; sscanf(l, "APR %d %f %f %f %f", &id, &a, &b, &c, &e);
    p.tipo = 'A'; p.id = id; p.dist = a; p.v = b; p.frente = c; p.esperado = e; p.s0 = s;
  } else if (sscanf(l, "MAN %f %f", &a, &b) == 2) { p.tipo = 'M'; p.vL = a; p.vR = b; p.hasta = ahora() + 0.3f; }
  else return;
  bloqueado = false;
  prim = p;
}

static void leerUsb() {
  while (Serial.available()) {
    int c = Serial.read();
    if (c == '\n') { linea[nLinea] = 0; if (nLinea) orden(linea); nLinea = 0; }
    else if (c != '\r' && nLinea < (int)sizeof(linea) - 1) linea[nLinea++] = (char)c;
  }
}

// ------------------------------------------------------------------ control: velocidades de rueda (m/s) o freno
static void control(float dt, float& vL, float& vR, bool& frenar) {
  vL = vR = 0; frenar = true;
  float s = (sIzq + sDer) / 2, th;
  float real = fabsf((rpmIzq + rpmDer) / 2.0f * RPM_A_RADS * R_RUEDA);
  if (prim.tipo == 'M') {                          // joystick
    if (ahora() > prim.hasta) { prim.tipo = 0; return; }
    bool adelante = prim.vL + prim.vR > 0;
    if (adelante && rng[0] < REFLEJO_MM) return;   // el reflejo también cuida el manejo a mano
    vL = constrain(prim.vL, -vmax, vmax); vR = constrain(prim.vR, -vmax, vmax); frenar = false;
    return;
  }
  if (!leerRumbo(th)) { terminar("FAULT sin_imu"); return; }
  if (prim.tipo == 'T') {
    float err = angDif(prim.rumbo, th);
    if (fabsf(err) < 0.6f) { terminar("DONE"); return; }
    float w = constrain(0.04f * err, -prim.wmax, prim.wmax);
    float wf = (w < 0 ? -1.0f : 1.0f) * fmaxf(fabsf(w), 0.08f);
    vL = -wf * VIA / 2; vR = wf * VIA / 2; frenar = false;
    return;
  }
  float hecho = fabsf(s - prim.s0), resto = fabsf(prim.dist) - hecho, sig = prim.dist < 0 ? -1.0f : 1.0f;
  if (prim.tipo == 'D') {
    if (resto <= TOLERANCIA_DIST) { terminar("DONE"); return; }
    if (sig > 0) {                                 // reflejo del VL53L0X frontal (solo hacia adelante)
      if (rng[0] < REFLEJO_MM) { if (!bloqueado) Serial.printf("EVT %d BLOCKED %d\n", prim.id, rng[0]); bloqueado = true; }
      else if (bloqueado && rng[0] > 500) { bloqueado = false; Serial.printf("EVT %d CLEAR\n", prim.id); }
      if (bloqueado) return;
    }
    // sin sensor trasero: si manda velocidad y la rueda no avanza, algo la detiene (atascado)
    prim.tLento = (real < 0.01f) ? prim.tLento + dt : 0;
    if (prim.tLento > 1.5f) { terminar("FAULT atascado"); return; }
    float v = sig * fminf(fminf(prim.v, vmax), sqrtf(2 * 0.3f * resto) + 0.02f);
    float w = constrain(0.05f * angDif(prim.rumbo, th), -0.5f, 0.5f);
    vL = v - w * VIA / 2; vR = v + w * VIA / 2; frenar = false;
    return;
  }
  // 'A': acople recto hasta la distancia, hasta que el frontal mida "frente" cm, o hasta los topes
  uint16_t f = rng[0];
  if (resto <= 0 || (prim.frente > 0 && f <= prim.frente * 10)) { terminar("DONE"); return; }
  if (prim.esperado > 0) {                         // algo más cerca de lo que debería estar la estación
    float espMm = (prim.esperado - hecho * 100) * 10;
    if (f < espMm - MARGEN_ESPERADO_MM) { if (!bloqueado) Serial.printf("EVT %d BLOCKED %d\n", prim.id, f); bloqueado = true; }
    else if (bloqueado && f > espMm - MARGEN_ESPERADO_MM + 100) { bloqueado = false; Serial.printf("EVT %d CLEAR\n", prim.id); }
    if (bloqueado) return;
  }
  prim.tLento = (real < 0.01f && hecho > 0.02f) ? prim.tLento + dt : 0;
  if (prim.tLento > 0.4f) { terminar("DONE topes"); return; }
  vL = vR = prim.v; frenar = false;
}

// Lleva (vRampaIzq, vRampaDer) hacia (vL, vR) sin pasar de A_ACEL al acelerar ni de A_FRENO al frenar.
// Las dos ruedas se escalan igual, para que una curva no cambie de forma mientras acelera o frena.
static void rampa(float vL, float vR, float dt) {
  float dL = vL - vRampaIzq, dR = vR - vRampaDer, d = fmaxf(fabsf(dL), fabsf(dR));
  if (d < 1e-6f) { vRampaIzq = vL; vRampaDer = vR; return; }
  bool frena = fmaxf(fabsf(vL), fabsf(vR)) < fmaxf(fabsf(vRampaIzq), fabsf(vRampaDer)) || vL * vRampaIzq < 0 || vR * vRampaDer < 0;
  float k = fminf(1.0f, (frena ? A_FRENO : A_ACEL) * dt / d);
  vRampaIzq += dL * k; vRampaDer += dR * k;
}

// ------------------------------------------------------------------ arranque
void setup() {
  Serial.begin(115200);
  pinMode(PIN_DE, OUTPUT);
  digitalWrite(PIN_DE, LOW);
  bus.begin(115200, SERIAL_8N1, PIN_RX, PIN_TX);
  pinMode(PIN_PARO, INPUT);
  delay(300);
  modoVelocidad(ID_IZQ);
  modoVelocidad(ID_DER);
  Wire.begin(21, 22);
  for (int i = 0; i < 3; i++) { pinMode(XSHUT[i], OUTPUT); digitalWrite(XSHUT[i], LOW); }   // apaga los 3 de obstáculos
  delay(10);
  sensoresOk = pila.init();
  if (sensoresOk) { pila.setAddress(0x33); pila.setTimeout(50); pila.setMeasurementTimingBudget(20000); pila.startContinuous(); }
  for (int i = 0; i < 3; i++) {                    // enciende uno por uno y dale su dirección
    digitalWrite(XSHUT[i], HIGH);
    delay(10);
    bool ok = vl[i].init();
    sensoresOk = sensoresOk && ok;
    if (ok) { vl[i].setAddress(0x30 + i); vl[i].setTimeout(50); vl[i].setMeasurementTimingBudget(20000); vl[i].startContinuous(); }
  }
  imuOk = bno.begin(OPERATION_MODE_IMUPLUS);
  arrancarTorre();
  Serial.printf("ESP32 listo: sensores %s, IMU %s\n", sensoresOk ? "ok" : "CON FALLA", imuOk ? "ok" : "CON FALLA");
}

void loop() {
  leerUsb();
  float t = ahora();
  if (t - tCiclo < CICLO_S) { delay(1); return; }
  float dt = t - tCiclo;
  if (dt > 0.1f) dt = CICLO_S;                     // primer ciclo o pausa larga
  tCiclo = t;

  // sensores: el frontal en cada ciclo y uno de los otros en turno (la lectura continua no bloquea)
  rng[0] = leerVl(vl[0]);
  turno = (turno + 1) % 3;
  if (turno == 0) rng[1] = leerVl(vl[1]); else if (turno == 1) rng[2] = leerVl(vl[2]); else rng[3] = leerVl(pila);

  // paro y latido
  bool paro = analogReadMilliVolts(PIN_PARO) < PARO_MV_PRESIONADO;
  if (paro && !falla) { falla = true; terminar("FAULT paro"); fallaTorre(); }
  if (prim.tipo && prim.tipo != 'M' && t - tHb > LATIDO_MAX_S) terminar("FAULT sin_latido");

  float vL = 0, vR = 0;
  bool frenar = true;
  if (prim.tipo && !falla) control(dt, vL, vR, frenar);
  if (frenar) vL = vR = 0;
  if (falla) vRampaIzq = vRampaDer = 0;            // con el paro el relé ya cortó la energía: no hay nada que suavizar
  else rampa(vL, vR, dt);
  frenar = frenar && vRampaIzq == 0 && vRampaDer == 0;
  objIzq = (int)lroundf(vRampaIzq / (R_RUEDA * RPM_A_RADS));
  objDer = (int)lroundf(vRampaDer / (R_RUEDA * RPM_A_RADS));
  int r;
  if (intercambiar(ID_IZQ, SIGNO_IZQ * objIzq, frenar, r)) rpmIzq = SIGNO_IZQ * r;
  if (intercambiar(ID_DER, SIGNO_DER * objDer, frenar, r)) rpmDer = SIGNO_DER * r;
  sIzq += rpmIzq * RPM_A_RADS * R_RUEDA * dt;
  sDer += rpmDer * RPM_A_RADS * R_RUEDA * dt;

  if (t - tOdo >= 0.1f) {
    tOdo = t;
    float th;
    char thTxt[16];
    if (leerRumbo(th)) snprintf(thTxt, sizeof thTxt, "%.2f", th); else snprintf(thTxt, sizeof thTxt, "nan");
    Serial.printf("ODO %lu %.4f %.4f %s %.3f %.3f\n", (unsigned long)millis(), sIzq, sDer, thTxt, rpmIzq * RPM_A_RADS * R_RUEDA, rpmDer * RPM_A_RADS * R_RUEDA);
    Serial.printf("MOT %d %d %d\n", objIzq, objDer, frenar ? 1 : 0);
  }
  if (t - tRng >= 0.2f) { tRng = t; Serial.printf("RNG %u %u %u %u\n", rng[0], rng[1], rng[2], rng[3]); }
  cicloTorre(t);
  if (t - tPwr >= 0.5f) { tPwr = t; Serial.printf("PWR %lu %lu\n", (unsigned long)(analogReadMilliVolts(PIN_BAT) * 6UL), (unsigned long)analogReadMilliVolts(PIN_PARO)); }
}
