#!/usr/bin/env bash
# Compare the prepared Windows dependencies and Desktop with the current repositories and Node.js version.

# Print the repositories and the Node.js version that must be prepared.
node_update_state() {
    local editor_real desktop_real version
    editor_real="$(realpath -e -- "$addon_dir/repos/scratch-editor" 2>/dev/null)" || return 1
    desktop_real="$(realpath -e -- "$addon_dir/repos/scratch-desktop" 2>/dev/null)" || return 1
    version="$(cat "$editor_real/.nvmrc" 2>/dev/null)" || return 1
    if [ -z "$version" ]; then
        return 1
    fi
    printf '%s\n%s\n%s\n' "$editor_real" "$desktop_real" "$version"
}

# Succeed only when "jtBrickTiles install" finished preparing the current state.
node_update_is_current() {
    local required saved
    required="$(node_update_state)" || return 1
    saved="$(cat "$addon_dir/logs/node-update.state" 2>/dev/null)" || return 1
    [ "$saved" == "$required" ]
}

# Stop commands that would use dependencies prepared for another Node.js version or location.
require_current_node_update() {
    # The installer builds Desktop before it can record the state.
    if [ -n "$ETROBO_ADDON_JTBRICKTILES_PREPARING" ]; then
        return 0
    fi
    if ! node_update_is_current; then
        echo "Error: The dependencies and Desktop are not prepared for the current repositories and Node.js version." >&2
        echo "Run 'jtBrickTiles install' (or wait for a running one to finish), then 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
}
