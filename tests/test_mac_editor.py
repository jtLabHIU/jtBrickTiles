import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import unittest


ADDON_DIR = Path(__file__).resolve().parents[1]
PACKAGES = ["task-herder", "scratch-storage", "scratch-svg-renderer", "scratch-paint", "scratch-render", "scratch-vm"]


@unittest.skipUnless(shutil.which("flock"), "flock is required")
class MacEditorTests(unittest.TestCase):
    """"build editor" and "start editor" on macOS, with a mock npm."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="jtBrickTiles test ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.addon = self.root / "jtBrickTiles"
        (self.addon / "scripts").mkdir(parents=True)
        for name in ("build", "start", "editor-mac.sh", "operation-locks.sh", "node-update-state.sh"):
            shutil.copy2(ADDON_DIR / "scripts" / name, self.addon / "scripts" / name)
        self.editor = self.addon / "repos/scratch-editor"
        for name in PACKAGES:
            (self.editor / "packages" / name / "dist").mkdir(parents=True)
        (self.editor / "packages/scratch-gui").mkdir()
        (self.editor / "packages/scratch-gui/package.json").write_text("{}")
        (self.editor / "node_modules/.bin").mkdir(parents=True)
        (self.editor / "node_modules/.bin/webpack").touch()
        (self.editor / ".nvmrc").write_text("24.23.0\n")
        commands = self.root / "commands"
        commands.mkdir()
        for name, body in (
            ("node", 'echo "$NODE"'),
            ("npm", (
                'echo "$* env=$NODE_ENV port=$PORT options=$NODE_OPTIONS in ${PWD##*/}" >> "$CALLS"\n'
                'echo "output of $*"\n'
                'if [ -n "$FAIL" ] && [[ "$*" == *"$FAIL"* ]]; then exit 7; fi\n'
                'if [ "$2" == "start" ] && [ -n "$SERVE" ]; then echo serving; exec sleep 30; fi'
            )),
        ):
            (commands / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
            (commands / name).chmod(0o755)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = str(free.getsockname()[1])
        self.calls = self.root / "calls"
        self.environment = os.environ.copy()
        self.environment.update(
            ETROBO_ADDON=str(self.root), ETROBO_OS="mac", CALLS=str(self.calls), NODE="v24.23.0", FAIL="", SERVE="",
            PORT=self.port, NODE_OPTIONS="", PATH=f"{commands}{os.pathsep}{self.environment['PATH']}",
        )

    def run_command(self, *arguments, **changes):
        self.calls.write_text("")
        result = subprocess.run(
            ["bash", str(self.addon / "scripts" / arguments[0]), *arguments[1:]],
            env={**self.environment, **changes}, capture_output=True, text=True, timeout=30,
        )
        return result, self.calls.read_text().splitlines()

    def call(self, command, mode="production"):
        port = self.port
        return f"{command} env={mode} port={port} options=--max-old-space-size=4096 in scratch-editor"

    def packages(self, *names):
        # As in pages.yml, the page finds the worker of scratch-storage in its own folder.
        options = {"scratch-storage": " -- --output-public-path ./"}
        return [self.call(f"run build --workspace @scratch/{name}{options.get(name, '')}") for name in names]

    def test_build_editor(self):
        gui = [self.call(f"run {script} --workspace @scratch/scratch-gui") for script in ("clean", "build:dev")]
        for arguments, packages in (((), ()), (("editor",), ()), (("--rebuild",), ("scratch-vm",)),
                                    (("editor", "--refresh"), PACKAGES)):
            result, calls = self.run_command("build", *arguments)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls, self.packages(*packages) + gui)
        self.assertIn("output of run clean", (self.addon / "logs/build_scratch-editor.log").read_text())

        # A package that was never built is not left out, whatever the option is.
        (self.editor / "packages/scratch-render/dist").rmdir()
        for arguments in ((), ("--rebuild",)):
            result, calls = self.run_command("build", *arguments)
            self.assertEqual(calls, self.packages(*PACKAGES) + gui)
            self.assertIn("scratch-render has not been built yet", result.stdout)

        # The first failure stops the build.
        result, calls = self.run_command("build", FAIL="scratch-paint")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(calls, self.packages(*PACKAGES[:4]))
        self.assertIn("@scratch/scratch-paint build failed", result.stderr)
        result, _ = self.run_command("build", FAIL="build:dev")
        self.assertEqual(result.returncode, 1)
        self.assertIn("scratch-gui build failed", result.stderr)

        # The user's own options for Node.js are kept.
        _, calls = self.run_command("build", NODE_OPTIONS="--trace-warnings")
        self.assertIn("options=--trace-warnings ", calls[0])

    def test_unprepared_environment_stops_before_npm(self):
        for command in ("build", "start"):
            result, calls = self.run_command(command, NODE="v20.0.0")
            self.assertEqual((result.returncode, calls), (1, []))
            self.assertIn("Node.js 20.0.0 is in use, but 24.23.0 is required", result.stderr)
            # Another command uses the editor.
            (self.addon / "logs").mkdir(exist_ok=True)
            lock = self.addon / "logs/operation-editor.lock"
            with subprocess.Popen(["flock", str(lock), "-c", "echo locked; read line"], text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE) as holder:
                self.assertEqual(holder.stdout.readline(), "locked\n")
                result, calls = self.run_command(command)
                holder.communicate("\n")
            self.assertEqual((result.returncode, calls), (1, []))
            self.assertIn("already being built or run", result.stderr)
        (self.editor / "node_modules/.bin/webpack").unlink()
        for command in ("build", "start"):
            result, calls = self.run_command(command)
            self.assertEqual((result.returncode, calls), (1, []))
            self.assertIn("Run jtBrickTiles install first", result.stderr)

    def test_other_targets_are_only_for_windows(self):
        for arguments in (("build", "s3h"), ("build", "desktop"), ("build", "dist"), ("build", "microbit"),
                          ("start", "s3h"), ("start", "desktop")):
            result, calls = self.run_command(*arguments)
            self.assertEqual((result.returncode, calls), (1, []))
            self.assertIn("only available on Windows", result.stderr)

    def test_start_editor(self):
        server = self.call("run start --workspace @scratch/scratch-gui", "development")
        # The server is meant to run until Ctrl+C, so its end is an error.
        for arguments, packages in (((), ()), (("--rebuild",), ("scratch-vm",)), (("--refresh",), PACKAGES)):
            result, calls = self.run_command("start", *arguments)
            self.assertEqual(result.returncode, 1)
            self.assertIn("ended with status 0", result.stderr)
            self.assertEqual(calls, self.packages(*packages) + [server])
        result, _ = self.run_command("start", FAIL="run start")
        self.assertIn("ended with status 7", result.stderr)
        result, calls = self.run_command("start", "--rebuild", FAIL="scratch-vm")
        self.assertEqual((result.returncode, calls), (1, self.packages("scratch-vm")))
        for port in ("0", "65536", "abc"):
            result, calls = self.run_command("start", PORT=port)
            self.assertEqual((result.returncode, calls), (1, []))
            self.assertIn("Invalid development server port", result.stderr)

        # Ctrl+C reaches every process of the terminal.
        process = subprocess.Popen(
            ["bash", str(self.addon / "scripts/start")], env={**self.environment, "SERVE": "yes"},
            start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        )
        output = ""
        while "serving" not in output:
            line = process.stdout.readline()
            self.assertTrue(line, output)
            output += line
        os.killpg(process.pid, signal.SIGINT)
        output += process.communicate(timeout=10)[0]
        self.assertEqual(process.returncode, 130, output)
        self.assertNotIn("Error", output)
        self.assertIn("serving", (self.addon / "logs/start_scratch-editor.log").read_text())

    @unittest.skipUnless(Path("/usr/sbin/lsof").exists(), "lsof of macOS is required")
    def test_start_editor_tells_who_uses_the_port(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            result, calls = self.run_command("start", PORT=str(server.getsockname()[1]))
        self.assertEqual((result.returncode, calls), (1, []))
        self.assertIn(f"(PID {os.getpid()})", result.stderr)


if __name__ == "__main__":
    unittest.main()
