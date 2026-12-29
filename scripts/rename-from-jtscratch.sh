#!/usr/bin/env bash
# Move an installation made under the old name (jtScratch) to jtBrickTiles.
# Run it once on each PC, after the repositories on GitHub were renamed and this addon was pulled:
#   bash "$ETROBO_ADDON/jtScratch/scripts/rename-from-jtscratch.sh"
# It can be run again if it stops halfway.
# Copyright (c) 2026 jtLab, Hokkaido Information University
# Released under the MIT license
# https://opensource.org/licenses/mit-license.php
#
old_name="jtScratch"
new_name="jtBrickTiles"
old_branch="jtScratch-desktop"
new_branch="jtBrickTiles"
github="https://github.com/jtLabHIU"

fail() {
    echo "Error: $1" >&2
    exit 1
}

# Find the addon from the location of this script.
addon_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)" || fail "Could not find the addon directory."
addons_dir="$(dirname -- "$addon_dir")"
new_dir="$addons_dir/$new_name"
links_dir="$addons_dir/scripts"
case "$(basename -- "$addon_dir")" in
    "$old_name")
        if [ -e "$new_dir" ] || [ -L "$new_dir" ]; then
            fail "$new_dir already exists. Check it before moving $addon_dir."
        fi
        ;;
    "$new_name") ;;
    *) fail "Unexpected addon directory: $addon_dir" ;;
esac
if [ ! -d "$links_dir" ]; then
    fail "Addon command directory not found: $links_dir"
fi

# Do not move anything while a build or start is running.
source "$addon_dir/scripts/operation-locks.sh" || fail "Could not load operation-locks.sh."
for target in editor s3h desktop pxt; do
    lock_target "$target" || exit 1
done

# Rename the clone of the MakeCode extension and its remote.
old_pxt="$addon_dir/repos/pxt-jtscratch"
new_pxt="$addon_dir/repos/pxt-jtbricktiles"
if [ -d "$old_pxt" ]; then
    if [ -e "$new_pxt" ]; then
        fail "Both $old_pxt and $new_pxt exist. Check them, and keep only one."
    fi
    mv -T -- "$old_pxt" "$new_pxt" || fail "Could not rename $old_pxt. Close the programs that use it."
fi
if [ -d "$new_pxt" ]; then
    git -C "$new_pxt" remote set-url origin "$github/pxt-jtbricktiles.git" ||
        fail "Could not change the remote of $new_pxt."
fi

# Rename the branch of the two forks to follow the renamed branch on GitHub.
for name in scratch-editor scratch-desktop; do
    repo_dir="$addon_dir/repos/$name"
    if [ ! -d "$repo_dir" ]; then
        echo "Skipped $name: not cloned."
        continue
    fi
    git -C "$repo_dir" fetch --prune origin || fail "Could not fetch $name."
    if ! git -C "$repo_dir" show-ref --verify --quiet "refs/remotes/origin/$new_branch"; then
        fail "$name on GitHub has no branch $new_branch yet. Rename $old_branch on GitHub first."
    fi
    if git -C "$repo_dir" show-ref --verify --quiet "refs/heads/$old_branch"; then
        git -C "$repo_dir" branch -m "$old_branch" "$new_branch" || fail "Could not rename the branch of $name."
    fi
    git -C "$repo_dir" branch --set-upstream-to="origin/$new_branch" "$new_branch" ||
        fail "Could not set the upstream branch of $name."
    git -C "$repo_dir" remote set-head origin "$new_branch" || fail "Could not set the default branch of $name."
done

# Rename the addon directory last, and replace its command link.
git -C "$addon_dir" remote set-url origin "$github/$new_name.git" || fail "Could not change the remote of the addon."
if [ "$addon_dir" != "$new_dir" ]; then
    mv -T -- "$addon_dir" "$new_dir" || fail "Could not rename $addon_dir."
fi
if [ -L "$links_dir/$old_name" ]; then
    rm -- "$links_dir/$old_name" || fail "Could not remove the old command link."
fi
if [ ! -L "$links_dir/$new_name" ]; then
    ln -s "$new_dir/scripts/$new_name" "$links_dir/$new_name" || fail "Could not create the command link."
fi

echo "Moved to $new_dir. Close this terminal and VS Code, open a new terminal, and run:"
echo "  addonman open $new_name"
