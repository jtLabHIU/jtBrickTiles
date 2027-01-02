#!/usr/bin/env bash
# Build the programs of the radio check, and run the measurements. See README.md.
folder="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
addon_dir="$(cd -- "$folder/../../.." && pwd -P)"
usage="usage: microbit-radio.sh build check|message
       microbit-radio.sh find|compare|spacing|sweep|team [options]   (--help shows the options)"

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
    build)
        if [ "$#" -ne 2 ] || { [ "$2" != "check" ] && [ "$2" != "message" ]; }; then
            echo "$usage" >&2
            exit 1
        fi
        build_program "$2" || exit 1
        ;;
    find|compare|spacing|sweep|team)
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
