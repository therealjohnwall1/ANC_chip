// spi_campaign.cpp -- standalone budget oracle for the SPI throughput campaign.
//
// Prints the full-Y protocol minimum (6 frames x 96 core cycles = 576) against
// the shortest per-rate sample slot at 25 MHz, using consecutive
// floor(n*CLK/rate) deadlines. run.py cross-checks its own budget math
// against this binary so the 45/50 kHz "unsupported" verdict rests on two
// independent computations, not one script's arithmetic.
//
// Build: g++ -O2 -std=c++17 -o budget_oracle spi_campaign.cpp
// Usage: ./budget_oracle  (prints JSON to stdout)

#include <cstdint>
#include <cstdio>

static const long CLOCK_HZ = 25000000L;
static const long PROTOCOL_MIN_CYCLES = 6 * 24 * 4;  // 6 frames, 24 bits, 4 clk/bit

struct Point {
  long rate;
  int taps;
};

int main() {
  const Point points[] = {{16000, 32}, {20000, 40}, {25000, 50}, {30000, 60},
                          {35000, 70}, {40000, 80}, {45000, 90}, {50000, 100}};
  std::printf("{\"clock_hz\": %ld, \"protocol_min_cycles\": %ld, \"rates\": [",
                CLOCK_HZ, PROTOCOL_MIN_CYCLES);
  // Minimum slot over the first 1024 deadlines (covers every rational phase).
  for (unsigned i = 0; i < sizeof(points) / sizeof(points[0]); i++) {
    long min_slot = CLOCK_HZ / points[i].rate + 2;
    for (long n = 0; n < 1024; n++) {
      long slot =
          ((n + 1) * CLOCK_HZ / points[i].rate) - (n * CLOCK_HZ / points[i].rate);
      if (slot < min_slot) min_slot = slot;
    }
    std::printf("%s{\"rate_hz\": %ld, \"taps\": %d, \"min_slot_cycles\": %ld,"
                " \"supported\": %s}",
                i ? ", " : "", points[i].rate, points[i].taps, min_slot,
                (PROTOCOL_MIN_CYCLES <= min_slot) ? "true" : "false");
  }
  std::printf("]}\n");
  return 0;
}
