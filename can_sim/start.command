#!/bin/zsh
cd "$(dirname "$0")" || exit 1
ADB="$HOME/Library/Android/sdk/platform-tools/adb"
if [[ -x "$ADB" ]]; then
  for device in $("$ADB" devices | awk 'NR>1 && $2=="device" {print $1}'); do
    "$ADB" -s "$device" reverse tcp:8767 tcp:8767
  done
fi
python3 server.py
