#!/usr/bin/env bash
# Put the Desktop build and the micro:bit programs into the jtS3H package that s3h has made.
#   assemble-dist.sh --check-programs   only check the micro:bit programs, before Desktop is built
#   assemble-dist.sh --check            only check everything that is put into the package
#   assemble-dist.sh                    check and assemble
addon_name="jtBrickTiles"
addon_dir="$ETROBO_ADDON/$addon_name"
desktop_output="$addon_dir/repos/scratch-desktop/dist/win-unpacked"
microbit_dir="$addon_dir/repos/pxt-jtbricktiles/microbit"
package_dir="$addon_dir/repos/s3h/jtS3H-win32-x64"
# The check program (jtbricktiles-gatt-check) is for development and is not shipped.
programs="jtbricktiles-uart jtbricktiles-gatt"

if [ "$#" -gt 1 ] || { [ "$#" == "1" ] && [ "$1" != "--check-programs" ] && [ "$1" != "--check" ]; }; then
    echo "Error: usage: assemble-dist.sh [--check-programs|--check]" >&2
    exit 1
fi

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
if [ "$1" == "--check-programs" ]; then exit 0; fi

if [ ! -f "$desktop_output/Scratch 3.exe" ]; then
    echo "Error: Windows Scratch Desktop build not found: $desktop_output" >&2
    echo "Run jtBrickTiles build dist to build it." >&2
    exit 1
fi
if [ "$1" == "--check" ]; then exit 0; fi

# s3h makes a new package each time, so nothing of an earlier one may be left.
if [ ! -f "$package_dir/jtS3H.exe" ]; then
    echo "Error: jtS3H package not found: $package_dir" >&2
    exit 1
fi
for name in microbit win-unpacked; do
    if [ -e "$package_dir/$name" ] || [ -L "$package_dir/$name" ]; then
        echo "Error: Unexpected $name in the jtS3H package: $package_dir/$name" >&2
        exit 1
    fi
done

if ! mkdir -- "$package_dir/microbit"; then
    echo "Error: Could not create $package_dir/microbit." >&2
    exit 1
fi
for program in $programs; do
    if ! cp -R -- "$microbit_dir/$program" "$package_dir/microbit/"; then
        echo "Error: Could not copy the micro:bit program $program to $package_dir." >&2
        exit 1
    fi
done
# jtS3H starts the Desktop in win-unpacked next to it.
if ! cp -R -- "$desktop_output" "$package_dir/win-unpacked"; then
    echo "Error: Could not copy Scratch Desktop to $package_dir." >&2
    exit 1
fi
echo "Distribution folder created: $package_dir"
