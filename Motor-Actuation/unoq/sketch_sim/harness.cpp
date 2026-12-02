// Simulates sketch.ino on a PC. Run with ./run.sh
#include "Arduino_RouterBridge.h"
#include <cstdio>
bool sim_real_time = false;
uint64_t sim_us = 0;
std::mutex pin_mutex;
std::map<int, int> pin_level;
std::map<int, std::vector<uint64_t>> rising;
void setup(); void serviceStep(); String motor_cmd(String); extern k_mutex motionLock;
static std::string cmd(const char *c) { return motor_cmd(String(c)).s; }
static int fails = 0;
#define CHECK(c, msg) do { if (!(c)) { printf("FAIL: %s\n", msg); fails++; } } while (0)
static bool idle() { return cmd("status").rfind("ok 0", 0) == 0; }
static void sim_until_idle(uint64_t limit_us) {           // simulated clock, no threads
  for (uint64_t end = sim_us + limit_us; sim_us < end && !idle(); sim_us += 2) {
    k_mutex_lock(&motionLock, 0); serviceStep(); k_mutex_unlock(&motionLock);
  }
}
static size_t pulses(int pin) { std::lock_guard<std::mutex> g(pin_mutex); return rising[pin].size(); }
static double min_interval_us(int pin) {
  std::lock_guard<std::mutex> g(pin_mutex);
  auto &r = rising[pin]; double m = 1e18;
  for (size_t i = 1; i < r.size(); i++) m = std::min(m, (double)(r[i] - r[i - 1]));
  return m;
}
static double span_s(int pin) { std::lock_guard<std::mutex> g(pin_mutex); if (rising[pin].empty()) return 0; return (rising[pin].back() - rising[pin].front()) / 1e6; }

int main() {
  setup();
  printf("-- simulated clock\n");
  CHECK(cmd("move 100 0 1000 4000 1").rfind("err", 0) == 0, "move while disabled rejected");
  cmd("en 0 1"); cmd("en 1 1");
  CHECK(cmd("move 8000 2000 4000 16000 1") == "ok", "move accepted");
  CHECK(cmd("move 1 1 1 1 1") == "err busy", "busy rejected");
  sim_until_idle(20000000);
  std::string st = cmd("status");
  printf("status after move: %s\n", st.c_str());
  CHECK(st.rfind("ok 0 8000 2000", 0) == 0, "positions 8000/2000");
  CHECK(pulses(2) == 8000 && pulses(5) == 2000, "pulse counts match");
  printf("a: %zu pulses over %.3f s, min interval %.0f us; b: %zu over %.3f s\n",
         pulses(2), span_s(2), min_interval_us(2), pulses(5), span_s(5));
  CHECK(min_interval_us(2) >= 1e6 / 4000 - 3, "a never exceeds max speed");
  CHECK(fabs(span_s(2) - span_s(5)) < 0.05, "both finish together");
  CHECK(fabs(span_s(2) - 2.25) < 0.05, "duration ~2.25 s");
  CHECK(cmd("move 0 0 4000 16000 1") == "ok", "return move");
  CHECK(pin_level[3] == 0 && pin_level[6] == 0, "DIR low for negative moves");
  sim_until_idle(20000000);
  CHECK(cmd("status").rfind("ok 0 0 0", 0) == 0, "back at 0");
  { std::lock_guard<std::mutex> g(pin_mutex); rising.clear(); }
  cmd("move 40000 40000 4000 16000 1");
  while (pulses(2) < 5000) { k_mutex_lock(&motionLock, 0); serviceStep(); k_mutex_unlock(&motionLock); sim_us += 2; }
  cmd("stop");
  sim_until_idle(20000000);
  long pa = atol(cmd("status").c_str() + 5);
  printf("stopped at %ld (stop sent at 5000; decel from 4000 sps @16000 needs ~500)\n", pa);
  CHECK(pa > 5000 && pa < 5600, "decelerated stop distance");
  CHECK(cmd("setpos 0 0") == "ok" && cmd("setpos 1 0") == "ok", "setpos");
  CHECK(cmd("bogus").rfind("err", 0) == 0 && cmd("move 1 2").rfind("err", 0) == 0, "errors reported");

  printf("-- real time, step thread running, commands from another thread\n");
  sim_real_time = true;
  { std::lock_guard<std::mutex> g(pin_mutex); rising.clear(); }
  setup();                                     // starts the step thread (and disables drivers)
  cmd("en 0 1"); cmd("en 1 1");
  CHECK(cmd("move 8000 2000 4000 16000 1") == "ok", "threaded move accepted");
  int polls = 0;
  while (!idle()) { polls++; std::this_thread::sleep_for(std::chrono::milliseconds(20)); }
  st = cmd("status");
  printf("status: %s  (%d status polls during the move)\n", st.c_str(), polls);
  CHECK(st.rfind("ok 0 8000 2000", 0) == 0, "threaded positions 8000/2000");
  CHECK(pulses(2) == 8000 && pulses(5) == 2000, "threaded pulse counts");
  printf("a: over %.3f s, min interval %.0f us, max late %s us\n", span_s(2), min_interval_us(2),
         st.substr(st.rfind(' ') + 1).c_str());
  CHECK(min_interval_us(2) >= 1e6 / 4000 - 50, "threaded speed limit (allowing timing jitter)");
  CHECK(fabs(span_s(2) - 2.25) < 0.1, "threaded duration ~2.25 s");
  cmd("move 0 0 4000 16000 1");
  std::this_thread::sleep_for(std::chrono::milliseconds(800));
  cmd("stop");
  while (!idle()) std::this_thread::sleep_for(std::chrono::milliseconds(5));
  printf("threaded stop mid-move left a at %s\n", cmd("status").c_str());
  CHECK(atol(cmd("status").c_str() + 5) > 0, "threaded stop before reaching target");

  printf(fails ? "%d FAILURES\n" : "all sketch checks passed\n", fails);
  return fails != 0;
}
