# jtBrickTiles
etrobo environment addon for jtBrickTiles and jtS3H.

## Install repositories

Run `jtBrickTiles install [<absolute path to jtBrickTilesRepos>]`. If the path is
omitted, the location that `repos` already points to is used, or
`$ETROBO_USERPROFILE/jtBrickTilesRepos` when there is no link yet. To use a
different location later, see [Switch the repository location](#switch-the-repository-location). The
addon exposes that directory at `repos` through a symbolic link, so the
filesystem containing the addon must support symbolic links (for example,
NTFS).

The installer clones `scratch-editor`, `scratch-desktop`, `s3h`, and then
`pxt-jtbricktiles` (the MakeCode extension for micro:bit) when
their directories do not already exist. Existing Git repositories are reused
without cloning, and the installer runs `npm install` for all of them except
`pxt-jtbricktiles`, which has no npm dependencies, including existing checkouts.
Activation requires all four repositories, so after updating from a version
without `pxt-jtbricktiles`, run `jtBrickTiles install` once. On Windows this uses
Windows npm after installing Windows Node.js; the repository location must be
on a Windows drive, not the WSL filesystem. Windows npm runs lifecycle scripts
sequentially (`--foreground-scripts`) to avoid races in native package caches;
this may increase installation time. npm may print nothing for a while after
the last script output (for example "Prepare script complete") while it audits
packages and finishes the installation; the installer reports when each
repository's dependencies are installed. When npm leaves `package.json` or
`package-lock.json` with the same content but a different file mode, the
installer restores the mode recorded in Git; mode changes made before npm ran
and content changes are left as they are. s3h is installed with `--omit=optional`
so that noble's optional HCI Bluetooth binding is never installed; s3h uses
the Windows WinRT stack. npm cannot omit a single optional package, so s3h's
other optional dependencies (for example proxy support for Electron downloads
and Squirrel signing) are omitted as well. If s3h's Windows Electron executable
is missing after npm install, the installer runs Electron's installer with
Windows Node.js; this may download Electron and modifies s3h's `node_modules`.
When scratch-desktop's GUI is already linked to the same local GUI as the
Windows npm global link (as `build desktop` leaves it), the installer installs
Desktop's dependencies with `npm link @scratch/scratch-gui --no-save` instead
of `npm install`, so the link is kept and the registry GUI and its dependencies
are not fetched again. Otherwise, for example after a Node.js version change
(the nvm-windows global link is per version), it runs `npm install`, which
replaces the link with the registry GUI until the next `build desktop`.
The installer reads
the Node.js version from `scratch-editor/.nvmrc`, installs and activates it
with nvm, and installs nvm itself if needed. It uses `sudo apt` to install
Git, curl, and the build tools required by native npm dependencies
(`build-essential` and `python3`), and the development tools GitHub CLI (`gh`)
and ShellCheck (`shellcheck`). If `gh` is not logged in, the installer shows how
to log in at the end; logging in is optional for building and running.
In WSL it also installs Linux PowerShell
(`pwsh`) for development regression tests. If the package is unavailable in
the configured APT sources, it downloads and registers Microsoft's Ubuntu APT
repository configuration before installing it. This changes system-wide APT
sources and can affect which Microsoft .NET packages APT selects.
Builds run with Windows Node.js, so the installer no longer installs Wine or
Mono for cross-builds. Earlier versions enabled the i386 architecture and
installed `wine64`, `wine32:i386`, `mono-devel`, and `libnss3`; they are left
in place. If nothing else on the system uses them, remove them manually with
`sudo apt remove wine64 wine32:i386 mono-devel` and `sudo apt autoremove`
(check the packages APT lists before confirming; `libnss3` is often used by
other applications, so keep it). In WSL, the installer also installs nvm-windows
through winget and activates the Node.js version from `.nvmrc` for Windows-side
debugging. Logs are written separately to `logs/install_scratch-editor.log`,
`logs/install_scratch-desktop.log`, `logs/install_s3h.log`,
`logs/install_pxt-jtbricktiles.log`, and `logs/windows-node.log`.

Only when `ETROBO_OS=win`, the installer invokes s3h's external application
installer after preparing dependencies. This may download applications and
install missing tools via APT.
See the [s3h README](repos/s3h/README.md) for its packages, verification,
disk-space requirements, update procedure, and license considerations.
Other operating systems do not install these applications.

`jtBrickTiles install --no-clone` prepares available tools and existing
repositories without cloning missing ones. If repositories or `.nvmrc` are
missing, it asks you to run `jtBrickTiles install` with the repository location.
When the Node.js version cannot be determined, Node.js and npm dependencies
are not installed. Missing s3h or pxt-jtbricktiles also makes the installation incomplete. Activation
runs the installer (with `--no-clone` for managed activation) when any of the
four repositories is missing.
An existing `repos` link is used when no location is
specified; an incomplete setup does not create a new link.

Opening `jtBrickTiles.code-workspace` includes the jtBrickTiles, scratch-editor,
scratch-desktop, and s3h folders, starts an integrated terminal, and runs
`jtBrickTiles activate`. This activates the Node.js version specified by
`scratch-editor/.nvmrc` with nvm on WSL and nvm-windows, and leaves an
interactive shell open in the jtBrickTiles addon directory. `addonman open
jtBrickTiles shell` or `terminal` and running `jtBrickTiles activate` directly do the
same. Activation never installs, clones, or builds anything; see
[When the environment is not ready](#when-the-environment-is-not-ready). VS Code may
ask permission to run the automatic workspace task the first time.
Once dependencies are installed, select the workspace TypeScript version when
VS Code prompts you, or use `TypeScript: Select TypeScript Version` and choose
`Use Workspace Version`. This keeps editor diagnostics aligned with the
scratch-editor installation.
In the activated shell, the lowercase command `jtbricktiles` is also available
as an alias for `jtBrickTiles`.

### On macOS

On macOS (`ETROBO_OS=mac`), `jtBrickTiles install` prepares only what is needed to
develop the editor. jtS3H and Desktop run on Windows, so their repositories are
cloned without their dependencies.

- Run it in a terminal of the etrobo environment. Everything is installed inside
  BeerHall, the Homebrew sandbox of etrobo, and nothing into macOS itself.
- Homebrew installs `flock`, `gh`, and `shellcheck` when they are missing. nvm is
  installed in `.nvm` of BeerHall, with the Node.js version from
  `scratch-editor/.nvmrc`. The log of Homebrew is `logs/install_homebrew.log`.
- The repositories are cloned to `$ETROBO_USERPROFILE/jtBrickTilesRepos`, outside
  BeerHall, unless another path is specified. Switching to another location later
  is not supported yet.
- `jtBrickTiles build [editor]` and `jtBrickTiles start [editor]` are available, with
  `--rebuild` and `--refresh`. The other targets and `flash` are only for Windows.
  - `build` makes the pages of the editor in `packages/scratch-gui/build` of
    scratch-editor, like the public page, and not the files for Desktop.
  - Packages of the editor that were never built are built first, whatever the
    option is. This takes a few minutes after the first installation.
  - If the port is in use, `start` tells which program uses it and stops. It does
    not offer to stop that program.
  - Node.js gets a heap of 4 GB, because the default is too small on a machine with
    8 GB. Set `NODE_OPTIONS` to override it.

### When the environment is not ready

The activated shell always opens. If something is not ready, activation explains
the reasons and the commands to run:

- When repositories, `.nvmrc`, nvm, or the Node.js version are missing, run
  `jtBrickTiles install`, and then `jtBrickTiles activate`.
- The same applies on Windows when the required Node.js version or the repository
  location is not the one that the dependencies and Desktop were last prepared for,
  for example after `repos pull` changed `.nvmrc`. Until then, `build` and `start` of
  the editor and Desktop (and `build dist`) stop with an error.
- When Windows PowerShell cannot be started, for example just after WSL started,
  activation tries again twice. If it still fails, wait a while and run
  `jtBrickTiles activate`; there is no need to install.
- When nvm-windows cannot switch the version, check its error and run
  `jtBrickTiles activate` again.

On Windows, `jtBrickTiles install` compares the Node.js version and the repository
location with those it last prepared. Only if they differ or there is no record, as
in the first installation, it also runs Windows `npm rebuild --foreground-scripts`
for the editor and Desktop repositories and `jtBrickTiles build desktop --refresh`,
which takes a while. The record is saved only after all steps succeed; after a
failure, run `jtBrickTiles install` again. Stop a running `start` of the editor or
Desktop first; otherwise the installer stops before changing anything. Only one
installation can run at a time.

The installation can access the network, require administrator
privileges, change the Windows-wide Node.js selection, and overwrite build
outputs and logs. It does not delete `node_modules`, but `npm install` and
`npm rebuild` can overwrite manual changes inside it. Avoid relying on such
changes. It does not fetch or merge changes of existing repositories, and does not
rebuild jtS3H. Source changes without a Node.js version change do not rebuild
Desktop; run `jtBrickTiles build dist` when a new distribution is needed.

### Certificate errors on the campus network

The campus network's UTM inspects HTTPS traffic, so commands such as
`nvm install` may fail in WSL with a certificate error. To make WSL trust it:

1. On Windows, export the UTM root certificate (SHA-1
   `D1E88C04E83772A7E82C5C47D5F0527B05A07B18`) in PEM (Base-64) format.
2. In WSL, copy it to `/usr/local/share/ca-certificates/` with a `.crt`
   extension.
3. Run `sudo update-ca-certificates`, and retry the failed command.

## Move from jtScratch

This addon was called jtScratch until December 2026. On a PC installed under the old
name, stop every `start` and `build`, commit and push your work, and then run:

```sh
jtScratch repos pull jtScratch
bash "$ETROBO_ADDON/jtScratch/scripts/rename-from-jtscratch.sh"
```

After the first command, `jtScratch` itself no longer works until the second one has
finished. The second command renames the addon directory, its command link, and the clone of
`pxt-jtscratch`, and makes the branches and remotes follow the new names on GitHub. It accesses the
network, but does not change the files in the repositories, and can be run again if it stops
halfway. Close VS Code and the terminal afterwards, and run `addonman open jtBrickTiles`
in a new terminal. The directory that holds the repositories keeps its name.

MakeCode programs that use the old `pxt-jtscratch` extension cannot connect through USB
any more. Make them again with `pxt-jtbricktiles`.

## Update repositories

```sh
jtBrickTiles repos pull [editor|desktop|s3h|pxt|jtBrickTiles ...]
jtBrickTiles repos push [editor|desktop|s3h|pxt|jtBrickTiles ...]
```

These commands update or publish scratch-editor (`editor`), scratch-desktop
(`desktop`), s3h, pxt-jtbricktiles (`pxt`), and this addon itself (`jtBrickTiles`,
including `records/`) with fast-forward only; without a target they handle all five, with the addon
last because pulling it may replace the running scripts. `pull` runs
`git pull --ff-only` on the current branch. For the repositories
other than this addon it takes the same lock as `build` and `start` for that
target, so stop a running `start` (or wait for a build) first. `push` fetches the upstream and pushes the current branch to it only when
the upstream can fast-forward; a branch that is behind or has diverged is not
pushed, and the command asks you to pull first. Neither command forces,
merges, or rebases. A repository that is not on a branch or has no upstream is
reported as an error, the remaining repositories are still processed, and the
command exits with status 1 if any repository failed. Both commands access the
network, and `push` publishes commits to the remote.

## Switch the repository location

```sh
jtBrickTiles repos switch [--force-clean] </absolute/path/to/jtBrickTilesRepos>
```

This is the same as `jtBrickTiles install <path>` with a path other than the
current one. It does not move anything: it prepares the new location (cloning
missing repositories and updating existing ones with `git pull --ff-only` on
their current branch, which an ordinary `jtBrickTiles install` does not do), installs the
dependencies there, and finally switches the `repos` link. If anything fails
before that, the old location stays in use and the same command resumes.

- It stops without changes when a repository in the old location has
  uncommitted changes, unpushed commits, stashes, or an unfinished Git
  operation, or while a `build` or `start` is running. Commit and push first.
- With `--force-clean`, existing `scratch-editor`, `scratch-desktop`, `s3h`, and
  `pxt-jtbricktiles` in the new location are permanently deleted **without checking for unsaved
  work**, and cloned again. Other files there are kept. The location in use is
  never deleted and is still checked for unsaved work.
- It asks for confirmation, so it needs a terminal; `--no-clone` cannot switch.
- On Windows the new location must be on a Windows drive. The Windows npm
  global link to the old GUI is removed, and the next `build desktop` registers
  the new one.
- After switching, on Windows it rebuilds Desktop for the new location. If that
  fails, the switch remains in effect; run `jtBrickTiles install` to retry. Finally it
  activates the new location and leaves you in the activated shell. Reopen the VS Code
  window afterwards.
- The old location is not deleted, and build outputs are not copied. Run `jtBrickTiles build dist` if you need the distribution,
  and delete the old location with `jtBrickTiles repos delete` after checking the
  new one.

## Delete an old repository location

```sh
jtBrickTiles repos delete </absolute/path/to/jtBrickTilesRepos>
```

After confirmation, this permanently deletes `scratch-editor`,
`scratch-desktop`, `s3h`, and `pxt-jtbricktiles` in that location, including build outputs and
files ignored by Git. Other files there are kept, and the directory itself is
removed only when it becomes empty. The command stops without deleting
anything when:

- the `repos` link points to that location (or to a directory inside or above it);
- a repository has uncommitted changes, unpushed commits, stashes, an
  unfinished Git operation, or other worktrees (pushed commits are judged from
  the last fetch; the command does not access the network);
- one of them is a link, a linked worktree, or not a directory;
- a `build` or `start` is running, or there is no terminal to ask in.

If the deletion is interrupted, run the command again to delete the rest. A
directory that is no longer a usable Git repository is deleted too; it cannot
be checked for unsaved work, so the confirmation lists it with a warning.

## Development and builds

The following commands run with Windows Node.js from an activated etrobo shell:

```sh
jtBrickTiles build [editor] [--rebuild|--refresh]
jtBrickTiles build desktop [--refresh]
jtBrickTiles build s3h
jtBrickTiles build dist
jtBrickTiles build microbit [uart|gatt]
jtBrickTiles flash [uart|gatt|<hex file> [<hex file for the V2>]] [--repeat]
jtBrickTiles start [editor] [--rebuild|--refresh]
jtBrickTiles start s3h
jtBrickTiles start desktop
```

The whole project uses the Node.js version in `scratch-editor/.nvmrc`. Before doing
anything else, `build` and `start` check the version that is really in use: the one of
Windows, or the one of WSL for `build microbit`. If it is another version, for example
because activation was skipped or another project switched Node.js, they stop and ask
you to run `jtBrickTiles activate`; they never switch it by themselves. They also stop
when another Node.js comes before nvm-windows in the PATH of Windows. Uninstall that
one, or change the order. This check takes about a second.

`build editor` builds the GUI without checking or building VM or other
workspaces. `--rebuild` also builds VM; `--refresh` builds task-herder,
scratch-storage, scratch-svg-renderer, scratch-paint, scratch-render and
scratch-vm in that order, then builds the GUI. `start editor` instead lets
webpack compile the GUI; its options build VM or those workspaces before
starting the server. These options do not reinstall dependencies.

Normal editor commands use existing workspace outputs even if they are missing
or stale. In particular, after changing storage, render or svg-renderer, use
`--refresh`. VM's extension worker and storage workers are copied from existing
build outputs; missing or stale workers can affect their features. The editor
and VM sources are watched by webpack, but a reload may discard an unsaved
Scratch project.

`build desktop` always builds VM and GUI, links the GUI into Desktop, and
compiles Desktop. `--refresh` also rebuilds the related workspaces listed
above. `start desktop` runs `build desktop` before starting Electron; restart
it to pick up source changes.
These commands do not make a distribution package.

`build dist` refreshes the editor workspaces and Desktop, produces a Windows
unpacked Desktop, then packages s3h and assembles the distribution folder
`jtBrickTiles-win32-x64` in the directory that holds the repositories (the target
of the `repos` link). Run `jtBrickTiles.exe` in it to start jtS3H and Desktop.
`build s3h` packages s3h with the existing
`scratch-desktop/dist/win-unpacked` instead; it does not rebuild Desktop. Both
replace the existing distribution folder. If its applications are running, they
stop before building and leave it unchanged; close it and try again. They produce a directory, not
an installer. s3h validates and packages its own application, WiFiManager and
ffplay with their licenses (see the [s3h README](repos/s3h/README.md)); jtBrickTiles
then adds Desktop and the micro:bit programs of pxt-jtbricktiles
(`microbit/jtbricktiles-uart` and `microbit/jtbricktiles-gatt`). If any of these is
missing, the build stops and keeps the existing folder. The output is
for your own use; before sharing it, see [License](#license). If the Electron executable required by `start s3h` is missing,
run `jtBrickTiles install` to prepare it. Desktop packaging invokes
electron-builder's native dependency rebuild and may modify its dependencies.
s3h uses the same electron-builder version, outputs an unpacked directory
without ASAR, and may also rebuild and modify native dependencies.

`build microbit` makes the hex files of the micro:bit programs in
`repos/pxt-jtbricktiles/microbit` for the V1 and the V2: of `uart`, `gatt`, or both
without an argument. It downloads and runs the command line tool of MakeCode with the
Node.js of WSL, and needs a network connection. It replaces the hex files in the
repository only when all of them were made, and does not commit them. If MakeCode is
no longer the version in the program's `THIRD_PARTY_NOTICES.md`, it stops without
replacing them. Hex files made this way cannot be opened in the MakeCode editor; use
the sources instead. `build dist` and `build s3h` do not make them: they ship the
files in the repository, so check new ones on a V1 and a V2 first.

`flash` writes the existing hex file of `uart` (default) or `gatt` to the micro:bit
connected by USB, replacing the program on it. It finds out whether it is a V1 or a V2
and chooses the file. It stops without writing if no micro:bit or more than one is
connected. Connect the micro:bit directly, because writing through a USB hub can fail.
Give a hex file to write your own program, such as one downloaded from MakeCode, or two
files, for the V1 and the V2. A single file that does not run on the connected micro:bit
is not written.

With `--repeat`, `flash` goes on with the next micro:bit when you connect it, so you
can prepare many of them, V1 and V2 mixed, without typing anything. It replaces the
program on every micro:bit you connect. Connect them one at a time; one that stays
connected is not written again. If the micro:bit reports a failure, `flash` writes once
more by itself; if that fails too, connect it again to retry. Press Ctrl+C to finish;
the numbers of written and failed micro:bits are shown. If you press it during a
writing, write to that micro:bit again before using it.

Close the tabs of MakeCode before writing. They connect to a micro:bit by themselves
when you plug it in, and the writing may then fail with the number 510 or 517 on the
LEDs.

`start s3h` runs its source directly, without `build s3h`, and restarts it
when `src`, `asset`, or `package.json` changes. Exiting s3h normally also
stops the watcher and returns to the shell. After an abnormal exit, the
watcher waits for a source change before retrying. Start editor and s3h separately; neither command
starts or restarts the other. The VM's helper retries its WebSocket connection
after a disconnect. Requests made while disconnected fail rather than being
replayed after reconnecting. Mesh hosting or joining is not restored
automatically: after a disconnect, run the relevant Mesh block again.
Previously received Mesh sensor values are cleared.

`start editor` does not open a browser automatically. After compilation,
manually open the URL printed in the terminal (normally `http://localhost:8601/`).
Reuse an existing editor tab rather than opening duplicate sessions.
Editor and Desktop use TCP port 8601 by
default; `PORT` can override it. s3h uses port 5963. A port conflict aborts
startup unless you confirm stopping the displayed listening processes. Starting
an already-running jtBrickTiles target also asks before stopping and replacing
it, when the existing start can be safely identified. Otherwise startup aborts.
These confirmations require an interactive terminal; builds in progress are
not stopped. Stopping another application can lose unsaved work. A port conflict
can also occur after the startup check. Editor and s3h can still run separately.
Ctrl+C stops only processes belonging to that command, not the other server
or existing browser windows. Desktop may close without a save prompt; save
the project first. Electron output is forwarded to the terminal.
The output of each start is also written to `logs/start_scratch-editor.log`,
`logs/start_scratch-desktop.log` or `logs/start_s3h.log`, replaced on each start,
so that it can be read while the server runs (for example with `tail -f`).

Builds overwrite generated workspace and Desktop files, and `build dist` or
`build s3h` replaces the s3h package. Desktop builds change Windows npm's
global GUI link and Desktop's `node_modules`; an existing link to a different
checkout is rejected. Desktop media fetching and packaging can access the
network. Logs in `logs/build_scratch-editor.log`, `logs/build_scratch-desktop.log`,
`logs/build_s3h.log` and `logs/build_pxt-jtbricktiles.log` are replaced on each corresponding build.
Existing Linux-installed `node_modules` must be preserved or removed before
preparing Windows dependencies; the installer rejects a `.bin` directory
without Windows `.cmd` files, but cannot detect every mixed tree.

## Known issues

These come from the upstream Scratch repositories and are left until they are
fixed there.

- Clicking reporter blocks one after another can stop the clicked script: if a
  result arrives while the bubble of the previous result is still shown,
  scratch-blocks throws an error. The dev server shows it as a red overlay,
  which Esc closes. Desktop and the distribution package stop the script in the
  same way. Wait for the bubble to close, or click elsewhere to close it, before
  clicking the next reporter block. Command blocks of the jt extensions return
  nothing, so they show no bubble.

## jtHTTP

The jtHTTP block sends a GET request to the URL followed by the encoded
message, directly from the browser (or Desktop), not through s3h. It returns
the response body, even for an error status, or an empty string if the request
fails or takes longer than 1 second. The server must allow the editor's origin
with CORS, for example by sending `Access-Control-Allow-Origin: *`; otherwise
the browser hides the response and the block returns an empty string. A browser
extension that bypasses CORS hides this requirement, so turn it off when
checking a server.

## Memory requirements

The build and start processes can be slow on machines with limited memory. As
a reference, processing on an 8 GB machine can take five times as long as on a
32 GB machine. `start editor` runs the dev server with a 4096 MB Node.js heap
(`--max-old-space-size=4096`) because recompiling after a change can exceed
the default heap, about 2 GB on an 8 GB machine, and stop the server with
"JavaScript heap out of memory". If `NODE_OPTIONS` is set in the Windows
environment, it is used instead. During a build, VS Code may mistake a temporarily unresponsive
WSL environment for a hang, which can cause the build to fail. If a build
fails this way, run it from an etrobo shell started in shell mode, or from the
addon terminal opened with `addonman open jtBrickTiles terminal`, instead of
using the VS Code integrated terminal.

## License

jtBrickTiles is licensed under the MIT License; see [LICENSE](LICENSE). The
repositories and applications it installs have their own licenses:

- scratch-editor and scratch-desktop: AGPL-3.0, as modified by jtLab (see
  `NOTICE.md` in each repository)
- s3h and pxt-jtbricktiles: MIT License
- WiFiManager and ffplay, downloaded for s3h: MIT License and GPL v3

The built output, such as `jtBrickTiles-win32-x64`, is meant for use on the computer
of the person who built it. Before giving it to others, you must meet the
licenses' requirements, such as providing the corresponding source code, and
follow the Scratch trademark policy; the build does not prepare what is needed
for that. Instead, we recommend that each person installs jtBrickTiles and builds
their own copy.
