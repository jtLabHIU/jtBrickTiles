#!/usr/bin/env bash
# Keep concurrent operations from modifying the same target.
lock_target() {
    local target="$1"
    local lock_file="$addon_dir/logs/operation-$target.lock"
    local descriptor current
    case "$target" in
        editor) descriptor=7 ;;
        desktop) descriptor=8 ;;
        s3h) descriptor=9 ;;
        pxt) descriptor=6 ;;
        *) echo "Error: Unknown lock target: $target" >&2; return 1 ;;
    esac
    if ! mkdir -p "$addon_dir/logs" || ! touch "$lock_file"; then
        echo "Error: Could not prepare the $target operation lock: $lock_file" >&2
        return 1
    fi
    lock_file="$(realpath -e -- "$lock_file")" || return 1
    current="$(readlink "/proc/$$/fd/$descriptor" 2>/dev/null)"
    if [ "$current" != "$lock_file" ]; then
        case "$descriptor" in
            7) exec 7>"$lock_file" ;;
            8) exec 8>"$lock_file" ;;
            9) exec 9>"$lock_file" ;;
            6) exec 6>"$lock_file" ;;
        esac
    fi
    if ! flock -n "$descriptor"; then
        if [ "$target" == "pxt" ]; then
            # The micro:bit programs are never started, so there is only something to wait for.
            echo "Error: The micro:bit programs are already being used by another jtBrickTiles command. Wait for it to finish, and try again." >&2
        elif [ "$2" != "quiet" ]; then
            # Tell the user how to release the lock held by the other command.
            echo "Error: $target is already being built or run by another jtBrickTiles command." >&2
            echo "Stop it (for example, press Ctrl+C in the terminal running \"jtBrickTiles start $target\") or wait for its build to finish, and try again." >&2
        fi
        return 1
    fi
}
