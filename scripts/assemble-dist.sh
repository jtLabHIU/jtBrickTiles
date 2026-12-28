#!/usr/bin/env bash
# Assemble the distribution folder, repos/jtBrickTiles-win32-x64, from the jtS3H package that s3h
# has made, the Desktop build and the micro:bit programs.
#   assemble-dist.sh --check-start   check, before Desktop is built, that the existing folder is not
#                                    in use and that the micro:bit programs are ready
#   assemble-dist.sh --check         check also that the Desktop build is ready
#   assemble-dist.sh                 check and assemble
addon_name="jtBrickTiles"
addon_dir="$ETROBO_ADDON/$addon_name"
desktop_output="$addon_dir/repos/scratch-desktop/dist/win-unpacked"
microbit_dir="$addon_dir/repos/pxt-jtbricktiles/microbit"
package_dir="$addon_dir/repos/s3h/jtS3H-win32-x64"
dist_dir="$addon_dir/repos/$addon_name-win32-x64"
# The check program (jtbricktiles-gatt-check) is for development and is not shipped.
programs="jtbricktiles-uart jtbricktiles-gatt"

if [ "$#" -gt 1 ] || { [ "$#" == "1" ] && [ "$1" != "--check-start" ] && [ "$1" != "--check" ]; }; then
    echo "Error: usage: assemble-dist.sh [--check-start|--check]" >&2
    exit 1
fi

# Refuse to replace the existing folder while its applications are running.
check_not_running() {
    local checker_windows dist_windows
    if [ -L "$dist_dir" ] || { [ -e "$dist_dir" ] && [ ! -d "$dist_dir" ]; }; then
        echo "Error: Refusing to replace a link or non-directory: $dist_dir" >&2
        return 1
    fi
    if [ ! -d "$dist_dir" ]; then return 0; fi
    if [ "$(command -v powershell.exe)" == "" ] || [ "$(command -v wslpath)" == "" ]; then
        echo "Error: powershell.exe and wslpath are required to check the existing distribution folder." >&2
        return 1
    fi
    if ! checker_windows="$(wslpath -w "$addon_dir/scripts/windows-check-running.ps1")" ||
       ! dist_windows="$(wslpath -w "$dist_dir")"; then
        echo "Error: Could not convert the paths to check the existing distribution folder." >&2
        return 1
    fi
    if ! powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$checker_windows" -Directory "$dist_windows"; then
        echo "Error: The existing distribution folder cannot be replaced: $dist_dir" >&2
        return 1
    fi
}
if ! check_not_running; then exit 1; fi

# The programs are shipped as hex files, with their notices.
for program in $programs; do
    for name in "$program-v1.hex" "$program-v2.hex" README.md THIRD_PARTY_NOTICES.md licenses/Apache-2.0.txt; do
        if [ ! -s "$microbit_dir/$program/$name" ]; then
            echo "Error: micro:bit program file is missing: $microbit_dir/$program/$name" >&2
            echo "Run jtBrickTiles repos pull pxt, or jtBrickTiles install if the repository is missing." >&2
            exit 1
        fi
    done
done
if [ "$1" == "--check-start" ]; then exit 0; fi

if [ ! -f "$desktop_output/Scratch 3.exe" ]; then
    echo "Error: Windows Scratch Desktop build not found: $desktop_output" >&2
    echo "Run jtBrickTiles build dist to build it." >&2
    exit 1
fi
if [ "$1" == "--check" ]; then exit 0; fi

if [ ! -f "$package_dir/jtS3H.exe" ]; then
    echo "Error: jtS3H package not found: $package_dir" >&2
    exit 1
fi

# Assemble in a temporary folder on the same drive, so that a failure keeps the existing folder.
if ! work_dir="$(mktemp -d "$addon_dir/repos/.$addon_name-build-XXXXXX")"; then
    echo "Error: Could not create a temporary folder in $addon_dir/repos." >&2
    exit 1
fi
trap 'rm -rf -- "$work_dir"' EXIT
new_dir="$work_dir/package"
if ! mv -T -- "$package_dir" "$new_dir"; then
    echo "Error: Could not move the jtS3H package: $package_dir" >&2
    exit 1
fi
# jtS3H starts Desktop, so it is the entrance of the whole system in the distribution folder.
if ! mv -T -- "$new_dir/jtS3H.exe" "$new_dir/$addon_name.exe"; then
    echo "Error: Could not rename jtS3H.exe to $addon_name.exe." >&2
    exit 1
fi
if ! mkdir -- "$new_dir/microbit"; then
    echo "Error: Could not create the microbit folder." >&2
    exit 1
fi
for program in $programs; do
    if ! cp -R -- "$microbit_dir/$program" "$new_dir/microbit/"; then
        echo "Error: Could not copy the micro:bit program: $program" >&2
        exit 1
    fi
done
if ! cp -R -- "$desktop_output" "$new_dir/win-unpacked"; then
    echo "Error: Could not copy Scratch Desktop: $desktop_output" >&2
    exit 1
fi

# Replace the existing folder only now; it may have been started in the meantime.
if ! check_not_running; then exit 1; fi
if [ -d "$dist_dir" ] && ! mv -T -- "$dist_dir" "$work_dir/previous"; then
    echo "Error: Could not replace the existing distribution folder: $dist_dir" >&2
    exit 1
fi
if ! mv -T -- "$new_dir" "$dist_dir"; then
    echo "Error: Could not create the distribution folder: $dist_dir" >&2
    if [ -d "$work_dir/previous" ] && ! mv -T -- "$work_dir/previous" "$dist_dir"; then
        trap - EXIT
        echo "The previous one is left in $work_dir/previous." >&2
    fi
    exit 1
fi
echo "Distribution folder created: $dist_dir"
