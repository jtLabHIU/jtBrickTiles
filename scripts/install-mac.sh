#!/usr/bin/env bash
# The macOS part of "jtBrickTiles install". scripts/install loads it after choosing the repository location.
# It prepares only what the editor needs: tools by Homebrew, and Node.js by nvm, both inside BeerHall.
# jtS3H and Desktop run on Windows, so their repositories are cloned without their dependencies.

# Everything is installed into BeerHall, the Homebrew sandbox of etrobo, and nothing into macOS itself.
if [ -z "$BEERHALL" ] || [ ! "$HOME" -ef "$BEERHALL" ] || [ ! -x "$BEERHALL/usr/local/bin/brew" ]; then
    echo "Error: BeerHall was not found. Run jtBrickTiles install in a terminal of the etrobo environment." >&2
    exit 1
fi
if [ -n "$switch_from" ] || [ -n "$force_clean" ]; then
    echo "Error: Switching the repository location is not supported on macOS yet." >&2
    if [ -n "$switch_from" ]; then
        echo "$repos_link points to $switch_from. To use another location, remove that link yourself and try again." >&2
    fi
    exit 1
fi

logs_dir="$addon_dir/logs"
if ! mkdir -p "$logs_dir"; then
    echo "Error: Could not create the log directory: $logs_dir" >&2
    exit 1
fi
set -o pipefail

# Install the missing tools: flock for the locks of these scripts, gh and shellcheck for development.
brew_log="$logs_dir/install_homebrew.log"
if ! : > "$brew_log"; then
    echo "Error: Could not write log file: $brew_log" >&2
    exit 1
fi
for tool in flock gh shellcheck; do
    if [ -x "$BEERHALL/usr/local/bin/$tool" ]; then
        continue
    fi
    echo "Installing $tool with Homebrew in BeerHall. Log: $brew_log"
    if ! "$BEERHALL/usr/local/bin/brew" install "$tool" 2>&1 | tee -a "$brew_log"; then
        echo "Error: Could not install $tool. See $brew_log" >&2
        exit 1
    fi
    if [ ! -x "$BEERHALL/usr/local/bin/$tool" ]; then
        echo "Error: $tool is still missing after its installation. See $brew_log" >&2
        exit 1
    fi
done

# Keep two installations from running at the same time, with the same lock as on the other systems.
if ! exec 5>"$logs_dir/node-update.lock"; then
    echo "Error: Could not prepare the installation lock in $logs_dir." >&2
    exit 1
fi
if ! "$BEERHALL/usr/local/bin/flock" -n 5; then
    echo "Error: Another jtBrickTiles install is running. Wait for it to finish, and try again." >&2
    exit 1
fi

# Load nvm, and install it first if needed. PROFILE keeps its installer from changing the shell settings.
# The shell settings of macOS may have set NVM_DIR to an nvm outside BeerHall, so never use the inherited one.
export NVM_DIR="$BEERHALL/.nvm"
if ! mkdir -p -- "$NVM_DIR"; then
    echo "Error: Could not create the nvm directory: $NVM_DIR" >&2
    exit 1
fi
if [ ! -s "$NVM_DIR/nvm.sh" ]; then
    if ! nvm_installer="$(mktemp)"; then
        echo "Error: Could not create a temporary file for the nvm installer." >&2
        exit 1
    fi
    echo "Downloading the nvm installer to manage the required Node.js version ..."
    if ! curl -fsSL "https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh" -o "$nvm_installer" ||
       ! PROFILE=/dev/null bash "$nvm_installer"; then
        rm -f -- "$nvm_installer"
        echo "Error: Could not install nvm in $NVM_DIR." >&2
        exit 1
    fi
    rm -f -- "$nvm_installer"
fi
# The exit status of nvm.sh also reports unrelated conditions, so check the command instead.
. "$NVM_DIR/nvm.sh"
if [ "$(command -v nvm)" == "" ]; then
    echo "Error: Could not load nvm from $NVM_DIR/nvm.sh." >&2
    exit 1
fi

# Clone the missing repositories, and use the existing ones as they are.
echo "Repositories will be stored in: $jt_brick_tiles_repos"
unset incomplete
if [ -z "$no_clone" ] && ! mkdir -p -- "$jt_brick_tiles_repos"; then
    echo "Error: Could not create jtBrickTilesRepos directory: $jt_brick_tiles_repos" >&2
    exit 1
fi
for name in scratch-editor scratch-desktop s3h pxt-jtbricktiles; do
    repo_dir="$jt_brick_tiles_repos/$name"
    log_file="$logs_dir/install_$name.log"
    if ! : > "$log_file"; then
        echo "Error: Could not write log file: $log_file" >&2
        exit 1
    fi
    if [ -e "$repo_dir/.git" ] && [ "$(git -C "$repo_dir" rev-parse --is-inside-work-tree 2>/dev/null)" == "true" ]; then
        echo "Using existing repository: $repo_dir" | tee -a "$log_file"
    elif [ -e "$repo_dir" ]; then
        echo "Error: $repo_dir already exists and is not a valid Git repository." >&2
        exit 1
    elif [ -n "$no_clone" ]; then
        echo "Skipping missing repository: $repo_dir" | tee -a "$log_file"
        incomplete="incomplete"
    else
        echo "Cloning $name ..." | tee -a "$log_file"
        if ! git clone "https://github.com/jtLabHIU/$name.git" "$repo_dir" 2>&1 | tee -a "$log_file"; then
            echo "Error: Could not clone $name. See $log_file" >&2
            exit 1
        fi
    fi
done

# Prepare the Node.js version and the dependencies of the editor.
editor_dir="$jt_brick_tiles_repos/scratch-editor"
log_file="$logs_dir/install_scratch-editor.log"
unset node_version
if [ -s "$editor_dir/.nvmrc" ]; then
    node_version="$(cat "$editor_dir/.nvmrc")"
fi
if [ -n "$node_version" ]; then
    echo "Installing Node.js version $node_version from .nvmrc ..." | tee -a "$log_file"
    if ! nvm install "$node_version" 2>&1 | tee -a "$log_file"; then
        echo "Error: Could not install Node.js $node_version. See $log_file" >&2
        exit 1
    fi
    # The pipe above ran nvm in a subshell, so activate the version here.
    if ! nvm use "$node_version" >/dev/null; then
        echo "Error: Could not activate Node.js $node_version." >&2
        exit 1
    fi
    echo "Installing npm dependencies for scratch-editor. This may take several minutes. Log: $log_file"
    if ! (cd -- "$editor_dir" && npm install) 2>&1 | tee -a "$log_file"; then
        echo "Error: Could not install scratch-editor dependencies. See $log_file" >&2
        exit 1
    fi
else
    echo "Node.js version file is missing or empty: $editor_dir/.nvmrc" >&2
    incomplete="incomplete"
fi

# Tell incomplete setups from other errors by the same exit status as on the other systems.
if [ -n "$incomplete" ]; then
    echo "ACTION REQUIRED: Repositories or Node.js version information are missing." >&2
    echo "Run 'jtBrickTiles install' without --no-clone. If .nvmrc is missing, restore it first." >&2
    exit 10
fi

# Other scripts find the repositories through this link.
if [ ! -L "$repos_link" ] && ! ln -s "$jt_brick_tiles_repos" "$repos_link"; then
    echo "Error: Could not create symbolic link at $repos_link." >&2
    exit 1
fi

echo "jtBrickTiles repositories and the dependencies of scratch-editor were installed successfully."
if ! gh auth token --hostname github.com >/dev/null 2>&1; then
    echo "GitHub CLI (gh) is not logged in. To work with issues and pull requests, run 'gh auth login'."
fi
echo "Run 'jtBrickTiles activate' to use the prepared environment in this terminal."
exit 0
