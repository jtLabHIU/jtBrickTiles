#!/usr/bin/env bash
# Build and write the programs of the radio check, and run the measurements. See README.md.
folder="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
addon_dir="$(cd -- "$folder/../../.." && pwd -P)"
usage="usage: microbit-radio.sh build|flash check|message
       microbit-radio.sh find|compare|spacing|sweep [options]   (--help shows the options)"

# Convert a path for Windows.
windows_path() {
    local path
    if ! path="$(wslpath -w "$1")" || [ -z "$path" ]; then
        echo "Error: Could not convert the path for Windows: $1" >&2
        return 1
    fi
    printf '%s\n' "$path"
}

# Make one hex for the V1 and the V2 with the command line tool of MakeCode, away from the sources.
build_program() {
    local program="$1" work
    work="$(mktemp -d)" || return 1
    echo "Building $program..."
    if ! cp -R -- "$folder/$program" "$work/" ||
       ! (cd -- "$work/$program" && npx --yes makecode@1.3.6 build) > "$work/log" 2>&1 ||
       [ ! -s "$work/$program/built/binary.hex" ]; then
        cat "$work/log" >&2
        echo "Error: Could not build $program." >&2
        rm -rf -- "$work"
        return 1
    fi
    grep -a -m1 'total bytes' "$work/$program/built/mbdal-binary.asm"
    if ! mkdir -p -- "$addon_dir/logs" || ! cp -- "$work/$program/built/binary.hex" "$addon_dir/logs/microbit-radio-$program.hex"; then
        echo "Error: Could not write the hex to $addon_dir/logs." >&2
        rm -rf -- "$work"
        return 1
    fi
    rm -rf -- "$work"
    echo "Wrote $addon_dir/logs/microbit-radio-$program.hex"
}

case "$1" in
    build|flash)
        if [ "$#" -ne 2 ] || { [ "$2" != "check" ] && [ "$2" != "message" ]; }; then
            echo "$usage" >&2
            exit 1
        fi
        hex="$addon_dir/logs/microbit-radio-$2.hex"
        if [ "$1" == "build" ]; then
            build_program "$2" || exit 1
            exit 0
        fi
        if [ ! -s "$hex" ]; then
            echo "Error: $hex is missing. Run microbit-radio.sh build $2 first." >&2
            exit 1
        fi
        helper="$(windows_path "$addon_dir/scripts/windows-flash.ps1")" || exit 1
        hex="$(windows_path "$hex")" || exit 1
        # The same hex works on both versions.
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$helper" -V1Hex "$hex" -V2Hex "$hex"
        ;;
    find|compare|spacing|sweep)
        bridge="$(windows_path "$folder/serial-bridge.ps1")" || exit 1
        exec python3 "$folder/microbit-radio.py" "$bridge" "$@"
        ;;
    --help|usage)
        echo "$usage"
        exec python3 "$folder/microbit-radio.py" "" --help
        ;;
    *)
        echo "$usage" >&2
        exit 1
        ;;
esac
