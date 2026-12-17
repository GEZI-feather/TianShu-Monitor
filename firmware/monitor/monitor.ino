// SPDX-License-Identifier: GPL-3.0-only
#include <Arduino.h>
#include "driver/uart.h"
#include "esp_random.h"
#include "crsf.h"

static Decoder rx;
static constexpr uart_port_t port = UART_NUM_1;
static uint32_t bootId, lastReport;
static int speed = 420000;
static bool ready;
static char command[32];
static unsigned pos;

static void configure(int baud) {
  ready = uart_set_baudrate(port, baud) == ESP_OK && uart_flush_input(port) == ESP_OK;
  speed = baud;
  rx = Decoder();
  bootId = esp_random();
}

void setup() {
  Serial.begin(115200);
  uart_config_t c = {};
  c.baud_rate = speed;
  c.data_bits = UART_DATA_8_BITS;
  c.parity = UART_PARITY_DISABLE;
  c.stop_bits = UART_STOP_BITS_1;
  c.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
  c.source_clk = UART_SCLK_DEFAULT;
  bootId = esp_random();
  ready = uart_param_config(port, &c) == ESP_OK &&
          uart_set_pin(port, UART_PIN_NO_CHANGE, 18, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) == ESP_OK &&
          uart_driver_install(port, 4096, 0, 0, nullptr, 0) == ESP_OK;
}

static void report(uint32_t now) {
  rx.expire(now);
  const Stats& s = rx.stats;
  const bool valid = ready && s.valid && now - s.at < 3000;
  const bool present = ready && rx.validFrames && now - rx.lastSeen < 3000;
  Serial.printf("{\"v\":1,\"boot\":%lu,\"ms\":%lu,\"seq\":%lu,\"baud\":%d,"
                "\"ready\":%d,\"present\":%d,\"channels\":%d,\"crc_errors\":%lu,\"valid\":%d",
                (unsigned long)bootId,(unsigned long)now,(unsigned long)s.seq,speed,ready,present,
                int(rx.channelCount),
                (unsigned long)rx.crcErrors,valid);
  if (valid)
    Serial.printf(",\"age_ms\":%lu,\"dbm\":%d,\"lq_pct\":%d,\"snr_db\":%d",
                  (unsigned long)(now - s.at),s.dbm,s.quality,s.snr);
  Serial.println("}");
}

void loop() {
  uint8_t bytes[256];
  int n = ready ? uart_read_bytes(port, bytes, sizeof(bytes), 0) : 0;
  uint32_t now = millis();
  if (now < lastReport) {
    rx = Decoder();
    bootId = esp_random();
    lastReport = now;
  }
  for (int i=0; i<n; ++i) rx.feed(bytes[i], now);
  for (int budget=32; budget && Serial.available(); --budget) {
    int ch = Serial.read();
    if (ch == '\n') {
      if (pos < sizeof(command)) {
        command[pos] = 0;
        if (ready && !strcmp(command,"BAUD 416666")) configure(416666);
        if (ready && !strcmp(command,"BAUD 420000")) configure(420000);
        if (!strcmp(command,"STATUS")) report(now);
      }
      pos = 0;
    } else if (ch == 0) {
      pos = sizeof(command);
    } else if (ch != '\r' && pos < sizeof(command)) {
      command[pos++] = ch;
    }
  }
  if (now - lastReport >= 250) {
    lastReport = now;
    report(now);
  }
  delay(1);
}
