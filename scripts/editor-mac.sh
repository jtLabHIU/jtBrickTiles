#!/usr/bin/env bash
# The macOS part of "jtBrickTiles build editor" and "jtBrickTiles start editor", loaded by scripts/build and scripts/start.
# npm runs with the Node.js that "jtBrickTiles activate" selected in BeerHall.
editor_dir="$addon_dir/repos/scratch-editor"
logs_dir="$addon_dir/logs"
# The packages used by the GUI, in the order of their dependencies.
editor_packages=(task-herder scratch-storage scratch-svg-renderer scratch-paint scratch-render scratch-vm)
. "$addon_dir/scripts/operation-locks.sh"
. "$addon_dir/scripts/node-update-state.sh"
set -o pipefail

# Check the Node.js version and the dependencies, then keep other commands from using the editor.
prepare_editor() {
    local required active
    required="$(required_node_version)" || return 1
    active="$(normalize_node_version "$(node --version 2>/dev/null)")"
    if [ "$active" != "$required" ]; then
        echo "Error: Node.js ${active:-(not found)} is in use, but $required is required." >&2
        echo "Run 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
    if [ ! -f "$editor_dir/packages/scratch-gui/package.json" ] || [ ! -e "$editor_dir/node_modules/.bin/webpack" ]; then
        echo "Error: scratch-editor or its dependencies are missing. Run jtBrickTiles install first." >&2
        return 1
    fi
    if ! command -v flock >/dev/null 2>&1; then
        echo "Error: flock was not found. Run jtBrickTiles install first." >&2
        return 1
    fi
    lock_target editor || return 1
    # Webpack can exceed the default heap, which is about 2 GB on a machine with 8 GB. NODE_OPTIONS of the user comes first.
    export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=4096}"
}

# Run npm in scratch-editor, and add its output to the log.
editor_npm() {
    local log_file="$1"
    (cd -- "$editor_dir" && npm "${@:2}") 2>&1 | tee -a "$log_file"
}

# Build the packages that the GUI uses: VM with --rebuild, all with --refresh, and none without an option.
# A package that was never built makes the GUI fail, so all are built then, as after the first installation.
build_editor_packages() {
    local mode="$1" log_file="$2" package packages=() options
    for package in "${editor_packages[@]}"; do
        if [ ! -d "$editor_dir/packages/$package/dist" ] && [ "$mode" != "--refresh" ]; then
            echo "@scratch/$package has not been built yet, so all packages of the editor are built first."
            mode="--refresh"
        fi
    done
    if [ "$mode" == "--refresh" ]; then packages=("${editor_packages[@]}")
    elif [ "$mode" == "--rebuild" ]; then packages=(scratch-vm); fi
    for package in "${packages[@]}"; do
        echo "Building @scratch/$package..." | tee -a "$log_file"
        options=()
        # The worker that loads the sprites of the library is searched from the folder of the page, as in pages.yml.
        if [ "$package" == "scratch-storage" ]; then options=(-- --output-public-path ./); fi
        if ! editor_npm "$log_file" run build --workspace "@scratch/$package" "${options[@]}"; then
            echo "Error: @scratch/$package build failed. See $log_file" >&2
            return 1
        fi
    done
}

# Build the GUI as the pages in packages/scratch-gui/build, like the public page. Desktop, which uses dist, is not built here.
build_editor_on_mac() {
    local mode="$1" log_file="$logs_dir/build_scratch-editor.log"
    prepare_editor || return 1
    if ! : > "$log_file"; then echo "Error: Could not write build log: $log_file" >&2; return 1; fi
    echo "Building scratch-editor. Log: $log_file"
    export NODE_ENV="production"
    build_editor_packages "$mode" "$log_file" || return 1
    if ! editor_npm "$log_file" run clean --workspace "@scratch/scratch-gui" ||
       ! editor_npm "$log_file" run build:dev --workspace "@scratch/scratch-gui"; then
        echo "Error: scratch-gui build failed. See $log_file" >&2
        return 1
    fi
    echo "The editor was built in $editor_dir/packages/scratch-gui/build"
}

# Start the development server of the GUI, and keep it until Ctrl+C.
start_editor_on_mac() {
    local mode="$1" port="${PORT:-8601}" log_file="$logs_dir/start_scratch-editor.log" user status interrupted
    if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        echo "Error: Invalid development server port: $port" >&2
        return 1
    fi
    prepare_editor || return 1
    # Tell which program uses the port, but leave stopping it to the user.
    user="$(/usr/sbin/lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | awk 'NR == 2 { print $1 " (PID " $2 ")" }')"
    if [ -n "$user" ]; then
        echo "Error: Port $port is already used by $user. Stop it, or set PORT to another number, and try again." >&2
        return 1
    fi
    if ! : > "$log_file"; then echo "Error: Could not write the start log: $log_file" >&2; return 1; fi
    (export NODE_ENV="production"; build_editor_packages "$mode" "$log_file") || return 1

    echo "Starting the scratch-editor development server on port $port..."
    echo "After compilation, open the editor manually: http://localhost:$port/"
    echo "The output is also written to $log_file"
    # Ctrl+C reaches the server too. Wait here until it ends, and keep the log until its last message.
    unset interrupted
    trap 'interrupted="interrupted"' INT
    (cd -- "$editor_dir" && NODE_ENV="development" PORT="$port" npm run start --workspace "@scratch/scratch-gui") 2>&1 |
        tee -i -a "$log_file"
    status="${PIPESTATUS[0]}"
    trap - INT
    if [ -n "$interrupted" ]; then return 130; fi
    echo "Error: editor start ended with status $status; inspect the messages above." >&2
    return 1
}
