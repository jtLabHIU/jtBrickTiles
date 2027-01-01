import base64
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import shutil
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WindowsCommandsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="jtBrickTiles test ")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.addon = self.root / "jtBrickTiles"
        self.scripts = self.addon / "scripts"
        self.scripts.mkdir(parents=True)
        for name in ("build", "build-editor.sh", "assemble-dist.sh", "start", "operation-locks.sh", "node-update-state.sh",
                     "windows-npm.sh", "windows-npm.ps1", "windows-environment.ps1", "windows-stop.ps1",
                     "windows-port-check.ps1", "windows-process-tree.ps1",
                     "windows-s3h-watch.ps1", "setup-windows-node.ps1",
                     "flash", "windows-flash.ps1"):
            shutil.copy2(ROOT / "scripts" / name, self.scripts / name)
        (self.scripts / "build-editor.sh").write_text(
            '#!/usr/bin/env bash\n'
            'echo "editor-build $*" >> "$CALLS"\n'
            'if [ "$EDITOR_BUILD_RESULT" = fail ]; then exit 1; fi\n'
        )
        self.desktop = self.root / "repository target" / "scratch-desktop"
        self.desktop.mkdir(parents=True)
        (self.addon / "repos").symlink_to(self.desktop.parent, target_is_directory=True)
        (self.desktop / "package.json").write_text("{}")
        binary = self.desktop / "node_modules/.bin"
        binary.mkdir(parents=True)
        for name in ("rimraf.cmd", "electron-builder.cmd"):
            (binary / name).touch()
        self.editor = self.desktop.parent / "scratch-editor"
        (self.editor / "packages/scratch-gui").mkdir(parents=True)
        (self.editor / "packages/scratch-gui/package.json").write_text("{}")
        (self.editor / "package.json").write_text("{}")
        (self.editor / "node_modules/.bin").mkdir(parents=True)
        (self.editor / "node_modules/.bin/webpack.cmd").touch()
        # Record that the dependencies and Desktop are prepared for this location and version.
        (self.editor / ".nvmrc").write_text("20\n")
        (self.addon / "logs").mkdir()
        self.state = self.addon / "logs/node-update.state"
        self.state.write_text(f"{self.editor.resolve()}\n{self.desktop.resolve()}\n20\n")
        self.commands = self.root / "commands"
        self.commands.mkdir()
        self.mock("wslpath", (
            'echo "$2" >> "$PATHS"\n'
            'if [ "$2" = "$FAIL_PATH" ]; then exit 1; fi\n'
            'if [ "$2" = "$HELPER" ]; then echo "Z:\\\\addon\\\\windows-npm.ps1";\n'
            'elif [ "$2" = "$SETUP_HELPER" ]; then echo "Z:\\\\addon\\\\setup-windows-node.ps1";\n'
            'elif [ "$2" = "$STOP_HELPER" ]; then echo "Z:\\\\addon\\\\windows-stop.ps1";\n'
            'elif [ "$2" = "$PORT_HELPER" ]; then echo "Z:\\\\addon\\\\windows-port-check.ps1";\n'
            'else printf "%s\\n" "$WINDOWS_REPO"; fi'
        ))
        self.mock("powershell.exe", (
            'printf "%s\\n" "$*" >> "$CALLS"\n'
            'echo "mock stdout: $*"\n'
            'echo "mock stderr: $*" >&2\n'
            'previous=""\n'
            'for argument in "$@"; do '
            'if [ "$previous" = "-Action" ] && [ -n "$FAIL_ACTION" ] && [ "$FAIL_ACTION" = "$argument" ]; then exit 7; fi; '
            'previous="$argument"; done'
        ))
        self.environment = os.environ.copy()
        self.environment.update(
            ETROBO_ADDON=str(self.root), ETROBO_OS="win",
            PATH=f"{self.commands}{os.pathsep}{self.environment['PATH']}",
            HELPER=str(self.scripts / "windows-npm.ps1"),
            STOP_HELPER=str(self.scripts / "windows-stop.ps1"),
            PORT_HELPER=str(self.scripts / "windows-port-check.ps1"),
            SETUP_HELPER=str(self.scripts / "setup-windows-node.ps1"),
            WINDOWS_REPO=r"C:\repository target\scratch-desktop",
            CALLS=str(self.root / "calls"), PATHS=str(self.root / "paths"),
            FAIL_ACTION="", FAIL_PATH="",
            # The versions that Windows reports: the one of nvm-windows, and the first one on PATH.
            NODE_VERSIONS="selected v20 C:\\nvm\\node.exe\r\npath v20 C:\\nvm\\node.exe\r\n",
            NODE_CHECKS=str(self.root / "node-checks"),
        )
        self.mock("node", 'echo "${WSL_NODE_VERSION-v20}"')

    def mock(self, name, body):
        path = self.commands / name
        if name == "powershell.exe":
            # Answer the check of the Node.js version separately, so that each test sees only its own calls.
            body = (
                'case "$*" in *"-Action node-versions")\n'
                'echo check >> "$NODE_CHECKS"; printf "%s" "$NODE_VERSIONS"; exit "${NODE_CHECK_RESULT:-0}" ;;\n'
                'esac\n' + body
            )
        path.write_text(f"#!/usr/bin/env bash\n{body}\n")
        path.chmod(0o755)

    def run_command(self, name, *args):
        return subprocess.run(
            ["bash", str(self.scripts / name), *args],
            env=self.environment, capture_output=True, text=True,
        )

    def test_build_uses_windows_actions_and_logs_failures(self):
        result = self.run_command("build", "desktop")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual(calls[0], "editor-build --rebuild --link")
        self.assertEqual([line.split()[-1] for line in calls[1:]], ["clean", "fetch", "compile"])
        self.assertTrue(all(self.environment["WINDOWS_REPO"] in line for line in calls[1:]))
        self.assertIn(str(self.desktop), (self.root / "paths").read_text().splitlines())
        log = self.addon / "logs/build_scratch-desktop.log"
        self.assertIn("mock stderr:", log.read_text())
        self.environment["FAIL_ACTION"] = "fetch"
        (self.root / "calls").unlink()
        result = self.run_command("build", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fetch failed", result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual(calls[0], "editor-build --rebuild --link")
        self.assertEqual([line.split()[-1] for line in calls[1:]], ["clean", "fetch"])
        self.assertNotIn("completed successfully", log.read_text())
        log.unlink()
        log.mkdir()
        (self.root / "calls").unlink()
        result = self.run_command("build", "desktop")
        self.assertIn("Could not write build log", result.stderr)
        self.assertEqual((self.root / "calls").read_text().splitlines(), ["editor-build --rebuild --link"])
        (self.root / "calls").unlink()
        self.environment["EDITOR_BUILD_RESULT"] = "fail"
        result = self.run_command("build", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scratch-editor build failed", result.stderr)
        self.assertEqual((self.root / "calls").read_text().splitlines(), ["editor-build --rebuild --link"])

    def test_editor_builds_workspaces_before_linking(self):
        shutil.copy2(ROOT / "scripts/build-editor.sh", self.scripts / "build-editor.sh")
        editor = self.editor
        self.environment.update(EDITOR=str(self.editor), DESKTOP=str(self.desktop))
        self.mock("powershell.exe", (
            'printf "%s\\n" "$*" >> "$CALLS"\n'
            'if [[ "$*" == *"-Action $FAIL_ACTION" ]] && [ -n "$FAIL_ACTION" ]; then exit 7; fi\n'
            'if [[ "$*" == *"-Action gui-dist" ]]; then '
            'mkdir -p "$EDITOR/packages/scratch-gui/dist"; '
            'touch "$EDITOR/packages/scratch-gui/dist/scratch-gui.js"; fi\n'
            'if [[ "$*" == *"-Action gui-link" ]] && [ -z "$MOCK_BAD_LINK" ]; then '
            'mkdir -p "$DESKTOP/node_modules/@scratch"; '
            'if [ ! -e "$DESKTOP/node_modules/@scratch/scratch-gui" ]; then '
            'ln -s "$EDITOR/packages/scratch-gui" "$DESKTOP/node_modules/@scratch/scratch-gui"; fi; fi'
        ))
        result = self.run_command("build-editor.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual([call.split()[-1] for call in calls], ["gui-clean", "gui-dist"])
        (self.root / "calls").unlink()
        result = self.run_command("build-editor.sh", "--rebuild", "--no-gui")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual(len(calls), 1)
        self.assertIn("-Workspace @scratch/scratch-vm -Action workspace-build", calls[0])
        (self.root / "calls").unlink()
        result = self.run_command("build-editor.sh", "--refresh", "--link")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual([call.split("-Workspace ")[1].split()[0] for call in calls[:6]], [
            f"@scratch/{name}" for name in
            ("task-herder", "scratch-storage", "scratch-svg-renderer", "scratch-paint",
             "scratch-render", "scratch-vm")
        ])
        self.assertEqual([call.split()[-1] for call in calls[6:]],
                         ["gui-clean", "gui-dist", "gui-register", "gui-link"])
        self.assertEqual((self.desktop / "node_modules/@scratch/scratch-gui").resolve(),
                         (editor / "packages/scratch-gui").resolve())
        (self.root / "calls").unlink()
        self.environment["FAIL_ACTION"] = "gui-dist"
        result = self.run_command("build-editor.sh", "--link")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("gui-dist failed", result.stderr)
        self.assertNotIn("gui-register", (self.root / "calls").read_text())

    def test_start_passes_rebuild_option_to_editor(self):
        helper = self.scripts / "build-editor.sh"
        helper.write_text('#!/usr/bin/env bash\nprintf "editor:%s\\n" "$*" >> "$CALLS"\n')
        result = self.run_command("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertFalse(any(line.startswith("editor:") for line in calls))
        self.assertTrue(any("-Action workspace-start" in line for line in calls))
        (self.root / "calls").unlink()
        result = self.run_command("start", "editor", "--rebuild")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("editor:--rebuild --no-gui", (self.root / "calls").read_text().splitlines())

    def test_start_editor_shows_manual_url_without_launching_browser(self):
        self.environment["PORT"] = "8765"
        for args in ((), ("editor",)):
            with self.subTest(args=args):
                (self.root / "calls").unlink(missing_ok=True)
                result = self.run_command("start", *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                calls = (self.root / "calls").read_text().splitlines()
                starts = [call for call in calls if "-Action workspace-start" in call]
                self.assertEqual(len(starts), 1)
                self.assertIn("-Port 8765", starts[0])
                self.assertFalse(any("windows-browser.ps1" in call for call in calls))
                self.assertIn("http://localhost:8765/", result.stdout)

    def test_start_writes_its_output_to_the_start_log(self):
        self.mock("powershell.exe", (
            'if [[ "$*" == *windows-port-check.ps1* ]]; then exit 0; fi\n'
            'echo "started $*" >> "$CALLS"\n'
            'echo "server output"\n'
            'echo "server warning" >&2'
        ))
        log = self.addon / "logs/start_scratch-editor.log"
        log.parent.mkdir(exist_ok=True)
        log.write_text("previous start\n")
        result = self.run_command("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("server output", result.stdout)
        self.assertIn("server warning", result.stderr)
        self.assertNotIn("server warning", result.stdout)
        content = log.read_text()
        self.assertIn("server output", content)
        self.assertIn("server warning", content)
        self.assertNotIn("previous start", content)

    def test_start_reports_progress_before_editor_check_finishes(self):
        helper = self.scripts / "build-editor.sh"
        helper.write_text(
            '#!/usr/bin/env bash\n'
            'touch "$ENTERED"\n'
            'while [ ! -e "$RELEASE" ]; do sleep 0.05; done\n'
        )
        self.environment.update(ENTERED=str(self.root / "entered"), RELEASE=str(self.root / "release"))
        process = subprocess.Popen(
            ["bash", str(self.scripts / "start"), "editor", "--rebuild"],
            env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(100):
                if (self.root / "entered").exists():
                    break
                time.sleep(0.05)
            else:
                self.fail("editor check did not start")
            self.assertNotIn("-Action workspace-start", (self.root / "calls").read_text())
            self.assertIsNone(process.poll())
        finally:
            (self.root / "release").touch()
            process.communicate(timeout=10)

    def test_build_desktop_rejects_missing_workspace(self):
        shutil.copy2(ROOT / "scripts/build-editor.sh", self.scripts / "build-editor.sh")
        (self.editor / "package.json").unlink()
        result = self.run_command("build", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scratch-editor repository not found", result.stderr)
        self.assertFalse((self.root / "calls").exists())

    def test_start_builds_editor_and_fetches_missing_assets(self):
        result = self.run_command("start", "desktop")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertIn("editor-build --rebuild --link", calls)
        self.assertTrue(any("-Action fetch" in line for line in calls))
        self.assertTrue(any("-Action compile" in line for line in calls))
        self.assertTrue(any("-Action start" in line for line in calls))
        self.environment["FAIL_ACTION"] = "start"
        result = self.run_command("start", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("desktop start failed", result.stderr)
        self.environment["FAIL_ACTION"] = ""
        self.environment["FAIL_ACTION"] = "fetch"
        (self.root / "calls").unlink()
        result = self.run_command("start", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fetch failed", result.stderr)
        self.assertNotIn("-Action start", (self.root / "calls").read_text())
        self.environment["EDITOR_BUILD_RESULT"] = "fail"
        (self.root / "calls").unlink()
        result = self.run_command("start", "desktop")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scratch-editor build failed", result.stderr)
        self.assertIn("editor-build --rebuild --link", (self.root / "calls").read_text().splitlines())

    def test_ctrl_c_stops_windows_start_and_returns_130(self):
        self.mock("powershell.exe", (
            'if [[ "$*" == *windows-stop.ps1* ]]; then echo stop >> "$CALLS"; exit 0; fi\n'
            'if [[ "$*" == *windows-port-check.ps1* ]]; then exit 0; fi\n'
            'echo started >> "$CALLS"\n'
            'for ((i = 0; i < 50; i++)); do sleep 0.1; done'
        ))
        process = subprocess.Popen(
            ["bash", str(self.scripts / "start")],
            env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(100):
                if (self.root / "calls").exists() and "started" in (self.root / "calls").read_text():
                    break
                time.sleep(0.05)
            else:
                self.fail("mock Windows npm did not start")
            os.kill(process.pid, signal.SIGINT)
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 130, stdout + stderr)
            self.assertEqual((self.root / "calls").read_text().splitlines(), ["started", "stop"])
            self.assertNotIn("editor start failed", stderr)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_ctrl_c_from_terminal_stops_windows_workspace_server(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        port = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command",
             "$s = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0); "
             "$s.Start(); [Console]::Write($s.LocalEndpoint.Port); $s.Stop()"],
            text=True,
        ).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles ctrl-c ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            workspace = root / "gui"
            workspace.mkdir()
            (root / "package.json").write_text(json.dumps({"private": True, "workspaces": ["gui"]}))
            (workspace / "package.json").write_text(json.dumps({
                "name": "@scratch/scratch-gui",
                "version": "1.0.0",
                "scripts": {"start": "node jtBrickTiles-stop-test.js"},
            }))
            (workspace / "jtBrickTiles-stop-test.js").write_text(
                "require('net').createServer().listen(Number(process.env.PORT), '::', "
                "() => console.log('TEST_LISTENER_PID=' + process.pid));\n"
            )
            shell = (
                'addon_dir="$1"; . "$addon_dir/scripts/windows-npm.sh"; '
                'windows_npm "$2" workspace-start "@scratch/scratch-gui" "$3"'
            )
            pid, master = pty.fork()
            if pid == 0:
                os.execvp("bash", ["bash", "-c", shell, "test", str(ROOT), str(root), port])
            output = b""
            listener_pid = None
            waited = False
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    ready, _, _ = select.select([master], [], [], 0.2)
                    if ready:
                        output += os.read(master, 8192)
                        match = re.search(rb"TEST_LISTENER_PID=(\d+)", output)
                        if match:
                            listener_pid = int(match.group(1))
                            break
                self.assertIsNotNone(listener_pid, output.decode(errors="replace"))
                os.write(master, b"\x03")
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    ready, _, _ = select.select([master], [], [], 0.1)
                    if ready:
                        try:
                            output += os.read(master, 8192)
                        except OSError:
                            pass
                    result, status = os.waitpid(pid, os.WNOHANG)
                    if result:
                        waited = True
                        break
                self.assertTrue(waited, output.decode(errors="replace"))
                self.assertEqual(os.waitstatus_to_exitcode(status), 130, output.decode(errors="replace"))
                command = (
                    f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId = {listener_pid}'; "
                    f"$l = Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue; "
                    "if ($null -ne $p -or $null -ne $l) { "
                    "Write-Output \"Remaining process: $($p.ProcessId); listener: $($l.OwningProcess)\"; exit 1 }; "
                    "exit 0"
                )
                result = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-Command", command],
                    capture_output=True, text=True, errors="replace", timeout=15,
                )
                self.assertEqual(result.returncode, 0, output.decode(errors="replace") + result.stdout + result.stderr)
            finally:
                if not waited:
                    os.kill(pid, signal.SIGINT)
                    for _ in range(50):
                        if os.waitpid(pid, os.WNOHANG)[0]:
                            waited = True
                            break
                        time.sleep(0.1)
                    if not waited:
                        os.kill(pid, signal.SIGKILL)
                        os.waitpid(pid, 0)
                os.close(master)
                if listener_pid is not None:
                    command = (
                        f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId = {listener_pid}'; "
                        "if ($null -ne $p -and $p.CommandLine -and "
                        "$p.CommandLine.Contains('jtBrickTiles-stop-test.js')) { Stop-Process -Id $p.ProcessId }"
                    )
                    subprocess.run(["powershell.exe", "-NoProfile", "-Command", command], timeout=15, check=True)

    def test_invalid_targets_missing_dependencies_and_path_failures(self):
        for name in ("build", "start"):
            for args in (("devserv",), ("unknown",), ("desktop", "extra")):
                result = self.run_command(name, *args)
                self.assertNotEqual(result.returncode, 0)
        (self.desktop / "node_modules/.bin/electron-builder.cmd").unlink()
        result = self.run_command("build", "desktop")
        self.assertIn("scratch-desktop or its Windows dependencies are missing", result.stderr)
        (self.desktop / "node_modules/.bin/electron-builder.cmd").touch()
        self.environment["FAIL_PATH"] = str(self.desktop)
        result = self.run_command("build", "desktop")
        self.assertIn("Could not convert", result.stdout)
        self.assertEqual((self.root / "calls").read_text().splitlines(), ["editor-build --rebuild --link"])
        (self.root / "calls").unlink()
        self.environment["FAIL_PATH"] = ""
        self.environment["WINDOWS_REPO"] = r"\\wsl.localhost\Ubuntu\repository"
        result = self.run_command("build", "desktop")
        self.assertIn("requires a repository on a Windows drive", result.stderr)
        self.assertFalse((self.root / "calls").exists())

    def prepare_dist(self):
        """Create the micro:bit programs and the Desktop build that are put into the jtS3H package."""
        microbit = self.desktop.parent / "pxt-jtbricktiles/microbit"
        for program in ("jtbricktiles-uart", "jtbricktiles-gatt"):
            (microbit / program / "licenses").mkdir(parents=True)
            for name in (f"{program}-v1.hex", f"{program}-v2.hex", "README.md", "THIRD_PARTY_NOTICES.md",
                         "licenses/Apache-2.0.txt", "main.ts"):
                (microbit / program / name).write_text(name)
        (microbit / "jtbricktiles-gatt-check").mkdir()
        (microbit / "jtbricktiles-gatt-check/main.ts").write_text("check")
        output = self.desktop / "dist/win-unpacked"
        output.mkdir(parents=True)
        (output / "Scratch 3.exe").write_bytes(b"desktop")
        return microbit, output

    def test_s3h_and_dist_create_combined_package(self):
        microbit, desktop_output = self.prepare_dist()
        s3h = self.desktop.parent / "s3h"
        built = s3h / "jtS3H-win32-x64"
        package = self.desktop.parent / "jtBrickTiles-win32-x64"
        self.environment["PACKAGE"] = str(built)
        s3h.mkdir()
        (s3h / "scripts").mkdir()
        (s3h / "scripts/build.command").write_text(
            'printf "s3h-build %s\\n" "$*" >> "$CALLS"\n'
            'if [ "$FAIL_S3H_BUILD" == "yes" ]; then echo "s3h failure" >&2; exit 1; fi\n'
            'rm -rf "$PACKAGE"; mkdir "$PACKAGE"; touch "$PACKAGE/jtS3H.exe"\n'
        )
        result = self.run_command("build", "s3h")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text()
        self.assertIn("s3h-build --overwrite\n", calls)
        self.assertNotIn("editor-build", calls)
        # The jtS3H package becomes the distribution folder, with the entrance named after the whole system.
        self.assertFalse(built.exists())
        self.assertTrue((package / "jtBrickTiles.exe").is_file())
        self.assertFalse((package / "jtS3H.exe").exists())
        # The folder has Desktop and the micro:bit programs, but not the check program.
        self.assertEqual((package / "win-unpacked/Scratch 3.exe").read_bytes(), b"desktop")
        self.assertEqual(sorted(path.name for path in (package / "microbit").iterdir()),
                         ["jtbricktiles-gatt", "jtbricktiles-uart"])
        for name in ("jtbricktiles-uart-v2.hex", "licenses/Apache-2.0.txt", "main.ts"):
            self.assertEqual((package / "microbit/jtbricktiles-uart" / name).read_text(), name)

        # The existing folder is replaced, not merged.
        (package / "marker").touch()
        (self.root / "calls").unlink()
        result = self.run_command("build", "dist")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text()
        self.assertIn("editor-build --refresh --link", calls)
        self.assertFalse((package / "marker").exists())
        self.assertLess(calls.index("-Action package-dir"), calls.index("s3h-build"))

        # A running distribution folder stops both before anything is built.
        self.assertLess(calls.index("-Directory"), calls.index("editor-build"))
        self.mock("powershell.exe", 'printf "%s\\n" "$*" >> "$CALLS"; exit 1')
        for target in ("s3h", "dist"):
            (self.root / "calls").unlink()
            result = self.run_command("build", target)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot be assembled", result.stderr)
            calls = (self.root / "calls").read_text()
            self.assertIn("-Directory", calls)
            self.assertNotIn("editor-build", calls)
            self.assertNotIn("s3h-build", calls)
            self.assertTrue((package / "jtBrickTiles.exe").is_file())
        self.mock("powershell.exe", 'printf "%s\\n" "$*" >> "$CALLS"')

        # A missing file stops before anything is built, and keeps the existing package.
        (package / "marker").touch()
        hex_file = microbit / "jtbricktiles-gatt/jtbricktiles-gatt-v2.hex"
        hex_file.unlink()
        for target in ("s3h", "dist"):
            (self.root / "calls").unlink(missing_ok=True)
            result = self.run_command("build", target)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("jtbricktiles-gatt-v2.hex", result.stdout + result.stderr)
            calls = (self.root / "calls").read_text() if (self.root / "calls").exists() else ""
            self.assertNotIn("editor-build", calls)
            self.assertNotIn("s3h-build", calls)
            self.assertTrue((package / "marker").exists())
        hex_file.write_text("hex")
        (desktop_output / "Scratch 3.exe").unlink()
        result = self.run_command("build", "s3h")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Scratch Desktop build not found", result.stdout)
        self.assertTrue((package / "marker").exists())
        (desktop_output / "Scratch 3.exe").write_bytes(b"desktop")

        # A failure while assembling keeps the existing folder and leaves no temporary folder.
        result = self.run_command("assemble-dist.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("jtS3H package not found", result.stderr)
        built.mkdir()
        (built / "jtS3H.exe").touch()
        (built / "microbit").mkdir()
        result = self.run_command("assemble-dist.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not create the microbit folder", result.stderr)
        self.assertTrue((package / "marker").exists())
        self.assertFalse(list(self.desktop.parent.glob(".jtBrickTiles-build-*")))

        self.environment["FAIL_S3H_BUILD"] = "yes"
        result = self.run_command("build", "s3h")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("s3h packaging failed", result.stderr)
        self.assertIn("s3h failure", (self.addon / "logs/build_s3h.log").read_text())

    def test_build_microbit_runs_the_builder_of_the_extension(self):
        builder = self.desktop.parent / "pxt-jtbricktiles/microbit/build.sh"
        result = self.run_command("build", "microbit")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pxt-jtbricktiles is missing", result.stderr)
        builder.parent.mkdir(parents=True)
        builder.write_text('echo "microbit-build $*" >> "$CALLS"\necho "builder output"\nexit "${BUILDER_RESULT:-0}"\n')
        self.mock("npx", "exit 0")
        for args, expected in (((), ""), (("uart",), "uart"), (("gatt",), "gatt")):
            result = self.run_command("build", "microbit", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((self.root / "calls").read_text().splitlines()[-1].strip(),
                             f"microbit-build {expected}".strip())
        self.assertIn("builder output", (self.addon / "logs/build_pxt-jtbricktiles.log").read_text())
        self.environment["BUILDER_RESULT"] = "1"
        result = self.run_command("build", "microbit")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("were not replaced", result.stderr)

        # Only the names of the shipped programs are accepted, after the target.
        (self.root / "calls").unlink()
        for args in (("microbit", "gatt-check"), ("microbit", "uart", "gatt"), ("microbit", "--refresh"),
                     ("uart",), ("editor", "uart")):
            self.assertNotEqual(self.run_command("build", *args).returncode, 0, args)
        # Two commands do not use the hex files at the same time.
        lock = self.addon / "logs/operation-pxt.lock"
        with subprocess.Popen(["flock", str(lock), "-c", "echo locked; read line"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
            self.assertEqual(holder.stdout.readline(), "locked\n")
            for command in (("build", "microbit"), ("flash",)):
                result = self.run_command(*command)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("already being used", result.stderr)
            holder.communicate("\n", timeout=10)
        self.assertFalse((self.root / "calls").exists())

    def test_flash_passes_the_hex_files_of_the_program(self):
        self.prepare_dist()
        self.mock("wslpath", 'printf "%s\\n" "$2"')
        for args, program in (((), "uart"), (("uart",), "uart"), (("gatt",), "gatt")):
            result = self.run_command("flash", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            call = (self.root / "calls").read_text().splitlines()[-1]
            folder = self.desktop.parent / f"pxt-jtbricktiles/microbit/jtbricktiles-{program}"
            self.assertIn(f"-V1Hex {folder}/jtbricktiles-{program}-v1.hex", call)
            self.assertIn(f"-V2Hex {folder}/jtbricktiles-{program}-v2.hex", call)
        (self.root / "calls").unlink()
        for args in (("gatt-check",), ("uart", "gatt"), ("uart", "a.hex"), ("a.hex", "b.hex", "c.hex"), ("--again",)):
            result = self.run_command("flash", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Invalid flash arguments", result.stderr)
        (folder / "jtbricktiles-gatt-v1.hex").unlink()
        result = self.run_command("flash", "gatt")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("jtbricktiles-gatt-v1.hex", result.stderr)
        self.assertFalse((self.root / "calls").exists())
        self.mock("powershell.exe", "exit 1")
        result = self.run_command("flash")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("was not written", result.stderr)

    def test_flash_takes_hex_files(self):
        self.mock("wslpath", 'printf "%s\n" "$2"')
        one, two = self.root / "my program.hex", self.root / "another.hex"
        for path in (one, two):
            path.write_text("hex")
        # The programs of jtBrickTiles are not needed, and their lock is not taken.
        for args, second in (((str(one),), one), ((str(one), str(two)), two)):
            result = self.run_command("flash", *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((self.root / "calls").read_text().splitlines()[-1].endswith(f"-V1Hex {one} -V2Hex {second}"))
        self.assertFalse((self.addon / "logs/operation-pxt.lock").exists())
        (self.root / "calls").unlink()
        result = self.run_command("flash", str(self.root / "none.hex"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("none.hex", result.stderr)
        self.assertNotIn("repos pull", result.stderr)
        self.assertFalse((self.root / "calls").exists())

    def test_flash_repeat_tells_the_numbers_after_ctrl_c(self):
        self.prepare_dist()
        self.mock("wslpath", 'printf "%s\n" "$2"')
        for lines, status, expected in (
            ("#total 1 0\\r\\n#total 3 0\\r\\n", 0, "Finished. Written: 3, failed: 0"),
            ("#total 2 1\\n", 1, "Finished. Written: 2, failed: 1"),
            ("#total 1 0\\n#writing V2\\n", 1, "Stopped while writing to a micro:bit V2"),
            ("", 0, "Finished. Written: 0, failed: 0"),
        ):
            self.mock("powershell.exe", f'echo "$*" >> "$CALLS"; printf "{lines}"; echo ready; exec sleep 20')
            # Ctrl+C reaches every process of the terminal.
            process = subprocess.Popen(
                ["bash", str(self.scripts / "flash"), "--repeat"], env=self.environment, start_new_session=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            output = ""
            while "ready" not in output:
                line = process.stdout.readline()
                self.assertTrue(line, output)
                output += line
            os.killpg(process.pid, signal.SIGINT)
            output += process.communicate(timeout=10)[0]
            self.assertEqual(process.returncode, status, output)
            self.assertIn(expected, output)
            self.assertIn("will be replaced", output)
            self.assertIn("Close the tabs of MakeCode first", output)
            self.assertNotIn("#", output)
        call = (self.root / "calls").read_text().splitlines()[-1]
        self.assertIn("jtbricktiles-uart-v1.hex", call)
        self.assertTrue(call.endswith("-Repeat"))
        self.mock("powershell.exe", "echo broken; exit 3")
        result = self.run_command("flash", "gatt", "--repeat")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stopped unexpectedly (exit code 3)", result.stderr)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_flash_chooses_the_hex_and_checks_the_result(self):
        lines, errors = self.run_windows_flash(r"""
    Test-Flash 'v1' @{jtTestA = '9901000012345'}
    Test-Flash 'v2' @{jtTestA = '9904000012345'}
    Test-Flash 'copy-error' @{jtTestA = '9904000012345'} -broken yes
    Test-Flash 'refused' @{jtTestA = '9904000012345'} -reason 'The transfer timed out.'
    Test-Flash 'stuck' @{jtTestA = '9904000012345'} -reason stuck
    Test-Flash 'none' @{}
    Test-Flash 'two' @{jtTestA = '9904000012345'; jtTestB = '9901000012345'}
    Test-Flash 'unknown' @{jtTestA = '1234000012345'}
    Test-Flash 'maintenance' @{jtTestA = '9904000012345'} -label MAINTENANCE
    Test-Flash 'both-v1' @{jtTestA = '9900000012345'} -v1 both -v2 both
    Test-Flash 'both-v2' @{jtTestA = '9906000012345'} -v1 both -v2 both
    Test-Flash 'only-v2-v1' @{jtTestA = '9901000012345'} -v1 v2 -v2 v2
    Test-Flash 'only-v2-v2' @{jtTestA = '9904000012345'} -v1 v2 -v2 v2
    Test-Flash 'only-v1-v2' @{jtTestA = '9904000012345'} -v1 v1 -v2 v1
    Test-Flash 'small-v2' @{jtTestA = '9904000012345'} -v1 both -v2 v1
    Test-Flash 'broken-hex' @{jtTestA = '9904000012345'} -v1 cut -v2 cut
""")
        self.assertEqual([line for line in lines if not line.startswith(("Writing", "The program"))], [
            "v1 0 v1", "v2 0 v2", "copy-error 0 v2", "refused 1 v2", "stuck 1 v2", "none 1 nothing",
            "two 1 nothing", "unknown 1 nothing", "maintenance 1 nothing", "both-v1 0 both", "both-v2 0 both",
            "only-v2-v1 1 nothing", "only-v2-v2 0 v2", "only-v1-v2 1 nothing", "small-v2 0 v1", "broken-hex 1 nothing",
        ], errors)
        for message in ("The transfer timed out.", "did not finish", "No micro:bit was found",
                        "2 micro:bits are connected", "Unknown micro:bit version: 1234", "maintenance mode",
                        "only for the micro:bit V2, but a V1", "only for the micro:bit V1, but a V2",
                        "not a complete hex file"):
            self.assertIn(message, errors)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_flash_repeats_with_the_next_micro_bit(self):
        # Each pause changes what is connected: the drives, and the USB devices left without a drive.
        lines, errors = self.run_windows_flash(r"""
    $a = @{jtTestA = '9901000012345'}; $b = @{jtTestB = '9904000012345'}; $bad = 'The transfer timed out.'
    $global:steps = @(
        @{boards = $a}, @{boards = $a}, @{boards = @{}; usb = '9901000012345'}, @{boards = @{}},
        # The second writing succeeds.
        @{boards = $b; reason = $bad}, @{boards = $b}, @{boards = @{}},
        # The second writing fails too.
        @{boards = $b; reason = $bad}, @{boards = $b; reason = $bad}, @{boards = @{}},
        # Pulled out after the failure.
        @{boards = $b; reason = $bad}, @{boards = @{}},
        @{boards = $b}, @{boards = @{}},
        @{boards = @{jtTestA = '9901000012345'; jtTestB = '9904000012345'}}, @{boards = @{}}, @{boards = $a}
    )
    function global:Start-Sleep {
        $global:step++
        if ($global:step -gt $global:steps.Count) { throw 'the end' }
        $now = $global:steps[$global:step - 1]
        $global:boards = $now.boards; $global:usb = $now.usb; $global:reason = $now.reason
    }
    $global:step = 0
    foreach ($letter in 'jtTestA', 'jtTestB') { Add-Drive $letter '9901000012345' }
    Microsoft.PowerShell.Management\Set-Content 'jtTestB:\DETAILS.TXT' @('Unique ID: 9904000012345', 'Remount count: 0')
    $global:boards = @{}; $global:label = 'MICROBIT'; $global:counting = $true
    try { & 'HELPER' -V1Hex (Join-Path $base 'v1.hex') -V2Hex (Join-Path $base 'v2.hex') -Repeat -TimeoutSeconds 1 }
    catch { "$_" }
""")
        connect = "Connect the next micro:bit. Press Ctrl+C to finish."
        again = "The writing failed: The transfer timed out. Writing once more."
        failed = ("Failed: The micro:bit refused the hex: The transfer timed out. "
                  "Close the tabs of MakeCode, connect it directly, not through a USB hub, and try again.")
        self.assertEqual(lines, [
            connect,
            "#writing V1", "Writing to the micro:bit V1 on jtTestA:\\", "The program was written to the micro:bit V1.",
            "#total 1 0", "Disconnect this micro:bit.", connect,
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", again,
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", "The program was written to the micro:bit V2.",
            "#total 2 0", "Disconnect this micro:bit.", connect,
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", again,
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", failed,
            "#total 1 1", "Disconnect this micro:bit.", connect,
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", failed, "#total 1 1", connect,
            # The same one again, which counts once.
            "#writing V2", "Writing to the micro:bit V2 on jtTestB:\\", "The program was written to the micro:bit V2.",
            "#total 2 0", "Disconnect this micro:bit.", connect,
            "2 micro:bits are connected. Leave only the one to write to.", connect,
            "#writing V1", "Writing to the micro:bit V1 on jtTestA:\\", "The program was written to the micro:bit V1.",
            "#total 2 0", "Disconnect this micro:bit.", "the end",
        ], errors)

    def run_windows_flash(self, calls):
        """Run windows-flash.ps1 in Windows PowerShell with the commands of a test."""
        # Replace the drives of the micro:bits with folders, and the copy with one that remounts the drive.
        script = r"""
$ErrorActionPreference = 'Stop'
$base = Join-Path ([IO.Path]::GetTempPath()) ('jtbricktiles flash ' + [guid]::NewGuid())
$null = New-Item -ItemType Directory $base
try {
    # Small hex files: the V2 has more memory, and a hex for both has records of the type 0A.
    $end = ':00000001FF'
    Set-Content (Join-Path $base 'v1.hex') ':020000040003F7', ':0400000001020304F2', ':020000041000EA', $end
    Set-Content (Join-Path $base 'v2.hex') ':020000040007F3', ':0400000001020304F2', $end
    Set-Content (Join-Path $base 'both.hex') ':020000040000FA', ':0400000A9900C0DEBB', ':020000040007F3', $end
    Set-Content (Join-Path $base 'cut.hex') ':020000040000FA', ':0400000001020304F2'
    function global:Set-Details($letter, $id, $count) {
        Microsoft.PowerShell.Management\Set-Content "${letter}:\DETAILS.TXT" @("Unique ID: $id", "Remount count: $count")
    }
    function global:Get-PnpDevice($InstanceId, $ErrorAction) {
        if ($InstanceId -eq "USB\VID_0D28&PID_0204\$global:usb") { [pscustomobject]@{Status = 'OK'} }
    }
    function global:Get-Volume {
        foreach ($letter in $global:boards.Keys) {
            [pscustomobject]@{DriveLetter = $letter; FileSystemLabel = $global:label}
        }
    }
    function global:Copy-Item($LiteralPath, $Destination, [switch]$Force) {
        $letter = $Destination.Split(':')[0]
        $global:written = [IO.Path]::GetFileNameWithoutExtension($LiteralPath)
        if ($global:reason -eq 'stuck') { return }
        $global:count++
        Set-Details $letter $global:boards[$letter] $global:count
        Remove-Item "${letter}:\FAIL.TXT" -ErrorAction SilentlyContinue
        if ($global:reason) { Set-Content "${letter}:\FAIL.TXT" $global:reason }
        if ($global:broken) { throw 'device lost' }
    }
    $number = 0
    function Add-Drive($letter, $id) {
        $script:number++
        $root = Join-Path $base "drive$script:number"
        $null = New-Item -ItemType Directory $root
        if (Get-PSDrive $letter -ErrorAction SilentlyContinue) { Remove-PSDrive $letter -Scope Global }
        $null = New-PSDrive $letter FileSystem $root -Scope Global
        Set-Details $letter $id 0
    }
    function Test-Flash($name, $boards, $label = 'MICROBIT', $reason, $broken, $v1 = 'v1', $v2 = 'v2') {
        $global:boards = $boards; $global:label = $label; $global:reason = $reason; $global:broken = $broken
        $global:written = 'nothing'
        foreach ($letter in $boards.Keys) { Add-Drive $letter $boards[$letter] }
        $null = & 'HELPER' -V1Hex (Join-Path $base "$v1.hex") -V2Hex (Join-Path $base "$v2.hex") -ReadySeconds 0 -TimeoutSeconds 1
        "$name $LASTEXITCODE $global:written"
    }
CALLS}
finally { Remove-Item -LiteralPath $base -Recurse -Force }
"""
        helper = subprocess.check_output(
            ["wslpath", "-w", str(ROOT / "scripts/windows-flash.ps1")], text=True).strip()
        encoded = base64.b64encode(("$ProgressPreference = 'SilentlyContinue'\n" +
                                    script.replace("CALLS", calls).replace("HELPER", helper)).encode("utf-16-le")).decode()
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, text=True, errors="replace", timeout=60,
        )
        return [line.strip() for line in result.stdout.splitlines()], result.stderr

    def test_start_s3h_does_not_build_and_port_conflicts_abort(self):
        s3h = self.desktop.parent / "s3h"
        (s3h / "node_modules/electron/dist").mkdir(parents=True)
        (s3h / "node_modules/electron/dist/electron.exe").touch()
        (s3h / "package.json").write_text("{}")
        result = self.run_command("start", "s3h")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = (self.root / "calls").read_text()
        self.assertIn("-Port 5963", calls)
        self.assertIn("-Action s3h-start", calls)
        self.assertNotIn("editor-build", calls)

        (self.root / "calls").unlink()
        (s3h / "node_modules/electron/dist/electron.exe").unlink()
        result = self.run_command("start", "s3h")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Run jtBrickTiles install first", result.stderr)
        self.assertNotIn("-Action s3h-start", (self.root / "calls").read_text())

        (self.root / "calls").unlink()
        self.mock("powershell.exe", 'echo "$*" >> "$CALLS"; exit 1')
        result = self.run_command("start", "editor")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("port 8601 is unavailable", result.stderr)
        self.assertNotIn("-Action workspace-start", (self.root / "calls").read_text())

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_running_check_finds_a_running_executable(self):
        def windows(command):
            return subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", command], text=True).strip()

        def wsl(option, path):
            return subprocess.check_output(["wslpath", option, str(path)], text=True).strip()

        with tempfile.TemporaryDirectory(
            prefix="jtbricktiles running ", dir=wsl("-u", windows("[Console]::Write($env:TEMP)")),
        ) as directory:
            executable = Path(directory) / "win-unpacked/Test App.exe"
            executable.parent.mkdir()
            shutil.copyfile(Path(wsl("-u", windows("[Console]::Write($env:SystemRoot)"))) / "System32/cmd.exe", executable)
            executable.chmod(0o755)

            def check():
                return subprocess.run(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                     wsl("-w", ROOT / "scripts/windows-check-running.ps1"), "-Directory", wsl("-w", directory)],
                    capture_output=True, text=True, errors="replace", timeout=30,
                )

            process = subprocess.Popen([str(executable), "/d", "/k", "echo ready"],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                self.assertTrue(process.stdout.readline())
                result = check()
                self.assertEqual(result.returncode, 1)
                self.assertIn("Test App.exe", result.stderr)
            finally:
                process.stdin.write(b"exit\r\n")
                process.stdin.close()
                process.wait(timeout=30)
                process.stdout.close()
            # Windows may take a moment to release the executable.
            for _ in range(20):
                result = check()
                if result.returncode == 0:
                    break
                time.sleep(0.5)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_port_check_detects_ipv4_and_ipv6_listeners(self):
        helper = subprocess.check_output(
            ["wslpath", "-w", str(ROOT / "scripts/windows-port-check.ps1")], text=True,
        ).strip()
        environment = os.environ.copy()
        environment["PORT_CHECK_HELPER"] = helper
        environment["WSLENV"] = f"{environment.get('WSLENV', '')}:PORT_CHECK_HELPER".lstrip(":")
        command = (
            "$addresses = @([Net.IPAddress]::Any, [Net.IPAddress]::Loopback, "
            "[Net.IPAddress]::IPv6Any, [Net.IPAddress]::IPv6Loopback); "
            "foreach ($address in $addresses) { "
            "$listener = [Net.Sockets.TcpListener]::new($address, 0); "
            "try { $listener.Start(); $port = $listener.LocalEndpoint.Port; "
            "& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $env:PORT_CHECK_HELPER -Port $port 2>$null; "
            "if ($LASTEXITCODE -eq 0) { throw \"Missed listener on $address\" } } "
            "finally { $listener.Stop() }; "
            "& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $env:PORT_CHECK_HELPER -Port $port; "
            "if ($LASTEXITCODE -ne 0) { throw \"Free port $port was rejected\" } }; "
            "Write-Output 'IPv4 and IPv6 port checks passed'"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            env=environment, capture_output=True, text=True, errors="replace", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("IPv4 and IPv6 port checks passed", result.stdout)

    def test_same_target_lock_does_not_block_independent_s3h(self):
        s3h = self.desktop.parent / "s3h"
        (s3h / "node_modules/electron/dist").mkdir(parents=True)
        (s3h / "node_modules/electron/dist/electron.exe").touch()
        (s3h / "package.json").write_text("{}")
        (self.addon / "logs").mkdir(exist_ok=True)
        lock = self.addon / "logs/operation-editor.lock"
        release = self.root / "release"
        entered = self.root / "entered"
        process = subprocess.Popen(
            ["flock", str(lock), "bash", "-c",
             'touch "$1"; while [ ! -e "$2" ]; do sleep 0.05; done', "lock", str(entered), str(release)],
        )
        try:
            for _ in range(100):
                if entered.exists():
                    break
                time.sleep(0.05)
            else:
                self.fail("editor lock was not acquired")
            result = self.run_command("start", "editor")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("editor is already being built or run", result.stderr)
            self.assertIn("stop it with Ctrl+C in its terminal", result.stderr)
            result = self.run_command("build", "editor")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("editor is already being built or run by another jtBrickTiles command", result.stderr)
            self.assertIn('press Ctrl+C in the terminal running "jtBrickTiles start editor"', result.stderr)
            result = self.run_command("start", "s3h")
            self.assertEqual(result.returncode, 0, result.stderr)
        finally:
            release.touch()
            process.wait(timeout=10)

    def test_running_start_requires_confirmation_before_replacement(self):
        self.mock("powershell.exe", (
            'if [[ "$*" == *windows-stop.ps1* ]]; then echo stop >> "$CALLS"; exit 0; fi\n'
            'if [[ "$*" == *windows-port-check.ps1* ]]; then exit 0; fi\n'
            'echo started >> "$CALLS"\n'
            'exec sleep 30'
        ))
        first = subprocess.Popen(
            ["bash", str(self.scripts / "start")], env=self.environment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        second = None
        master = None
        try:
            for _ in range(100):
                if (self.root / "calls").exists() and "started" in (self.root / "calls").read_text():
                    break
                time.sleep(0.05)
            else:
                self.fail("first start did not launch")

            result = self.run_command("start")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("interactive confirmation is required", result.stderr)
            self.assertIsNone(first.poll())

            master, slave = pty.openpty()
            second = subprocess.Popen(
                ["bash", str(self.scripts / "start")], env=self.environment,
                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            os.close(slave)
            os.write(master, b"n\n")
            _, stderr = second.communicate(timeout=10)
            self.assertNotEqual(second.returncode, 0)
            self.assertIn("was not stopped", stderr)
            self.assertIsNone(first.poll())
            os.close(master)
            master = None

            master, slave = pty.openpty()
            second = subprocess.Popen(
                ["bash", str(self.scripts / "start")], env=self.environment,
                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            os.close(slave)
            os.write(master, b"y\n")
            for _ in range(200):
                if (self.root / "calls").read_text().splitlines().count("started") == 2:
                    break
                if second.poll() is not None:
                    self.fail(second.communicate()[1])
                time.sleep(0.05)
            else:
                self.fail("replacement start did not launch")
            first.communicate(timeout=10)
            self.assertEqual(first.returncode, 130)
            os.kill(second.pid, signal.SIGINT)
            second.communicate(timeout=10)
            self.assertEqual(second.returncode, 130)
            self.assertFalse((self.addon / "logs/operation-start-editor").exists())
        finally:
            if master is not None:
                os.close(master)
            for process in (first, second):
                if process is not None and process.poll() is None:
                    os.kill(process.pid, signal.SIGINT)
                    process.communicate(timeout=10)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_port_owner_requires_confirmation(self):
        helper = subprocess.check_output(
            ["wslpath", "-w", str(ROOT / "scripts/windows-port-check.ps1")], text=True,
        ).strip()
        listener = (
            "$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, [int]$env:TEST_PORT); "
            "$listener.Start(); try { Start-Sleep -Seconds 60 } finally { $listener.Stop() }"
        )
        encoded = base64.b64encode(listener.encode("utf-16le")).decode("ascii")
        environment = os.environ.copy()
        environment["PORT_CHECK_HELPER"] = helper
        environment["LISTENER_SCRIPT"] = encoded
        environment["WSLENV"] = (
            f"{environment.get('WSLENV', '')}:PORT_CHECK_HELPER:LISTENER_SCRIPT".lstrip(":")
        )
        command = (
            "$ErrorActionPreference = 'Stop'; "
            "$probe = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0); "
            "$probe.Start(); $env:TEST_PORT = [string]$probe.LocalEndpoint.Port; $probe.Stop(); "
            "$child = Start-Process powershell.exe -ArgumentList @('-NoProfile', '-EncodedCommand', "
            "$env:LISTENER_SCRIPT) -WindowStyle Hidden -PassThru; "
            "try { "
            "$ready = $false; for ($i = 0; $i -lt 50; $i++) { "
            "if (Get-NetTCPConnection -LocalPort ([int]$env:TEST_PORT) -State Listen "
            "-ErrorAction SilentlyContinue) { $ready = $true; break }; Start-Sleep -Milliseconds 200 }; "
            "if (-not $ready) { throw 'Test listener did not start' }; "
            "$ErrorActionPreference = 'Continue'; "
            "'n' | & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $env:PORT_CHECK_HELPER "
            "-Port $env:TEST_PORT -AllowStop 2>$null; "
            "$ErrorActionPreference = 'Stop'; "
            "if ($LASTEXITCODE -eq 0 -or $child.HasExited) { throw 'Declined stop was not respected' }; "
            "'y' | & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $env:PORT_CHECK_HELPER "
            "-Port $env:TEST_PORT -AllowStop; "
            "if ($LASTEXITCODE -ne 0) { throw 'Confirmed stop failed' }; "
            "$child.WaitForExit(5000) | Out-Null; if (-not $child.HasExited) { throw 'Listener still running' }; "
            "Write-Output 'Confirmed port owner stopped' "
            "} finally { if (-not $child.HasExited) { Stop-Process -Id $child.Id } }"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            env=environment, capture_output=True, text=True, errors="replace", timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Confirmed port owner stopped", result.stdout)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell is required")
    def test_s3h_watcher_restarts_for_source_changes_only(self):
        repository = self.root / "watch-repository"
        (repository / "node_modules/electron/dist").mkdir(parents=True)
        (repository / "node_modules/electron/dist/electron.exe").touch()
        (repository / "src").mkdir()
        (repository / "extensions").mkdir()
        log = self.root / "watch-calls"
        environment = self.environment.copy()
        environment.update(WATCH_DIR=str(repository), WATCH_LOG=str(log),
                           WATCH_SCRIPT=str(ROOT / "scripts/windows-s3h-watch.ps1"))
        command = (
            "$global:created = Get-Date; "
            "function Get-CimInstance { param($ClassName, $Filter) "
            "[pscustomobject]@{ProcessId=123; ParentProcessId=1; Name='electron.exe'; CreationDate=$global:created} }; "
            "Remove-Item Alias:kill; "
            "function kill { [CmdletBinding()] param([int]$Id) Add-Content -LiteralPath $env:WATCH_LOG -Value 'stop' }; "
            "function Start-Process { param($FilePath, $ArgumentList, $WorkingDirectory, "
            "[switch]$NoNewWindow, [switch]$PassThru) "
            "Add-Content -LiteralPath $env:WATCH_LOG -Value 'start'; "
            "Add-Content -LiteralPath \"$env:WATCH_LOG-args\" -Value ($ArgumentList -join ' '); "
            "$p = [pscustomobject]@{Id=123; HasExited=$false}; "
            "$p | Add-Member -MemberType ScriptMethod -Name Refresh -Value {}; return $p }; "
            "& $env:WATCH_SCRIPT -Directory $env:WATCH_DIR -StartToken jtBrickTiles-start-watch1"
        )
        process = subprocess.Popen(
            ["pwsh", "-NoProfile", "-Command", command], env=environment,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(100):
                if log.exists() and "start" in log.read_text():
                    break
                if process.poll() is not None:
                    self.fail(process.communicate()[1])
                time.sleep(0.05)
            else:
                self.fail("s3h watcher did not start")
            (repository / "node_modules/ignored.js").write_text("ignored")
            (repository / "extensions/ignored.js").write_text("ignored")
            time.sleep(1)
            self.assertEqual(log.read_text().splitlines(), ["start"])
            (repository / "src/change.js").write_text("changed")
            for _ in range(100):
                if log.read_text().splitlines() == ["start", "stop", "start"]:
                    break
                if process.poll() is not None:
                    self.fail(process.communicate()[1])
                time.sleep(0.05)
            else:
                self.fail(f"s3h did not restart: {log.read_text()}")
            # Each launch is marked so that windows-stop.ps1 can find Electron by itself.
            self.assertEqual(Path(f"{log}-args").read_text().splitlines(),
                             [". --jtBrickTiles-start=jtBrickTiles-start-watch1"] * 2)
        finally:
            if process.poll() is None:
                process.terminate()
            process.communicate(timeout=10)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell is required")
    def test_s3h_watcher_exits_on_normal_close_and_retries_failed_launch(self):
        repository = self.root / "watch-exit-repository"
        (repository / "node_modules/electron/dist").mkdir(parents=True)
        (repository / "node_modules/electron/dist/electron.exe").touch()
        (repository / "src").mkdir()
        log = self.root / "watch-exit-calls"
        environment = self.environment.copy()
        environment.update(WATCH_DIR=str(repository), WATCH_LOG=str(log),
                           WATCH_SCRIPT=str(ROOT / "scripts/windows-s3h-watch.ps1"))
        command = (
            "$global:created = Get-Date; $global:count = 0; "
            "function Get-CimInstance { param($ClassName, $Filter) "
            "[pscustomobject]@{ProcessId=123; ParentProcessId=1; Name='electron.exe'; CreationDate=$global:created} }; "
            "Remove-Item Alias:kill; function kill { [CmdletBinding()] param([int]$Id) }; "
            "function Start-Process { param($FilePath, $ArgumentList, $WorkingDirectory, "
            "[switch]$NoNewWindow, [switch]$PassThru) "
            "$global:count++; Add-Content -LiteralPath $env:WATCH_LOG -Value \"start-$global:count\"; "
            "$code = if ($global:count -ne 1) { 0 } "
            "elseif ($env:FIRST_EXIT -eq 'unknown') { $null } else { [int]$env:FIRST_EXIT }; "
            "$p = [pscustomobject]@{Id=123; Handle=1; HasExited=$true; ExitCode=$code}; "
            "$p | Add-Member -MemberType ScriptMethod -Name Refresh -Value { "
            "Add-Content -LiteralPath $env:WATCH_LOG -Value 'exited' }; "
            "$p | Add-Member -MemberType ScriptMethod -Name WaitForExit -Value {}; return $p }; "
            "& $env:WATCH_SCRIPT -Directory $env:WATCH_DIR"
        )
        for code in (0, 7, "unknown"):
            with self.subTest(exit_code=code):
                if log.exists():
                    log.unlink()
                environment["FIRST_EXIT"] = str(code)
                process = subprocess.Popen(
                    ["pwsh", "-NoProfile", "-Command", command], env=environment,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    # This normally takes 3 to 4.5 seconds, including the watcher's own wait of a second.
                    for _ in range(300):
                        if log.exists() and "exited" in log.read_text():
                            break
                        if process.poll() is not None:
                            self.fail(process.communicate()[1])
                        time.sleep(0.05)
                    else:
                        self.fail("s3h exit was not detected")
                    if code == 7:
                        time.sleep(0.2)
                        self.assertIsNone(process.poll(), "a failed launch should wait for a source change")
                        (repository / "src/change.js").write_text("retry")
                    stdout, stderr = process.communicate(timeout=8)
                    if code == "unknown":
                        self.assertNotEqual(process.returncode, 0)
                        self.assertIn("Could not determine why s3h exited", stdout + stderr)
                    else:
                        self.assertEqual(process.returncode, 0, stdout + stderr)
                    if code == 7:
                        self.assertIn("s3h exited with code 7", stdout + stderr)
                        self.assertIn("start-2", log.read_text())
                    elif code == 0:
                        self.assertNotIn("change a source file to retry", stdout + stderr)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.communicate(timeout=10)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_s3h_exit_returns_from_wsl(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles s3h exit ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            executable = root / "node_modules/electron/dist/electron.exe"
            executable.parent.mkdir(parents=True)
            environment = os.environ.copy()
            environment["JTS_TEST_EXE"] = subprocess.check_output(
                ["wslpath", "-w", str(executable)], text=True,
            ).strip()
            environment["JTS_TEST_REPOSITORY"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [
                environment.get("WSLENV"), "JTS_TEST_EXE", "JTS_TEST_REPOSITORY",
            ]))
            compile_command = (
                "Add-Type -OutputAssembly $env:JTS_TEST_EXE -OutputType ConsoleApplication "
                "-TypeDefinition 'public class TestElectron { public static int Main() "
                "{ System.Threading.Thread.Sleep(1500); return 0; } }'"
            )
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", compile_command],
                env=environment, capture_output=True, text=True, errors="replace", timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            shell = (
                'addon_dir="$1"; . "$addon_dir/scripts/windows-npm.sh"; '
                'windows_npm "$2" s3h-start'
            )
            process = subprocess.Popen(
                ["bash", "-c", shell, "test", str(ROOT), str(root)], env=environment,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
            )
            try:
                stdout, stderr = process.communicate(timeout=20)
                self.assertEqual(process.returncode, 0, stdout + stderr)
                self.assertIn("s3h exited normally; stopping source monitoring", stdout)
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate(timeout=10)
                    cleanup = (
                        "Get-CimInstance Win32_Process | Where-Object { "
                        "$_.Name -eq 'powershell.exe' -and $_.CommandLine -and "
                        "$_.CommandLine.Contains('windows-npm.ps1') -and "
                        "$_.CommandLine.Contains($env:JTS_TEST_REPOSITORY) } | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId }"
                    )
                    subprocess.run(
                        ["powershell.exe", "-NoProfile", "-Command", cleanup],
                        env=environment, check=True, timeout=15,
                    )

    def test_install_uses_windows_npm_for_existing_repositories(self):
        for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles"):
            repository = self.desktop.parent / name
            if name == "scratch-desktop":
                shutil.rmtree(repository / "node_modules")
            subprocess.run(["git", "init", "-q", str(repository)], check=True)
        (self.desktop.parent / "s3h/scripts").mkdir()
        (self.desktop.parent / "s3h/scripts/install-external-apps.sh").write_text(
            'echo "external apps $*" >> "$CALLS"\n'
        )
        (self.desktop.parent / "scratch-editor/.nvmrc").write_text("20\n")
        nvm = self.root / "nvm"
        nvm.mkdir()
        (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
        self.mock("sudo", "exit 0")
        self.mock("dpkg", "echo i386")
        self.mock("pwsh", "exit 0")
        self.mock("npm", 'echo linux-npm >> "$CALLS"\nexit 1')
        self.mock("powershell.exe", (
            'printf "%s\\n" "$*" >> "$CALLS"\n'
            'if [[ "$*" == *"-Action install-electron" ]]; then\n'
            '    if [ "$FAIL_ACTION" = install-electron ]; then exit 7; fi\n'
            '    if [ "$ELECTRON_MISSING" != yes ]; then\n'
            '        mkdir -p "$(dirname "$ELECTRON_EXE")"\n'
            '        touch "$ELECTRON_EXE"\n'
            '    fi\n'
            'fi\n'
        ))
        self.environment["NVM_DIR"] = str(nvm)
        electron = self.desktop.parent / "s3h/node_modules/electron/dist/electron.exe"
        self.environment.update(ELECTRON_EXE=str(electron), ELECTRON_MISSING="")
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("external apps ", (self.root / "calls").read_text())
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual(len(calls), 6)
        self.assertIn("setup-windows-node.ps1", calls[0])
        self.assertTrue(calls[1].endswith("-Action install"))
        self.assertTrue(calls[2].endswith("-Action desktop-install"))
        self.assertTrue(calls[3].endswith("-Action install-without-optional"))
        self.assertTrue(calls[4].endswith("-Action install-electron"))
        self.assertTrue(electron.is_file())
        self.assertIn(str(self.desktop.parent / "s3h"), (self.root / "paths").read_text().splitlines())
        self.assertNotIn("linux-npm", "\n".join(calls))
        (self.root / "calls").unlink()
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("-Action install-electron", (self.root / "calls").read_text())

        electron.unlink()
        self.environment["FAIL_ACTION"] = "install-electron"
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not install Windows Electron for s3h", result.stderr)
        self.environment["FAIL_ACTION"] = ""
        self.environment["ELECTRON_MISSING"] = "yes"
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Windows Electron executable is still missing", result.stderr)
        self.environment["ELECTRON_MISSING"] = ""
        linux_bin = self.desktop.parent / "s3h/node_modules/.bin"
        linux_bin.mkdir(parents=True)
        (linux_bin / "rimraf").touch()
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("may be for Linux", result.stderr)
        self.assertIn(str(self.desktop.parent / "s3h"), result.stderr)

    def mock_locked_build(self):
        """Replace the build with one that records whether the installer still holds its locks."""
        (self.scripts / "build").write_text(
            '#!/usr/bin/env bash\n'
            'addon_dir="$ETROBO_ADDON/jtBrickTiles"\n'
            'echo "build $* $ETROBO_ADDON_JTBRICKTILES_PREPARING" >> "$CALLS"\n'
            # Another process must not get any of the locks, but the build itself can use the inherited ones.
            'for name in node-update operation-editor operation-desktop; do\n'
            '    if flock -n "$addon_dir/logs/$name.lock" true; then echo "unlocked $name" >> "$CALLS"; fi\n'
            'done\n'
            '. "$addon_dir/scripts/operation-locks.sh"\n'
            'lock_target editor && lock_target desktop || echo "blocked" >> "$CALLS"\n'
            'if [ -n "$CHANGE_VERSION" ]; then echo "$CHANGE_VERSION" > "$addon_dir/repos/scratch-editor/.nvmrc"; fi\n'
            'exit "${BUILD_STATUS:-0}"\n'
        )

    def test_install_rebuilds_only_when_the_prepared_state_changed(self):
        for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles"):
            subprocess.run(["git", "init", "-q", str(self.desktop.parent / name)], check=True)
        s3h = self.desktop.parent / "s3h"
        (s3h / "node_modules/electron/dist").mkdir(parents=True)
        (s3h / "node_modules/electron/dist/electron.exe").touch()
        (s3h / "scripts").mkdir()
        (s3h / "scripts/install-external-apps.sh").write_text("exit 0\n")
        nvm = self.root / "nvm"
        nvm.mkdir()
        (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
        self.environment["NVM_DIR"] = str(nvm)
        self.mock("sudo", 'echo "sudo" >> "$CALLS"')
        self.mock("pwsh", "exit 0")
        self.mock_locked_build()
        shutil.copy2(ROOT / "scripts/install", self.scripts / "install")
        calls = self.root / "calls"

        def install(*arguments):
            calls.write_text("")
            result = self.run_command("install", *arguments)
            recorded = calls.read_text()
            self.assertNotIn("unlocked", recorded)
            self.assertNotIn("blocked", recorded)
            rebuilt = [line for line in recorded.splitlines()
                       if line.startswith("build") or line.endswith("rebuild-dependencies")]
            return result, rebuilt

        # Nothing changed since the last installation.
        prepared = self.state.read_text()
        result, rebuilt = install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(rebuilt, [])
        self.assertEqual(self.state.read_text(), prepared)

        # Another version, another location, or no record rebuilds once and records the state.
        nvmrc = self.editor / ".nvmrc"
        for change in (lambda: nvmrc.write_text("22\n"),
                       lambda: self.state.write_text("other\nlocation\n22\n"),
                       self.state.unlink):
            change()
            for arguments, count in (((), 3), (("--no-clone",), 0)):
                result, rebuilt = install(*arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(rebuilt), count, rebuilt)
            self.assertEqual(self.state.read_text(), prepared.replace("\n20\n", "\n22\n"))
        self.state.unlink()
        _, rebuilt = install()
        self.assertEqual(rebuilt[-1], "build desktop --refresh preparing")

        # A failure is not recorded, and the next installation starts over.
        for settings, message in (({"FAIL_ACTION": "rebuild-dependencies"}, "Could not rebuild dependencies"),
                                  ({"BUILD_STATUS": "1"}, "Could not rebuild Windows Desktop"),
                                  ({"CHANGE_VERSION": "24"}, "changed during the installation")):
            with self.subTest(settings=settings):
                nvmrc.write_text("22\n")
                self.state.unlink(missing_ok=True)
                before = self.environment.copy()
                self.environment.update(settings)
                result, _ = install()
                self.environment = before
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertIn("Run 'jtBrickTiles install' to retry", result.stderr)
                self.assertFalse(self.state.exists())
        result, rebuilt = install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(rebuilt), 3)

        # Commands that use Desktop, and another installation, stop it before anything is changed.
        for name, message, needed in (("operation-desktop", "already being built or run", True),
                                      ("node-update", "Another jtBrickTiles install is running", False)):
            with self.subTest(lock=name):
                if needed:
                    self.state.write_text("old state")
                lock = self.addon / "logs" / f"{name}.lock"
                with subprocess.Popen(["flock", str(lock), "-c", "echo locked; read line"],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
                    holder.stdout.readline()
                    result, _ = install()
                    holder.communicate("\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertEqual(calls.read_text(), "")
                self.assertTrue(self.state.exists())

        # An incomplete installation does not rebuild.
        shutil.rmtree(s3h)
        result, rebuilt = install("--no-clone")
        self.assertEqual(result.returncode, 10, result.stderr)
        self.assertEqual(rebuilt, [])
        self.assertFalse(self.state.exists())

    def test_unprepared_dependencies_stop_editor_and_desktop_commands(self):
        for content in (self.state.read_text().replace("\n20\n", "\n22\n"), None):
            self.state.unlink() if content is None else self.state.write_text(content)
            for command in (("build",), ("build", "desktop"), ("build", "dist"), ("start",), ("start", "desktop")):
                with self.subTest(command=command, content=content):
                    result = self.run_command(*command)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("jtBrickTiles install", result.stderr)
                    self.assertFalse((self.root / "calls").exists())
        # s3h does not depend on the record, and the installer builds before it can record.
        for command in (("build", "s3h"), ("start", "s3h")):
            self.assertNotIn("are not prepared", self.run_command(*command).stderr)
        self.environment["ETROBO_ADDON_JTBRICKTILES_PREPARING"] = "preparing"
        result = self.run_command("build", "desktop", "--refresh")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_other_node_versions_stop_before_anything_starts(self):
        windows_commands = (("build",), ("build", "desktop"), ("build", "dist"), ("build", "s3h"),
                            ("start",), ("start", "desktop"), ("start", "s3h"))
        same = "selected v20 C:\\nvm\\node.exe\n"

        def assert_stops(commands, *messages):
            for command in commands:
                with self.subTest(command=command, messages=messages):
                    result = self.run_command(*command)
                    self.assertNotEqual(result.returncode, 0)
                    for message in messages:
                        self.assertIn(message, result.stderr)
                    # No lock, log, build, or stopped process.
                    self.assertFalse((self.root / "calls").exists())
                    self.assertEqual([path.name for path in (self.addon / "logs").iterdir()], ["node-update.state"])

        activate = "Run 'jtBrickTiles activate'"
        self.environment["NODE_VERSIONS"] = "selected v22.1.0 C:\\nvm\\node.exe\npath v22.1.0 C:\\nvm\\node.exe\n"
        assert_stops(windows_commands, "Windows uses Node.js 22.1.0, but 20 is required", activate)
        self.environment["NODE_VERSIONS"] = same + "path v18.2.0 C:\\Program Files\\nodejs\\node.exe\n"
        assert_stops((("build", "s3h"), ("start",)), "Another Node.js (18.2.0) comes first",
                     "C:\\Program Files\\nodejs\\node.exe")
        # A failed check is not reported as another version, even after a partial answer.
        for answer, status in (("", "1"), ("", "0"), (same, "1"), (same, "0")):
            self.environment.update(NODE_VERSIONS=answer, NODE_CHECK_RESULT=status)
            assert_stops((("build", "s3h"),), "Could not check which Node.js version Windows uses")
        # The hex files are built with Node.js of WSL.
        self.environment["WSL_NODE_VERSION"] = "v22.22.1"
        assert_stops((("build", "microbit"),), "WSL uses Node.js 22.22.1", "but 20 is required", activate)
        self.environment["WSL_NODE_VERSION"] = ""
        assert_stops((("build", "microbit"),), "Could not check the version of")
        # Without a required version, nothing can be compared.
        (self.root / "node-checks").unlink()
        for content in ("\r\n", None):
            (self.editor / ".nvmrc").unlink() if content is None else (self.editor / ".nvmrc").write_text(content)
            assert_stops((("build", "s3h"), ("start", "s3h"), ("build", "microbit")),
                         "required Node.js version could not be read", "Run 'jtBrickTiles install'")
        self.assertFalse((self.root / "node-checks").exists())

    def test_node_version_check_ignores_notation_and_the_installer(self):
        # Neither a leading "v" nor Windows line endings make a version different.
        for required in ("20\n", "v20\n", "20\r\n", "v20\r\n", "20"):
            with self.subTest(required=required):
                (self.editor / ".nvmrc").write_bytes(required.encode())
                for command in (("build", "s3h"), ("build", "microbit")):
                    result = self.run_command(*command)
                    self.assertNotIn("is required", result.stderr)
                    self.assertNotIn("could not be read", result.stderr)
                self.assertIn("pxt-jtbricktiles is missing", result.stderr)
        (self.editor / ".nvmrc").write_text("20\n")
        (self.root / "node-checks").unlink()
        self.environment.update(ETROBO_ADDON_JTBRICKTILES_PREPARING="preparing", NODE_CHECK_RESULT="1")
        result = self.run_command("build", "desktop", "--refresh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "node-checks").exists())

    def test_microbit_probe_runs_only_with_the_required_node(self):
        folder = self.addon / "tests/device"
        folder.mkdir(parents=True)
        shutil.copy2(ROOT / "tests/device/microbit-probe.sh", folder / "microbit-probe.sh")
        (self.desktop.parent / "s3h/node_modules/ws").mkdir(parents=True)
        # Only the node.exe of nvm-windows, which has a space in its path here, may run the check.
        node = self.root / "nvm node.exe"
        node.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$CALLS"\nexit 3\n')
        node.chmod(0o755)
        self.environment.update(NODE=str(node), WINDOWS_REPO=r"C:\repository target\scratch-editor",
                                NODE_VERSIONS="selected v20 C:\\my nvm\\node.exe\r\npath v20 C:\\my nvm\\node.exe\r\n")
        self.mock("wslpath", (
            'if [ "$1" = "-u" ]; then if [ "$2" = "C:\\my nvm\\node.exe" ]; then echo "$NODE"; else exit 1; fi\n'
            'elif [ "${2##*/}" = "scratch-editor" ]; then printf "%s\\n" "$WINDOWS_REPO"\n'
            'else printf "%s\\n" "$2"; fi'
        ))

        def probe(*args):
            return subprocess.run(["bash", str(folder / "microbit-probe.sh"), *args],
                                  env=self.environment, capture_output=True, text=True)

        # The result of the check is kept.
        result = probe("uart", "abcde", "5")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual((self.root / "calls").read_text().splitlines(), [
            str(folder / "microbit-probe.js"), str((self.desktop.parent / "s3h/node_modules/ws").resolve()),
            "uart", "abcde", "5",
        ])
        (self.root / "calls").unlink()
        node.rename(self.root / "moved")
        result = probe("gatt", "abcde")
        self.assertIn("Could not find Node.js for Windows from WSL: C:\\my nvm\\node.exe", result.stderr)
        (self.root / "moved").rename(node)
        self.environment["NODE_VERSIONS"] = "selected v22.1.0 C:\\my nvm\\node.exe\npath v22.1.0 C:\\my nvm\\node.exe\n"
        result = probe("uart", "abcde")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Windows uses Node.js 22.1.0, but 20 is required", result.stderr)
        self.assertIn("jtBrickTiles activate", result.stderr)
        self.assertFalse((self.root / "calls").exists())

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath") and shutil.which("node.exe"),
        "Windows PowerShell, wslpath and Node.js for Windows are required",
    )
    def test_windows_node_starts_the_microbit_probe_from_wsl(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles probe ", dir=temporary_parent) as temporary:
            # This ws stops the script at once, so that nothing is sent to a running jtS3H.
            (Path(temporary) / "index.js").write_text(
                'module.exports = class { constructor (url) { console.log("opened", url); process.exit(0); } };\n'
            )
            ws, script = (subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
                          for path in (temporary, ROOT / "tests/device/microbit-probe.js"))
            result = subprocess.run(["node.exe", script, ws, "uart", "abcde"],
                                    capture_output=True, text=True, errors="replace", timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("opened ws://localhost:5963/jtS3H", result.stdout)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_node_versions_are_read_from_nvm_and_path(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles node ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            (root / "scripts").mkdir()
            (root / "repos/scratch-editor").mkdir(parents=True)
            (root / "repos/scratch-editor/.nvmrc").write_bytes(b"20.1.0\r\n")
            for name in ("windows-npm.ps1", "windows-npm.sh", "node-update-state.sh"):
                shutil.copyfile(ROOT / "scripts" / name, root / "scripts" / name)
            # Each folder has a node.exe that prints the version written next to it.
            for name in ("nvm", "other"):
                (root / name).mkdir()
            source = (
                "using System; using System.IO; class Node { static int Main() { "
                "string version = File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, \"version\")); "
                "Console.WriteLine(version); return version == \"\" ? 3 : 0; } }"
            )
            windows_root = subprocess.check_output(["wslpath", "-w", str(root)], text=True).strip()
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 f"Add-Type -TypeDefinition '{source}' -OutputType ConsoleApplication "
                 f"-OutputAssembly '{windows_root}\\nvm\\node.exe'"],
                check=True, timeout=60,
            )
            shutil.copyfile(root / "nvm/node.exe", root / "other/node.exe")
            (root / "scripts/windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry {\n"
                "$root = Split-Path -Parent $PSScriptRoot\n"
                "$env:NVM_SYMLINK = Join-Path $root 'nvm'\n"
                "$env:Path = (Join-Path $root 'other') + ';' + $env:NVM_SYMLINK + ';' + $env:Path }\n"
            )
            for nvm, other, message in (
                ("v20.1.0", "v20.1.0", None),
                ("v22.3.0", "v20.1.0", "Windows uses Node.js 22.3.0, but 20.1.0 is required"),
                ("v20.1.0", "v18.2.0", "Another Node.js (18.2.0) comes first"),
                ("v20.1.0", "", "Could not check which Node.js version Windows uses"),
            ):
                with self.subTest(nvm=nvm, other=other):
                    (root / "nvm/version").write_text(nvm)
                    (root / "other/version").write_text(other)
                    result = subprocess.run(
                        ["bash", "-c", 'addon_dir="$1"; . "$1/scripts/windows-npm.sh"; '
                         '. "$1/scripts/node-update-state.sh"; require_windows_node_version', "bash", str(root)],
                        capture_output=True, text=True, errors="replace", timeout=60,
                    )
                    if message is None:
                        self.assertEqual(result.returncode, 0, result.stderr)
                    else:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(message, result.stderr)
                        if other == "v18.2.0":
                            self.assertIn(windows_root + "\\other\\node.exe", result.stderr)

    def test_install_switches_repository_location(self):
        # Clone from local bare repositories instead of GitHub.
        remotes = self.root / "remotes"
        self.environment.update(
            GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid",
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.{remotes}/.insteadOf",
            GIT_CONFIG_VALUE_0="https://github.com/jtLabHIU/",
        )

        def git(*arguments, cwd=None):
            subprocess.run(
                ["git", *arguments], cwd=cwd, env=self.environment, check=True, capture_output=True,
            )

        old = self.root / "old repos"
        new = self.root / "new repos"
        for name, files in (
            ("scratch-editor", {".nvmrc": "20\n", "packages/scratch-vm/package.json": "{}",
                                "packages/scratch-gui/package.json": "{}"}),
            ("scratch-desktop", {"package.json": "{}"}),
            ("s3h", {"scripts/install-external-apps.sh": "exit 0\n",
                     "node_modules/electron/dist/electron.exe": "x"}),
            ("pxt-jtbricktiles", {"pxt.json": "{}"}),
        ):
            seed = self.root / "seed" / name
            for path, content in files.items():
                (seed / path).parent.mkdir(parents=True, exist_ok=True)
                (seed / path).write_text(content)
            git("init", "-q", "-b", "main", cwd=seed)
            git("add", "-A", cwd=seed)
            git("commit", "-q", "-m", "initial", cwd=seed)
            git("clone", "-q", "--bare", str(seed), str(remotes / f"{name}.git"))
            git("clone", "-q", f"https://github.com/jtLabHIU/{name}.git", str(old / name))
        link = self.addon / "repos"
        link.unlink()
        link.symlink_to(old, target_is_directory=True)
        nvm = self.root / "nvm"
        nvm.mkdir()
        (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
        self.environment.update(NVM_DIR=str(nvm), ETROBO_USERPROFILE=str(self.root / "default"))
        self.mock("sudo", "exit 0")
        self.mock("dpkg", "echo i386")
        self.mock("pwsh", "exit 0")
        for name in ("install", "repos", "repository-checks.sh"):
            shutil.copy2(ROOT / "scripts" / name, self.scripts / name)
        # Record how the activation is started and whether it inherited the operation locks.
        activate = self.scripts / "activate"
        activate.write_text(
            '#!/usr/bin/env bash\n'
            'echo "activate $(readlink -f "$ETROBO_ADDON/jtBrickTiles/repos")" >> "$CALLS"\n'
            'ls -l /proc/$$/fd | grep -o "[a-z-]*[.]lock" >> "$CALLS"\n'
            'exit 0\n'
        )
        activate.chmod(0o755)
        self.mock_locked_build()

        def switch(answer, target=new, options=()):
            master, slave = pty.openpty()
            try:
                process = subprocess.Popen(
                    ["bash", str(self.scripts / "repos"), "switch", str(target), *options],
                    env=self.environment, stdin=slave,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                os.write(master, answer)
                stdout, stderr = process.communicate(timeout=60)
            finally:
                os.close(slave)
                os.close(master)
            return process.returncode, stdout, stderr

        def refused(message, answer=b"y\n", target=new, options=()):
            status, _, stderr = switch(answer, target, options)
            self.assertNotEqual(status, 0)
            self.assertIn(message, stderr)
            self.assertEqual(link.resolve(), old)
            return stderr

        # Arguments that are not one absolute path are rejected.
        for arguments in ((), ("relative",), ("--no-clone",), (str(new), "extra")):
            result = self.run_command("repos", "switch", *arguments)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Specify the absolute path", result.stderr)

        # Work that would be left behind stops the switch before asking.
        dirty = old / "s3h/untracked.txt"
        dirty.write_text("x")
        self.assertIn("untracked.txt", refused("Uncommitted changes"))
        extension = old / "pxt-jtbricktiles/untracked.txt"
        dirty.rename(extension)
        self.assertIn(str(extension.parent), refused("Uncommitted changes"))
        extension.rename(dirty)
        git("add", "-A", cwd=old / "s3h")
        git("stash", cwd=old / "s3h")
        refused("Stashes in")
        git("stash", "drop", cwd=old / "s3h")
        git("checkout", "-q", "-b", "topic", cwd=old / "s3h")
        git("commit", "-q", "--allow-empty", "-m", "local work", cwd=old / "s3h")
        git("checkout", "-q", "main", cwd=old / "s3h")
        self.assertIn("local work", refused("Unpushed commits"))
        git("branch", "-D", "topic", cwd=old / "s3h")
        (old / "s3h/.git/MERGE_HEAD").touch()
        refused("Unfinished Git operation")
        (old / "s3h/.git/MERGE_HEAD").unlink()

        # Unusable locations, running commands, and missing consent stop it as well.
        refused("inside the current one", target=old / "nested")
        windows_repo = self.environment["WINDOWS_REPO"]
        self.environment["WINDOWS_REPO"] = r"\\wsl.localhost\Ubuntu\repository"
        refused("mounted Windows drive")
        self.environment["WINDOWS_REPO"] = windows_repo
        lock = self.addon / "logs/operation-editor.lock"
        with subprocess.Popen(["flock", str(lock), "-c", "echo locked; read line"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
            holder.stdout.readline()
            refused("already being built or run")
            holder.communicate("\n")
        refused("was not switched", answer=b"n\n")
        result = subprocess.run(
            ["bash", str(self.scripts / "install"), str(new)], env=self.environment,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("interactive confirmation", result.stderr)
        self.assertEqual(link.resolve(), old)
        self.assertFalse(new.exists())
        self.assertFalse((self.root / "calls").exists())

        # A failure while preparing keeps the old location.
        self.environment["FAIL_ACTION"] = "desktop-install"
        refused("it is still")
        self.environment["FAIL_ACTION"] = "gui-unregister"
        refused("global link to the old GUI")
        self.environment["FAIL_ACTION"] = ""

        # Dependencies copied from the old location must not lead back to it.
        modules = new / "scratch-editor/node_modules/@scratch"
        modules.mkdir(parents=True)
        (modules / "scratch-vm").symlink_to(old / "scratch-editor/packages/scratch-vm")
        refused("does not lead to the repositories in the new location")
        (modules / "scratch-vm").unlink()
        (modules / "scratch-vm").symlink_to(new / "scratch-editor/packages/scratch-vm")
        desktop_gui = new / "scratch-desktop/node_modules/@scratch/scratch-gui"
        desktop_gui.parent.mkdir(parents=True)
        desktop_gui.symlink_to(old / "scratch-editor/packages/scratch-gui")
        refused("does not lead to the repositories in the new location")
        desktop_gui.unlink()

        # An existing repository that cannot be fast-forwarded stops the switch.
        seed = self.root / "seed/scratch-editor"
        (seed / ".nvmrc").write_text("22\n")
        git("commit", "-q", "-am", "update", cwd=seed)
        git("push", "-q", str(remotes / "scratch-editor.git"), "main", cwd=seed)
        git("commit", "-q", "--allow-empty", "-m", "diverged", cwd=new / "scratch-editor")
        refused("Could not fast-forward")
        git("reset", "-q", "--hard", "HEAD~1", cwd=new / "scratch-editor")

        # Resuming updates existing repositories, switches the link last, and keeps the old location.
        self.assertNotIn("activate ", (self.root / "calls").read_text())
        (self.root / "calls").unlink()
        self.state.write_text(f"{new}/scratch-editor\n{new}/scratch-desktop\n22\n")
        status, stdout, stderr = switch(b"y\n")
        self.assertEqual(status, 0, stderr)
        self.assertIn("use the existing repository", stderr)
        self.assertEqual((new / "scratch-editor/.nvmrc").read_text(), "22\n")
        self.assertIn("-NodeVersion 22", (self.root / "calls").read_text())
        self.assertIn("The old location was kept", stdout)
        self.assertNotIn("was not switched", stderr)
        self.assertEqual(link.resolve(), new)
        self.assertTrue((old / "s3h/.git").is_dir())
        self.assertIn("-Action gui-unregister -PreviousGui", (self.root / "calls").read_text())
        self.assertEqual([path.name for path in self.addon.glob("repos*")], ["repos"])
        # Desktop is rebuilt for the new location even if it was prepared before, with all locks held.
        # The location is activated last, after releasing them.
        self.assertEqual(self.state.read_text(), f"{new}/scratch-editor\n{new}/scratch-desktop\n22\n")
        self.assertEqual(
            (self.root / "calls").read_text().splitlines()[-2:],
            ["build desktop --refresh preparing", f"activate {new}"],
        )

        # Without a path, the current location is used instead of the default one, and it is not pulled.
        (seed / ".nvmrc").write_text("24\n")
        git("commit", "-q", "-am", "update again", cwd=seed)
        git("push", "-q", str(remotes / "scratch-editor.git"), "main", cwd=seed)
        (self.root / "calls").unlink()
        result = self.run_command("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(link.resolve(), new)
        self.assertFalse((self.root / "default").exists())
        self.assertEqual((new / "scratch-editor/.nvmrc").read_text(), "22\n")
        self.assertNotIn("gui-unregister", (self.root / "calls").read_text())
        self.assertNotIn("activate ", (self.root / "calls").read_text())

        # --force-clean deletes the repositories in the other location without checking them.
        (old / "s3h/untracked.txt").write_text("x")
        git("commit", "-q", "--allow-empty", "-m", "diverged", cwd=old / "scratch-editor")
        (old / "keep").mkdir()
        (old / "scratch-desktop/link").symlink_to(new / "scratch-editor", target_is_directory=True)

        # It never deletes the location in use, with or without another spelling of it.
        for target in (new, link, self.root):
            status, _, stderr = switch(b"y\n", target=target, options=("--force-clean",))
            self.assertNotEqual(status, 0)
            self.assertIn("--force-clean can", stderr)
        for arguments in ((), (str(new),)):
            result = self.run_command("install", "--force-clean", *arguments)
            self.assertNotEqual(result.returncode, 0)

        # The location in use is still checked for unsaved work.
        status, _, stderr = switch(b"y\n", target=old, options=("--force-clean",))
        self.assertNotEqual(status, 0)
        self.assertIn(f"Uncommitted changes in {new / 'scratch-editor'}", stderr)
        self.assertTrue((old / "s3h/untracked.txt").is_file())
        shutil.rmtree(new / "scratch-editor/node_modules")
        shutil.rmtree(new / "scratch-desktop/node_modules")

        # Nothing is deleted without consent.
        status, _, stderr = switch(b"n\n", target=old, options=("--force-clean",))
        self.assertNotEqual(status, 0)
        self.assertIn(f"DELETE {old / 's3h'} without checking", stderr)
        self.assertTrue((old / "s3h/untracked.txt").is_file())
        self.assertEqual(link.resolve(), new)

        status, _, stderr = switch(b"y\n", target=old, options=("--force-clean",))
        self.assertEqual(status, 0, stderr)
        self.assertEqual(link.resolve(), old)
        self.assertFalse((old / "s3h/untracked.txt").exists())
        self.assertFalse((old / "scratch-desktop/link").is_symlink())
        self.assertEqual((old / "scratch-editor/.nvmrc").read_text(), "24\n")
        self.assertTrue((old / "keep").is_dir())
        self.assertTrue((new / "scratch-editor/.git/HEAD").is_file())
        status, _, stderr = switch(b"y\n")
        self.assertEqual(status, 0, stderr)

        # A missing old location does not prevent switching back.
        shutil.rmtree(new)
        status, _, stderr = switch(b"y\n", target=old)
        self.assertEqual(status, 0, stderr)
        self.assertIn("does not exist now", stderr)
        self.assertEqual(link.resolve(), old)

        # A failed Desktop build keeps the new location, and explains how to retry.
        (self.root / "calls").unlink()
        self.environment["BUILD_STATUS"] = "1"
        status, _, stderr = switch(b"y\n")
        self.assertNotEqual(status, 0)
        self.assertIn(f"remains switched to {new}", stderr)
        self.assertIn("Run 'jtBrickTiles install' to retry", stderr)
        self.assertNotIn("was not switched", stderr)
        self.assertEqual(link.resolve(), new)
        self.assertFalse(self.state.exists())
        self.assertNotIn("activate ", (self.root / "calls").read_text())

    def check_repos_delete(self, base):
        # Build two locations: the one in use and an old one whose commits are all pushed.
        self.environment.update(
            GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid",
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
        )

        def git(*arguments, cwd=None):
            subprocess.run(
                ["git", *arguments], cwd=cwd, env=self.environment, check=True, capture_output=True,
            )

        seed = self.root / "delete seed"
        seed.mkdir()
        (seed / ".gitignore").write_text("node_modules\n")
        git("init", "-q", "-b", "main", cwd=seed)
        git("add", "-A", cwd=seed)
        git("commit", "-q", "-m", "initial", cwd=seed)
        current = base / "current repos"
        old = base / "old repos"
        for location in (current, old):
            location.mkdir()
            for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles"):
                git("clone", "-q", str(seed), str(location / name))
        link = self.addon / "repos"
        link.unlink()
        link.symlink_to(current, target_is_directory=True)
        for name in ("repos", "repository-checks.sh"):
            shutil.copy2(ROOT / "scripts" / name, self.scripts / name)

        def delete(target=old, answer=b"y\n"):
            master, slave = pty.openpty()
            try:
                process = subprocess.Popen(
                    ["bash", str(self.scripts / "repos"), "delete", str(target)],
                    env=self.environment, stdin=slave,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                os.write(master, answer)
                stdout, stderr = process.communicate(timeout=60)
            finally:
                os.close(slave)
                os.close(master)
            return process.returncode, stdout, stderr

        def refused(message, **arguments):
            status, _, stderr = delete(**arguments)
            self.assertNotEqual(status, 0)
            self.assertIn(message, stderr)
            for location in (current, old):
                for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles"):
                    self.assertTrue((location / name / ".git/HEAD").is_file())

        for arguments in ((), ("relative",), (str(old), "extra")):
            result = self.run_command("repos", "delete", *arguments)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Specify the absolute path", result.stderr)

        # The location in use cannot be deleted under any of its names.
        for target in (current, link, base, current / "s3h"):
            refused("is in use", target=target)
        alias = self.root / "alias"
        alias.symlink_to(current, target_is_directory=True)
        refused("is in use", target=alias)
        refused("not found", target=base / "missing")
        (base / "empty").mkdir()
        refused("No jtBrickTiles repositories", target=base / "empty")

        # Work that would be lost stops the deletion of every repository.
        (old / "s3h/untracked.txt").write_text("x")
        refused("untracked.txt")
        git("add", "-A", cwd=old / "s3h")
        git("stash", cwd=old / "s3h")
        refused("Stashes in")
        git("stash", "drop", cwd=old / "s3h")
        git("commit", "-q", "--allow-empty", "-m", "local work", cwd=old / "s3h")
        refused("local work")
        git("reset", "-q", "--hard", "HEAD~1", cwd=old / "s3h")
        git("worktree", "add", "-q", str(self.root / "worktree"), "-b", "topic", cwd=old / "s3h")
        refused("Other worktrees")
        git("worktree", "remove", str(self.root / "worktree"), cwd=old / "s3h")

        # Missing consent and running commands stop it as well.
        refused("Nothing was deleted", answer=b"n\n")
        result = subprocess.run(
            ["bash", str(self.scripts / "repos"), "delete", str(old)], env=self.environment,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("interactive confirmation", result.stderr)
        lock = self.addon / "logs/operation-editor.lock"
        with subprocess.Popen(["flock", str(lock), "-c", "echo locked; read line"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
            holder.stdout.readline()
            refused("already being built or run")
            holder.communicate("\n")

        return current, old, delete

    def test_repos_delete_removes_only_an_unused_location(self):
        current, old, delete = self.check_repos_delete(self.root)
        modules = old / "scratch-desktop/node_modules"
        modules.mkdir()
        (modules / "link").symlink_to(current / "scratch-editor", target_is_directory=True)
        (old / "notes.txt").write_text("keep")
        status, stdout, stderr = delete()
        self.assertEqual(status, 0, stderr)
        self.assertIn("Other files were kept", stdout)
        self.assertEqual([path.name for path in old.iterdir()], ["notes.txt"])
        self.assertTrue((current / "scratch-editor/.gitignore").is_file())

        # An interrupted deletion can be resumed, but links to other places still stop it.
        def clone(name):
            subprocess.run(["git", "clone", "-q", str(self.root / "delete seed"), str(old / name)],
                           env=self.environment, check=True)

        clone("scratch-desktop")
        (old / "scratch-desktop/.git/HEAD").unlink()
        (old / "scratch-editor").mkdir()
        (old / "scratch-editor/rest.txt").write_text("rest")
        clone("s3h")
        (old / "s3h/untracked.txt").write_text("x")
        status, _, stderr = delete()
        self.assertNotEqual(status, 0)
        self.assertIn("untracked.txt", stderr)
        self.assertTrue((old / "scratch-editor/rest.txt").is_file())
        shutil.rmtree(old / "s3h")
        (old / "s3h").symlink_to(current / "s3h", target_is_directory=True)
        status, _, stderr = delete()
        self.assertNotEqual(status, 0)
        self.assertIn("is a link", stderr)
        self.assertTrue((old / "scratch-editor/rest.txt").is_file())
        (old / "s3h").unlink()
        (old / "s3h").mkdir()
        (old / "s3h/.git").write_text("gitdir: elsewhere")
        status, _, stderr = delete()
        self.assertNotEqual(status, 0)
        self.assertIn("linked worktree", stderr)
        shutil.rmtree(old / "s3h")
        # A repository in a parent directory is not mistaken for the incomplete one.
        subprocess.run(["git", "init", "-q", str(self.root)], env=self.environment, check=True)
        status, _, stderr = delete(answer=b"n\n")
        self.assertNotEqual(status, 0)
        self.assertIn("not checked for unsaved work", stderr)
        self.assertTrue((old / "scratch-editor/rest.txt").is_file())
        status, _, stderr = delete()
        self.assertEqual(status, 0, stderr)
        self.assertEqual([path.name for path in old.iterdir()], ["notes.txt"])

        # A location with nothing else in it is removed as a whole.
        (old / "notes.txt").unlink()
        subprocess.run(["git", "clone", "-q", str(self.root / "delete seed"), str(old / "s3h")],
                       env=self.environment, check=True)
        status, _, stderr = delete()
        self.assertEqual(status, 0, stderr)
        self.assertFalse(old.exists())

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_repos_delete_does_not_follow_windows_junctions(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles delete ", dir=temporary_parent) as temporary:
            base = Path(temporary)
            current, old, delete = self.check_repos_delete(base)
            # Windows treats paths that differ only in letter case as the same directory.
            status, _, stderr = delete(target=base / "CURRENT REPOS")
            self.assertNotEqual(status, 0)
            self.assertIn("is in use", stderr)

            # npm links packages with junctions; one leads outside and one is broken.
            (old / "scratch-desktop/node_modules").mkdir()
            (base / "gone").mkdir()
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(["wslpath", "-w", str(base)], text=True).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", (
                    "$ErrorActionPreference = 'Stop'; $root = $env:JTS_TEST_ROOT; "
                    "$modules = Join-Path $root 'old repos\\scratch-desktop\\node_modules'; "
                    "[void](New-Item -ItemType Junction -Path (Join-Path $modules 'link') "
                    "-Target (Join-Path $root 'current repos\\scratch-editor')); "
                    "[void](New-Item -ItemType Junction -Path (Join-Path $modules 'broken') "
                    "-Target (Join-Path $root 'gone')); "
                    "Remove-Item -LiteralPath (Join-Path $root 'gone')"
                )],
                env=environment, check=True, capture_output=True,
            )
            status, _, stderr = delete()
            self.assertEqual(status, 0, stderr)
            self.assertFalse(old.exists())
            self.assertTrue((current / "scratch-editor/.gitignore").is_file())
            self.assertTrue((current / "scratch-editor/.git/HEAD").is_file())

    def test_install_restores_package_file_modes_changed_by_npm(self):
        git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.com"]
        for name in ("scratch-editor", "scratch-desktop", "s3h"):
            repository = self.desktop.parent / name
            (repository / "node_modules/.bin").mkdir(parents=True, exist_ok=True)
            (repository / "node_modules/.bin/tool.cmd").touch()
            (repository / "package.json").write_text("{}\n")
            (repository / "package-lock.json").write_text("{}\n")
            os.chmod(repository / "package.json", 0o644)
            os.chmod(repository / "package-lock.json", 0o644)
            subprocess.run(["git", "init", "-q", str(repository)], check=True)
            subprocess.run([*git, "-C", str(repository), "add", "package.json", "package-lock.json"], check=True)
            subprocess.run([*git, "-C", str(repository), "commit", "-q", "-m", "init"], check=True)
        # pxt-jtbricktiles has no package files, so npm must not run for it.
        subprocess.run(["git", "init", "-q", str(self.desktop.parent / "pxt-jtbricktiles")], check=True)
        (self.desktop.parent / "s3h/node_modules/electron/dist").mkdir(parents=True)
        (self.desktop.parent / "s3h/node_modules/electron/dist/electron.exe").touch()
        (self.desktop.parent / "s3h/scripts").mkdir()
        (self.desktop.parent / "s3h/scripts/install-external-apps.sh").write_text("exit 0\n")
        (self.desktop.parent / "scratch-editor/.nvmrc").write_text("20\n")
        editor = self.desktop.parent / "scratch-editor"
        # A mode-only change made before npm runs must be kept.
        os.chmod(editor / "package.json", 0o755)
        nvm = self.root / "nvm"
        nvm.mkdir()
        (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
        self.mock("sudo", "exit 0")
        self.mock("dpkg", "echo i386")
        self.mock("pwsh", "exit 0")
        self.mock("npm", "exit 1")
        # Simulate Windows npm rewriting the lock file of the repository being installed,
        # in install order; the desktop lock file also changes content.
        self.mock("powershell.exe", (
            'if [[ "$*" == *"-Action "*install* ]]; then\n'
            '    count="$(cat "$REPOS/count" 2>/dev/null || echo 0)"\n'
            '    names=(scratch-editor scratch-desktop s3h)\n'
            '    name="${names[$count]}"\n'
            '    echo "$((count + 1))" > "$REPOS/count"\n'
            '    chmod a+x "$REPOS/$name/package-lock.json"\n'
            '    if [ "$name" = scratch-desktop ]; then echo "{ }" > "$REPOS/$name/package-lock.json"; fi\n'
            'fi\n'
        ))
        self.environment.update(NVM_DIR=str(nvm), REPOS=str(self.desktop.parent))
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/install"), "--no-clone"],
            env=self.environment, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.desktop.parent / "count").read_text().strip(), "3")
        for name in ("scratch-editor", "s3h"):
            mode = (self.desktop.parent / name / "package-lock.json").stat().st_mode & 0o777
            self.assertEqual(mode, 0o644, name)
        self.assertIn("Restored the file mode of package-lock.json changed by npm.", result.stdout)
        # Content changes and earlier mode changes are left for the user to review.
        desktop_mode = (self.desktop / "package-lock.json").stat().st_mode & 0o777
        self.assertEqual(desktop_mode, 0o755)
        self.assertEqual((editor / "package.json").stat().st_mode & 0o777, 0o755)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_helper_installs_and_checks_electron(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles electron ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = $env:JTS_TEST_ROOT }\n"
            )
            (root / "npm.cmd").write_bytes(b"@echo off\r\nexit /b 0\r\n")
            (root / "node.cmd").write_bytes(
                b'@echo off\r\n'
                b'if "%JTS_NODE_MODE%"=="fail" exit /b 7\r\n'
                b'if "%JTS_NODE_MODE%"=="missing" exit /b 0\r\n'
                b'mkdir "%JTS_TEST_ROOT%\\node_modules\\electron\\dist"\r\n'
                b'type nul > "%JTS_TEST_ROOT%\\node_modules\\electron\\dist\\electron.exe"\r\n'
            )
            installer = root / "node_modules/electron/install.js"
            installer.parent.mkdir(parents=True)
            installer.touch()
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            for mode, expected_error in (
                ("fail", "Electron installation failed"),
                ("missing", "Electron installation did not produce"),
                ("success", None),
            ):
                with self.subTest(mode=mode):
                    command = (
                        f"$env:JTS_NODE_MODE = '{mode}'; "
                        "function Get-Command { param($Name, $CommandType) "
                        "if ($Name -eq 'node.exe') { return @{ Source = (Join-Path $env:JTS_TEST_ROOT 'node.cmd') } } }; "
                        "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                        "-Directory $env:JTS_TEST_ROOT -Action install-electron; exit $LASTEXITCODE"
                    )
                    result = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                        env=environment, capture_output=True, text=True, errors="replace",
                    )
                    if expected_error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(expected_error, result.stderr)
                    else:
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertTrue((root / "node_modules/electron/dist/electron.exe").is_file())

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_helper_runs_npm_cmd_and_preserves_failure(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command",
             "[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Console]::Write($env:TEMP)"],
            text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles npm ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            # Point NVM_SYMLINK at the test root so the mock npm is preferred over real copies.
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = $env:JTS_TEST_ROOT }\n"
            )
            (root / "npm.cmd").write_bytes(
                b"@echo off\r\necho mock npm %*\r\necho NODE_ENV=%NODE_ENV%\r\n"
                b"echo NODE_OPTIONS=%NODE_OPTIONS%\r\nexit /b 7\r\n"
            )
            windows_root = subprocess.check_output(["wslpath", "-w", str(root)], text=True).strip()
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = windows_root
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            for action, expected, node_env in (
                ("start", "start", "development"),
                ("compile", "run compile", "production"),
                ("install", "install --foreground-scripts", None),
                ("install-without-optional", "install --foreground-scripts --omit=optional", None),
                ("clean", "run clean", None),
            ):
                with self.subTest(action=action):
                    command = (
                        "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                        f"-Directory $env:JTS_TEST_ROOT -Action {action}; exit $LASTEXITCODE"
                    )
                    result = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                        env=environment, capture_output=True, text=True, errors="replace",
                    )
                    self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
                    self.assertIn(f"mock npm {expected}", result.stdout)
                    if node_env:
                        self.assertIn(f"NODE_ENV={node_env}", result.stdout)
                    self.assertNotIn("--max-old-space-size", result.stdout)

            # The editor dev server gets a larger heap unless NODE_OPTIONS is already set.
            for node_options, expected in (
                ("", "NODE_OPTIONS=--max-old-space-size=4096"),
                ("--max-old-space-size=6144", "NODE_OPTIONS=--max-old-space-size=6144"),
            ):
                with self.subTest(node_options=node_options):
                    command = (
                        f"$env:NODE_OPTIONS = '{node_options}'; "
                        "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                        "-Directory $env:JTS_TEST_ROOT -Action workspace-start "
                        "-Workspace '@scratch/scratch-gui'; exit $LASTEXITCODE"
                    )
                    result = subprocess.run(
                        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                        env=environment, capture_output=True, text=True, errors="replace",
                    )
                    self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
                    self.assertIn("mock npm run start --workspace @scratch/scratch-gui", result.stdout)
                    self.assertIn(expected, result.stdout)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_build_info_hashes_environment_without_disclosing_it(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles info ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            # Clear NVM_SYMLINK so resolution falls back to the mocked Get-Command below.
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = '' }\n"
            )
            (root / "version.cmd").write_bytes(b"@echo off\r\necho mock-version\r\n")
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            outputs = []
            for value in ("one", "one", "two"):
                command = (
                    f"$env:JTS_TEST_VALUE = '{value}'; "
                    "function Get-Command { param($Name, $CommandType) "
                    "return @{ Source = (Join-Path $env:JTS_TEST_ROOT 'version.cmd') } }; "
                    "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                    "-Directory $env:JTS_TEST_ROOT -Action build-info; exit $LASTEXITCODE"
                )
                result = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                    env=environment, capture_output=True, text=True, errors="replace",
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertRegex(result.stdout.strip(), r"^[0-9a-f]{64}$")
                outputs.append(result.stdout.strip())
            self.assertEqual(outputs[0], outputs[1])
            self.assertNotEqual(outputs[0], outputs[2])

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_gui_register_rejects_an_existing_global_package(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles link ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            # Point NVM_SYMLINK at the test root so the mock npm is preferred over real copies.
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = $env:JTS_TEST_ROOT }\n"
            )
            (root / "packages/scratch-gui").mkdir(parents=True)
            (root / "global/@scratch/scratch-gui").mkdir(parents=True)
            (root / "npm.cmd").write_bytes(
                b'@echo off\r\nif "%1"=="root" (echo %JTS_TEST_ROOT%\\global& exit /b 0)\r\n'
                b'echo unexpected link\r\nexit /b 0\r\n'
            )
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            command = (
                "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                "-Directory $env:JTS_TEST_ROOT -Action gui-register; exit $LASTEXITCODE"
            )
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                env=environment, capture_output=True, text=True, errors="replace",
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("already exists and does not point to", result.stderr)
            self.assertNotIn("unexpected link", result.stdout)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_gui_unregister_removes_only_the_previous_link(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles unlink ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            # Point NVM_SYMLINK at the test root so the mock npm is preferred over real copies.
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = $env:JTS_TEST_ROOT }\n"
            )
            for name in ("old", "new", "other"):
                (root / name / "packages/scratch-gui").mkdir(parents=True)
                (root / name / "packages/scratch-gui/keep.txt").write_text("keep")
            (root / "global/@scratch").mkdir(parents=True)
            (root / "npm.cmd").write_bytes(
                b'@echo off\r\nif "%1"=="root" (echo %JTS_TEST_ROOT%\\global& exit /b 0)\r\nexit /b 1\r\n'
            )
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))
            global_gui = root / "global/@scratch/scratch-gui"

            def unregister(target=None, remove_target=None, action="gui-unregister"):
                command = "$root = $env:JTS_TEST_ROOT; "
                if target:
                    command += (
                        "[void](New-Item -ItemType Junction -Path (Join-Path $root 'global\\@scratch\\scratch-gui') "
                        f"-Target (Join-Path $root '{target}\\packages\\scratch-gui')); "
                    )
                if remove_target:
                    command += f"Remove-Item -Recurse -LiteralPath (Join-Path $root '{remove_target}'); "
                command += (
                    "& (Join-Path $root 'windows-npm.ps1') -Directory (Join-Path $root 'new') "
                    f"-Action {action} -PreviousGui (Join-Path $root 'old\\packages\\scratch-gui'); "
                    "exit $LASTEXITCODE"
                )
                return subprocess.run(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                    env=environment, capture_output=True, text=True, errors="replace",
                )

            # Nothing is registered.
            result = unregister()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            # The previous link is removed without touching the files behind it.
            result = unregister("old")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(os.path.lexists(global_gui))
            self.assertTrue((root / "old/packages/scratch-gui/keep.txt").is_file())

            # A link to the new GUI is kept, and a link to any other GUI is an error.
            result = unregister("new")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(os.path.lexists(global_gui))
            os.unlink(global_gui)
            result = unregister("other")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not point to", result.stderr)
            self.assertTrue(os.path.lexists(global_gui))
            os.unlink(global_gui)

            # The previous location may already be gone.
            result = unregister("old", remove_target="old")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(os.path.lexists(global_gui))

            # A link to a deleted location is removed, whichever location it was.
            for action in ("gui-unregister", "gui-register"):
                with self.subTest(action):
                    (root / "other/packages/scratch-gui").mkdir(parents=True, exist_ok=True)
                    result = unregister("other", remove_target="other", action=action)
                    self.assertIn("Removed the broken global link", result.stdout)
                    self.assertIn("other\\packages\\scratch-gui", result.stdout)
                    self.assertFalse(os.path.lexists(global_gui))
                    # The mock npm fails every command that would create a link.
                    self.assertEqual(result.returncode, 1 if action == "gui-register" else 0,
                                     result.stdout + result.stderr)
                    self.assertNotIn("does not point to", result.stderr)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_desktop_install_keeps_a_matching_gui_link(self):
        windows_temp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command", "[Console]::Write($env:TEMP)"], text=True,
        )
        temporary_parent = subprocess.check_output(["wslpath", "-u", windows_temp], text=True).strip()
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles desktop ", dir=temporary_parent) as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "scripts/windows-npm.ps1", root / "windows-npm.ps1")
            # Point NVM_SYMLINK at the test root so the mock npm is preferred over real copies.
            (root / "windows-environment.ps1").write_text(
                "function Update-EnvironmentFromRegistry { $env:NVM_SYMLINK = $env:JTS_TEST_ROOT }\n"
            )
            (root / "gui").mkdir()
            (root / "other-gui").mkdir()
            (root / "desktop/node_modules/@scratch").mkdir(parents=True)
            (root / "global/@scratch").mkdir(parents=True)
            (root / "npm.cmd").write_bytes(
                b'@echo off\r\nif "%1"=="root" (echo %JTS_TEST_ROOT%\\global& exit /b 0)\r\n'
                b'echo mock npm %*\r\nexit /b 0\r\n'
            )
            environment = os.environ.copy()
            environment["JTS_TEST_ROOT"] = subprocess.check_output(
                ["wslpath", "-w", str(root)], text=True,
            ).strip()
            environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_ROOT"]))

            def junction(link, target):
                command = (
                    "$link = Join-Path $env:JTS_TEST_ROOT $env:JTS_LINK; "
                    "if (Test-Path -LiteralPath $link) { (Get-Item -LiteralPath $link -Force).Delete() }; "
                    "[void](New-Item -ItemType Junction -Path $link "
                    "-Target (Join-Path $env:JTS_TEST_ROOT $env:JTS_TARGET))"
                )
                link_environment = environment.copy()
                link_environment.update(JTS_LINK=link, JTS_TARGET=target)
                link_environment["WSLENV"] += ":JTS_LINK:JTS_TARGET"
                subprocess.run(
                    ["powershell.exe", "-NoProfile", "-Command", command],
                    env=link_environment, check=True, capture_output=True,
                )

            def desktop_install():
                command = (
                    "& (Join-Path $env:JTS_TEST_ROOT 'windows-npm.ps1') "
                    "-Directory (Join-Path $env:JTS_TEST_ROOT 'desktop') -Action desktop-install; "
                    "exit $LASTEXITCODE"
                )
                result = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                    env=environment, capture_output=True, text=True, errors="replace",
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            plain = "mock npm install --foreground-scripts"
            linked = "mock npm link @scratch/scratch-gui --no-save --foreground-scripts"

            # Without any GUI link, Desktop installs from its package.json.
            self.assertIn(plain, desktop_install())

            # A Desktop link without the global link (for example after a Node.js update) is not kept.
            junction(r"desktop\node_modules\@scratch\scratch-gui", "gui")
            self.assertIn(plain, desktop_install())

            # A global link to a different GUI is not used.
            junction(r"global\@scratch\scratch-gui", "other-gui")
            self.assertIn(plain, desktop_install())

            # Matching Desktop and global links keep the local GUI.
            junction(r"global\@scratch\scratch-gui", "gui")
            output = desktop_install()
            self.assertIn(linked, output)
            self.assertIn("Keeping the Desktop link to the local GUI", output)

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_stop_preserves_browser_and_unrelated_processes(self):
        helper = subprocess.check_output(
            ["wslpath", "-w", str(ROOT / "scripts/windows-stop.ps1")], text=True,
        ).strip()
        environment = os.environ.copy()
        environment["JTS_TEST_STOP"] = helper
        environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_STOP"]))
        command = (
            "$token = 'jtBrickTiles-start-test123'; $date = Get-Date; "
            "$global:JTS_ITEMS = @("
            "[pscustomobject]@{ProcessId=100; ParentProcessId=1; Name='node.exe'; "
            "CommandLine=\"node scripts/start.js --jtBrickTiles-start=$token\"; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=101; ParentProcessId=100; Name='cmd.exe'; "
            "CommandLine='electron'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=102; ParentProcessId=101; Name='electron.exe'; "
            "CommandLine='electron'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=103; ParentProcessId=102; Name='node.exe'; "
            "CommandLine='renderer'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=104; ParentProcessId=1; Name='node.exe'; "
            "CommandLine='unrelated'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=106; ParentProcessId=100; Name='chrome.exe'; "
            "CommandLine='browser'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=105; ParentProcessId=1; Name='node.exe'; "
            "CommandLine=\"npm start --jtBrickTiles-start=$token\"; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=107; ParentProcessId=999; Name='node.exe'; "
            "CommandLine=\"webpack serve --env=jtBrickTiles-start=$token\"; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=108; ParentProcessId=998; Name='electron.exe'; "
            "CommandLine=\"electron.exe . --jtBrickTiles-start=$token\"; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=109; ParentProcessId=108; Name='electron.exe'; "
            "CommandLine='electron.exe --type=renderer'; CreationDate=$date},"
            "[pscustomobject]@{ProcessId=110; ParentProcessId=1; Name='electron.exe'; "
            "CommandLine='electron.exe . --jtBrickTiles-start=jtBrickTiles-start-other'; CreationDate=$date}); "
            "$global:JTS_STOPPED = [System.Collections.Generic.List[int]]::new(); "
            "function Get-CimInstance { param($ClassName, $Filter); "
            "if ($Filter) { $id = [int]($Filter -replace 'ProcessId = ', ''); "
            "return $global:JTS_ITEMS | Where-Object { $_.ProcessId -eq $id } }; return $global:JTS_ITEMS }; "
            "Remove-Item Alias:kill; "
            "function kill { [CmdletBinding()] param([int]$Id); $global:JTS_STOPPED.Add($Id) }; "
            "& $env:JTS_TEST_STOP -StartToken $token; "
            "$actual = ($global:JTS_STOPPED | Sort-Object) -join ','; "
            "if ($actual -ne '100,101,102,103,105,107,108,109') { Write-Error \"Unexpected stopped processes: $actual\"; exit 1 }"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            env=environment, capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        missing = (
            "function Get-CimInstance { return @() }; "
            "& $env:JTS_TEST_STOP -StartToken jtBrickTiles-start-test123"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", missing],
            env=environment, capture_output=True, text=True, errors="replace",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No Windows start process found", result.stderr)


if __name__ == "__main__":
    unittest.main()
