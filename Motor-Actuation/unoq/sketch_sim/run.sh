#!/usr/bin/env bash
# Compile sketch.ino on your computer against stubbed Arduino/Bridge functions and
# simulate moves (step counts, speed limit, sync, stopping). Needs g++ or clang++.
set -euo pipefail
cd "$(dirname "$0")"
${CXX:-c++} -std=c++17 -Wall -I. -include Arduino_RouterBridge.h \
  -x c++ ../scissor_motors/sketch/sketch.ino -x c++ harness.cpp -o /tmp/scissor_sketch_sim
/tmp/scissor_sketch_sim
