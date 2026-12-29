#!/usr/bin/env bash
# Check a micro:bit through jtS3H, which must be running, with the Node.js of Windows.
usage="usage: microbit-probe.sh uart|gatt <name of the micro:bit, such as zozug> [seconds]"
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ] || { [ "$1" != "uart" ] && [ "$1" != "gatt" ]; } ||
   [[ ! "$2" =~ ^[a-z]{5}$ ]] || [[ ! "${3:-1}" =~ ^[1-9][0-9]*$ ]]; then
    echo "$usage" >&2
    exit 1
fi
folder="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

# Windows cannot follow the repos link, so pass the real path of the module.
if ! ws="$(realpath -e -- "$folder/../../repos/s3h/node_modules/ws")"; then
    echo "Error: The ws module of s3h was not found. Run jtBrickTiles install first." >&2
    exit 1
fi
if ! ws="$(wslpath -w "$ws")" || ! script="$(wslpath -w "$folder/microbit-probe.js")"; then
    echo "Error: Could not convert the paths for Windows." >&2
    exit 1
fi
node="/mnt/c/Program Files/nodejs/node.exe"
if [ ! -f "$node" ]; then
    echo "Error: Node.js for Windows was not found: $node" >&2
    exit 1
fi
"$node" "$script" "$ws" "$@"
