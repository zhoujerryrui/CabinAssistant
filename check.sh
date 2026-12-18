#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export CABIN_ONLINE=0
unset MYSQL_HOST REDIS_URL
py="${PYTHON:-.venv/bin/python}"
"$py" -m unittest discover -s server -v
"$py" -m unittest discover -s can_sim -v
j=app/src/main/java/com/carcontrol/demo
mkdir -p build/qa
javac -encoding UTF-8 -d build/qa "$j"/{VehicleState,VehicleGateway,MockVehicleEngine,MockVehicleGateway,CabinPlan}.java tests/async/android/os/*.java tests/async/AsyncTest.java tests/*.java
for t in StateTest EngineTest AsyncTest CabinPlanTest; do
  java -cp build/qa "$t"
done
