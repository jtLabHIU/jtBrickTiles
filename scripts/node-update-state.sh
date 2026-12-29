#!/usr/bin/env bash
# Compare the prepared Windows dependencies and Desktop, and the Node.js in use, with the repositories and required version.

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

# Print a Node.js version without the leading "v", spaces, and line endings, so that versions can be compared.
normalize_node_version() {
    local version
    version="$(printf '%s' "$1" | tr -d '[:space:]')"
    printf '%s\n' "${version#v}"
}

# Print the Node.js version that the whole project uses.
required_node_version() {
    local version
    version="$(normalize_node_version "$(cat "$addon_dir/repos/scratch-editor/.nvmrc" 2>/dev/null)")"
    if [ -z "$version" ]; then
        echo "Error: The required Node.js version could not be read from $addon_dir/repos/scratch-editor/.nvmrc" >&2
        echo "Run 'jtBrickTiles install', then 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
    printf '%s\n' "$version"
}

# Stop when Windows would run another Node.js version. Needs windows-npm.sh.
# On success, windows_node_path is the Windows path of the checked node.exe.
require_windows_node_version() {
    local required versions selected first first_path
    # The installer has just switched the version by itself.
    if [ -n "$ETROBO_ADDON_JTBRICKTILES_PREPARING" ]; then
        return 0
    fi
    required="$(required_node_version)" || return 1
    # Keep the standard input for the confirmations that "start" may ask later.
    if ! versions="$(windows_npm "$addon_dir/repos/scratch-editor" node-versions </dev/null)"; then
        unset versions
    fi
    versions="$(printf '%s' "$versions" | tr -d '\r')"
    selected="$(normalize_node_version "$(printf '%s\n' "$versions" | sed -n 's/^selected \([^ ]*\) .*/\1/p')")"
    first="$(normalize_node_version "$(printf '%s\n' "$versions" | sed -n 's/^path \([^ ]*\) .*/\1/p')")"
    windows_node_path="$(printf '%s\n' "$versions" | sed -n 's/^selected [^ ]* //p')"
    first_path="$(printf '%s\n' "$versions" | sed -n 's/^path [^ ]* //p')"
    if [ -z "$selected" ] || [ -z "$first" ]; then
        echo "Error: Could not check which Node.js version Windows uses, so nothing was started." >&2
        echo "See the messages above. If Windows did not respond, try again." >&2
        return 1
    fi
    if [ "$selected" != "$required" ]; then
        echo "Error: Windows uses Node.js $selected, but $required is required." >&2
        echo "Run 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
    # Activation cannot fix this, because the other Node.js does not belong to nvm-windows.
    if [ "$first" != "$required" ]; then
        echo "Error: Another Node.js ($first) comes first in the PATH of Windows, but $required is required." >&2
        echo "It is $first_path" >&2
        echo "Uninstall it, or move it after nvm-windows in the PATH of Windows, and try again." >&2
        return 1
    fi
}

# Stop when WSL would run another Node.js version, such as the one of Ubuntu.
require_wsl_node_version() {
    local required active
    required="$(required_node_version)" || return 1
    if [ -z "$(command -v node)" ]; then
        echo "Error: Node.js for Linux was not found. Run 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
    active="$(normalize_node_version "$(node --version)")"
    if [ -z "$active" ]; then
        echo "Error: Could not check the version of $(command -v node), so nothing was started." >&2
        return 1
    fi
    if [ "$active" != "$required" ]; then
        echo "Error: WSL uses Node.js $active ($(command -v node)), but $required is required." >&2
        echo "Run 'jtBrickTiles activate', and try again." >&2
        return 1
    fi
}
