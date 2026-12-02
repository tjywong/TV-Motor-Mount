// Host stub of the Arduino API, Zephyr kernel calls and Bridge, for running sketch.ino on a PC.
// sim_real_time = false: micros() is a simulated clock the harness advances.
// sim_real_time = true:  micros() is the real clock and k_thread_create starts a real thread.
#pragma once
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define UPDATE_THREAD_PRIORITY 5
#define K_FOREVER 0
#define K_NO_WAIT 0
struct String {
  std::string s;
  String(const char *c = "") : s(c) {}
  String(const std::string &x) : s(x) {}
  String(long v) : s(std::to_string(v)) {}
  String(int v) : s(std::to_string(v)) {}
  String &operator+=(const String &o) { s += o.s; return *this; }
  String &operator+=(const char *o) { s += o; return *this; }
  friend String operator+(String a, const String &b) { a.s += b.s; return a; }
  friend String operator+(String a, const char *b) { a.s += b; return a; }
  void toCharArray(char *buf, unsigned n) { strncpy(buf, s.c_str(), n - 1); buf[n - 1] = 0; }
};
extern bool sim_real_time;
extern uint64_t sim_us;
extern std::mutex pin_mutex;
extern std::map<int, int> pin_level;
extern std::map<int, std::vector<uint64_t>> rising;
inline uint32_t micros() {
  if (!sim_real_time) return (uint32_t)sim_us;
  static auto t0 = std::chrono::steady_clock::now();
  return (uint32_t)std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0).count();
}
inline void delayMicroseconds(unsigned d) {
  if (sim_real_time) std::this_thread::sleep_for(std::chrono::microseconds(d)); else sim_us += d;
}
inline void pinMode(int, int) {}
inline void digitalWrite(int p, int v) {
  std::lock_guard<std::mutex> g(pin_mutex);
  if (v && !pin_level[p]) rising[p].push_back(micros());
  pin_level[p] = v;
}
inline int digitalRead(int p) { std::lock_guard<std::mutex> g(pin_mutex); return pin_level.count(p) ? pin_level[p] : 1; }
// Zephyr kernel stubs
struct k_mutex { std::mutex m; };
typedef int k_thread_stack_t;
typedef int k_tid_t;
struct k_thread {};
inline void k_mutex_init(k_mutex *) {}
inline int k_mutex_lock(k_mutex *m, int) { m->m.lock(); return 0; }
inline int k_mutex_unlock(k_mutex *m) { m->m.unlock(); return 0; }
inline void k_msleep(int ms) { if (sim_real_time) std::this_thread::sleep_for(std::chrono::milliseconds(ms)); else sim_us += 1000 * ms; }
inline k_thread_stack_t *k_thread_stack_alloc(size_t, int) { static int s; return &s; }
inline k_tid_t k_thread_create(k_thread *, k_thread_stack_t *, size_t, void (*fn)(void *, void *, void *),
                               void *, void *, void *, int, int, int) {
  if (sim_real_time) std::thread([fn] { fn(nullptr, nullptr, nullptr); }).detach();
  return 1;
}
inline void k_thread_name_set(k_tid_t, const char *) {}
struct BridgeT { void begin() {} template <class F> void provide(const char *, F) {} } inline Bridge;
