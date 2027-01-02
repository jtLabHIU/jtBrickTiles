import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest


ADDON_DIR = Path(__file__).resolve().parents[1]


class ScriptValidationTests(unittest.TestCase):
    def test_linux_powershell_installation(self):
        source = (ADDON_DIR / "scripts/install").read_text()
        function = source.split("install_linux_powershell() {", 1)[1].split("\n}\n", 1)[0]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = root / "commands"
            commands.mkdir()
            for name in ("mktemp", "rm"):
                (commands / name).symlink_to(shutil.which(name))
            mocks = {
                "apt-cache": '[ "$AVAILABLE" = yes ]',
                "dpkg-query": '[ "$REGISTERED" = yes ] && printf installed',
                "curl": 'echo "curl $*" >> "$CALLS"; [ "$FAIL_DOWNLOAD" != yes ]',
                "sudo": (
                    'echo "sudo $*" >> "$CALLS"\n'
                    'if [ "$FAIL_SUDO" = "$1 $2" ]; then exit 1; fi\n'
                    'if [ "$1 $2" = "apt install" ] && [ "$NO_PWSH" != yes ]; then\n'
                    '  printf "#!/bin/bash\\nexit 0\\n" > "$MOCK_BIN/pwsh"\n'
                    '  /bin/chmod +x "$MOCK_BIN/pwsh"\n'
                    'fi\n'
                ),
            }
            for name, body in mocks.items():
                command = commands / name
                command.write_text(f"#!/bin/bash\n{body}\n")
                command.chmod(0o755)
            environment = os.environ.copy()
            environment.update(PATH=str(commands), MOCK_BIN=str(commands), CALLS=str(root / "calls"))
            script = "install_linux_powershell() {" + function + "\n}\ninstall_linux_powershell ubuntu 26.04"

            def run(**settings):
                (root / "calls").unlink(missing_ok=True)
                (commands / "pwsh").unlink(missing_ok=True)
                return subprocess.run(
                    ["/bin/bash", "-c", script], env={**environment, **settings},
                    capture_output=True, text=True,
                )

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            calls = (root / "calls").read_text()
            self.assertIn("https://packages.microsoft.com/config/ubuntu/26.04/packages-microsoft-prod.deb", calls)
            self.assertIn("sudo dpkg -i ", calls)
            self.assertIn("sudo apt update", calls)
            self.assertIn("sudo apt install -y powershell", calls)

            result = run(AVAILABLE="yes")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "calls").read_text().splitlines(), ["sudo apt install -y powershell"])

            result = run(REGISTERED="yes")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already exists but PowerShell is unavailable", result.stderr)
            self.assertFalse((root / "calls").exists())

            result = run(FAIL_DOWNLOAD="yes")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Could not download", result.stderr)
            self.assertNotIn("sudo dpkg", (root / "calls").read_text())

            result = run(FAIL_SUDO="dpkg -i")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Could not register", result.stderr)
            self.assertNotIn("sudo apt install", (root / "calls").read_text())

            result = run(AVAILABLE="yes", NO_PWSH="yes")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("failed to start after installation", result.stderr)

            (root / "calls").unlink(missing_ok=True)
            (commands / "pwsh").write_text("#!/bin/bash\nexit 0\n")
            (commands / "pwsh").chmod(0o755)
            result = subprocess.run(
                ["/bin/bash", "-c", script], env=environment,
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / "calls").exists())

            (commands / "pwsh").write_text("#!/bin/bash\nexit 1\n")
            result = subprocess.run(
                ["/bin/bash", "-c", script], env=environment,
                capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Existing Linux PowerShell failed to start", result.stderr)

    def test_addonman_marks_activation_source(self):
        manager = ADDON_DIR.parent / "scripts/addonman"
        if not manager.is_file():
            self.skipTest("addonman is not available")
        with tempfile.TemporaryDirectory(prefix="jtBrickTiles tests ") as temporary:
            root = Path(temporary)
            scripts = root / "jtBrickTiles/scripts"
            scripts.mkdir(parents=True)
            launcher = scripts / "jtBrickTiles"
            launcher.write_text(
                '#!/usr/bin/env bash\n'
                'printf "%s %s" "$ETROBO_ADDON_ACTIVATION_SOURCE" "$*" > "$CALLS"\n'
            )
            launcher.chmod(0o755)
            commands = root / "commands"
            commands.mkdir()
            for name, body in (
                ("x-terminal-emulator", 'exec bash -c "$4"'),
                ("powershell.exe", 'printf "Ubuntu\\n"'),
                ("wt.exe", 'exec bash -c "$9"'),
            ):
                command = commands / name
                command.write_text(f"#!/usr/bin/env bash\n{body}\n")
                command.chmod(0o755)
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root), CALLS=str(root / "calls"),
                PATH=f"{commands}{os.pathsep}{environment['PATH']}",
            )
            for os_name in ("linux", "win"):
                environment["ETROBO_OS"] = os_name
                for mode in ("shell", "terminal"):
                    with self.subTest(os=os_name, mode=mode):
                        (root / "calls").unlink(missing_ok=True)
                        result = subprocess.run(
                            ["bash", str(manager), "open", "jtBrickTiles", mode],
                            env=environment, capture_output=True, text=True,
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual((root / "calls").read_text(), "addonman activate")

    def test_no_clone_installs_tools_and_reports_incomplete_setup_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            addon = root / "jtBrickTiles"
            addon.mkdir()
            (addon / "scripts").mkdir()
            commands = root / "commands"
            commands.mkdir()
            calls = root / "calls"
            for name, body in (
                ("sudo", 'echo "sudo $*" >> "$CALLS"'),
                ("dpkg", "echo i386"),
                ("npm", 'echo "npm $* in $PWD" >> "$CALLS"; '
                 'if [ "${PWD##*/}" == "s3h" ] && [ -n "$FAIL_S3H" ]; then exit 1; fi'),
            ):
                command = commands / name
                command.write_text(f"#!/usr/bin/env bash\n{body}\n")
                command.chmod(0o755)
            nvm = root / "nvm"
            nvm.mkdir()
            (nvm / "nvm.sh").write_text(
                'nvm() { echo "nvm $*" >> "$CALLS"; }\n'
            )
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root),
                ETROBO_USERPROFILE=str(root),
                NVM_DIR=str(nvm),
                ETROBO_OS="linux",
                PATH=f"{commands}{os.pathsep}{environment['PATH']}",
                CALLS=str(calls),
                no_clone="inherited",
                incomplete="inherited",
                node_ready="inherited",
            )
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone"],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 10)
            self.assertEqual(result.stderr.splitlines().count("  jtBrickTiles install"), 1)
            self.assertIn("ACTION REQUIRED", result.stderr)
            self.assertIn("append its absolute path to the command", result.stderr)
            self.assertFalse((addon / "repos").is_symlink())
            self.assertFalse((root / "jtBrickTilesRepos").exists())

            target = root / "existing repos 'quoted'"
            (addon / "repos").symlink_to(os.path.relpath(target, addon), target_is_directory=True)
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone"],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 10)
            command = next(line for line in result.stderr.splitlines() if line.startswith("  jtBrickTiles install "))
            self.assertEqual(shlex.split(command), ["jtBrickTiles", "install", str(target)])
            self.assertFalse(target.exists())

            target.mkdir()
            editor = target / "scratch-editor"
            subprocess.run(["git", "init", "-q", str(editor)], check=True)
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone"],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 10)
            self.assertEqual(result.stderr.count("  jtBrickTiles install "), 1)
            command = next(line for line in result.stderr.splitlines() if line.startswith("  jtBrickTiles install "))
            self.assertEqual(shlex.split(command), ["jtBrickTiles", "install", str(target)])
            self.assertIn("existing repository link target", result.stderr)
            self.assertIn(".nvmrc", result.stderr)
            self.assertNotIn("nvm install", calls.read_text())
            self.assertNotIn("npm ", calls.read_text())
            self.assertNotIn("wine", calls.read_text())
            self.assertNotIn("mono-devel", calls.read_text())
            self.assertNotIn("dpkg --add-architecture", calls.read_text())
            self.assertFalse((target / "scratch-desktop").exists())
            self.assertFalse((target / "s3h").exists())
            self.assertEqual((addon / "repos").resolve(), target)

            before = calls.read_text()
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone", str(root / "other")],
                env=environment, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already points to a different directory", result.stderr)
            self.assertEqual(calls.read_text(), before)

            (editor / ".nvmrc").write_text("20\n")
            subprocess.run(["git", "init", "-q", str(target / "scratch-desktop")], check=True)
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone"],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 10, result.stderr)
            self.assertIn("nvm install 20", calls.read_text())
            self.assertEqual(calls.read_text().count("npm install"), 2)
            self.assertIn("Skipping missing repository", (addon / "logs/install_s3h.log").read_text())
            (target / "s3h").mkdir()
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone"],
                env=environment, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not a Git repository", result.stderr)
            for name in ("s3h", "pxt-jtbricktiles"):
                subprocess.run(["git", "init", "-q", str(target / name)], check=True)
            (target / "s3h/scripts").mkdir()
            (target / "s3h/scripts/install-external-apps.sh").write_text('echo "external apps" >> "$CALLS"\n')
            desktop_log = (addon / "logs/install_scratch-desktop.log").read_text()
            self.assertTrue(desktop_log.startswith("Installing scratch-desktop ..."), desktop_log)
            self.assertEqual(desktop_log.count("Installing scratch-desktop ..."), 1)
            (addon / "repos").unlink()
            before_npm = calls.read_text().count("npm install")
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone", str(target)],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((addon / "repos").resolve(), target)
            self.assertEqual(calls.read_text().count("npm install"), before_npm + 3)
            self.assertIn(f"npm install --omit=optional in {target / 's3h'}", calls.read_text())
            self.assertIn(f"npm install in {target / 'scratch-editor'}", calls.read_text())
            self.assertNotIn("external apps", calls.read_text())
            environment["FAIL_S3H"] = "yes"
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), "--no-clone", str(target)],
                env=environment, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Could not install s3h dependencies", result.stderr)

    def test_addonman_starts_shell_when_repositories_are_missing(self):
        manager = ADDON_DIR.parent / "scripts/addonman"
        if not manager.is_file():
            self.skipTest("addonman is not available")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            addon = root / "jtBrickTiles"
            scripts = addon / "scripts"
            scripts.mkdir(parents=True)
            (scripts / "install").write_text('#!/bin/sh\ntouch "$INSTALL_CALLED"\n')
            (scripts / "install").chmod(0o755)
            for name in ("jtBrickTiles", "activate"):
                wrapper = scripts / name
                script = shlex.quote(str(ADDON_DIR / "scripts" / name))
                wrapper.write_text(f'#!/bin/sh\nexec /bin/bash {script} "$@"\n')
                wrapper.chmod(0o755)
            commands = root / "commands"
            commands.mkdir()
            for name, body in (
                ("git", "exit 0"),
                ("bash", 'printf "%s\\n%s\\n%s\\n" "$PWD" "$ETROBO_ADDON_JTBRICKTILES_ACTIVATION" "$*" > "$SHELL_CAPTURE"'),
            ):
                command = commands / name
                command.write_text(f"#!/bin/sh\n{body}\n")
                command.chmod(0o755)
            nvm = root / "nvm"
            nvm.mkdir()
            (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
            capture = root / "shell-capture"
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root), ETROBO_USERPROFILE=str(root),
                ETROBO_OS="linux", NVM_DIR=str(nvm), SHELL_CAPTURE=str(capture),
                PATH=f"{commands}{os.pathsep}{environment['PATH']}",
                INSTALL_CALLED=str(root / "install-called"),
            )
            result = subprocess.run(
                ["/bin/bash", str(manager), "open", "jtBrickTiles", "shell"],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(capture.read_text().splitlines(), [str(addon), "activated", "-i"])
            self.assertEqual(result.stderr.splitlines().count("  jtBrickTiles install"), 1)
            self.assertIn("ACTION REQUIRED", result.stderr)
            self.assertIn("append its absolute path to the install command", result.stderr)
            self.assertFalse((addon / "repos").exists())
            self.assertFalse((root / "install-called").exists())

    def prepare_activation(self, root, os_name):
        """Create a prepared environment with mock commands, and return a function that activates it."""
        addon = root / "jtBrickTiles"
        for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles"):
            subprocess.run(["git", "init", "-q", str(root / "clones" / name)], check=True)
        (root / "clones/scratch-editor/.nvmrc").write_text("24.22.2\n")
        scripts = addon / "scripts"
        scripts.mkdir(parents=True)
        (addon / "repos").symlink_to(root / "clones", target_is_directory=True)
        (scripts / "setup-windows-node.ps1").write_text("")
        shutil.copy2(ADDON_DIR / "scripts/node-update-state.sh", scripts / "node-update-state.sh")
        # The activation must call neither of these.
        for name in ("install", "build"):
            (scripts / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n')
            (scripts / name).chmod(0o755)
        nvm = root / "nvm"
        nvm.mkdir()
        (nvm / "nvm.sh").write_text(
            'nvm() { echo "nvm $*" >> "$CALLS"; [ -z "$NVM_FAILS" ]; }\n'
        )
        # On macOS, the nvm in BeerHall is used, whatever NVM_DIR is.
        hall = root / "BeerHall"
        if os_name == "mac":
            hall.mkdir()
            nvm.rename(hall / ".nvm")
            nvm.mkdir()
            (nvm / "nvm.sh").write_text('nvm() { echo "outside nvm $*" >> "$CALLS"; }\n')
        commands = root / "commands"
        commands.mkdir()
        (commands / "git").symlink_to(shutil.which("git", path=os.defpath))
        for name, body in (
            ("wslpath", "echo mock-path"),
            # Return the next status in the list, and succeed after the last one.
            ("powershell.exe", (
                'echo "windows $*" >> "$CALLS"\n'
                'read -r status rest < "$STATUSES"\n'
                'echo "$rest" > "$STATUSES"\n'
                'exit "${status:-0}"'
            )),
            ("sleep", 'echo "sleep $*" >> "$CALLS"'),
            ("bash", 'echo "shell $ETROBO_ADDON_JTBRICKTILES_ACTIVATION $PWD" >> "$CALLS"'),
        ):
            (commands / name).write_text(f"#!/bin/sh\n{body}\n")
            (commands / name).chmod(0o755)
        (addon / "logs").mkdir()
        state = addon / "logs/node-update.state"
        state.write_text(f"{root}/clones/scratch-editor\n{root}/clones/scratch-desktop\n24.22.2\n")
        calls = root / "calls"
        statuses = root / "statuses"
        environment = os.environ.copy()
        environment.update(
            ETROBO_ADDON=str(root), ETROBO_OS=os_name, NVM_DIR=str(nvm), BEERHALL=str(hall),
            CALLS=str(calls), STATUSES=str(statuses), NVM_FAILS="",
            PATH=f"{commands}{os.pathsep}{environment['PATH']}",
        )

        def activate(windows="", **settings):
            calls.write_text("")
            statuses.write_text(f"{windows}\n")
            result = subprocess.run(
                ["/bin/bash", str(ADDON_DIR / "scripts/activate")],
                env={**environment, **settings}, capture_output=True, text=True,
            )
            recorded = calls.read_text().splitlines()
            # Whatever is missing, the shell opens and nothing is installed or built.
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(recorded[-1], f"shell activated {addon}")
            self.assertFalse([line for line in recorded if line.startswith(("install", "build"))])
            self.assertLessEqual(result.stderr.count("ACTION REQUIRED"), 1)
            guidance = [line.strip() for line in result.stderr.splitlines() if line.startswith("  jtBrickTiles ")]
            return recorded, guidance, result.stderr

        return addon, activate

    def test_activation_guides_without_installing(self):
        install = ["jtBrickTiles install", "jtBrickTiles activate"]
        for os_name in ("linux", "mac", "win"):
            with self.subTest(os=os_name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                addon, activate = self.prepare_activation(root, os_name)

                # Everything is ready, however the activation is started.
                for source in ("", "addonman", "workspace"):
                    recorded, guidance, stderr = activate(ETROBO_ADDON_ACTIVATION_SOURCE=source)
                    self.assertEqual(guidance, [])
                    self.assertNotIn("ACTION REQUIRED", stderr)
                    self.assertIn("nvm use 24.22.2", recorded)
                    windows = [line for line in recorded if line.startswith("windows")]
                    self.assertEqual(len(windows), 1 if os_name == "win" else 0)

                # Any missing repository is named.
                for name in ("scratch-desktop", "s3h", "pxt-jtbricktiles"):
                    (root / "clones" / name).rename(root / name)
                    recorded, guidance, stderr = activate()
                    self.assertEqual(guidance, install)
                    self.assertIn(f"The repository {name} is missing.", stderr)
                    self.assertIn("nvm use 24.22.2", recorded)
                    (root / name).rename(root / "clones" / name)

                # nvm or its Node.js version is missing.
                _, guidance, stderr = activate(NVM_FAILS="yes")
                self.assertEqual(guidance, install)
                self.assertIn("could not be activated with nvm", stderr)
                variable = "BEERHALL" if os_name == "mac" else "NVM_DIR"
                _, guidance, stderr = activate(**{variable: str(root / "missing-nvm")})
                self.assertEqual(guidance, install)
                self.assertIn("nvm is not available", stderr)

                # Without a version, no Node.js is switched.
                for content in ("", None):
                    nvmrc = root / "clones/scratch-editor/.nvmrc"
                    nvmrc.unlink() if content is None else nvmrc.write_text(content)
                    recorded, guidance, stderr = activate()
                    self.assertEqual(guidance, install)
                    self.assertIn("version file is missing or empty", stderr)
                    self.assertEqual(len(recorded), 1)

                # Without a link, the location can be chosen.
                (addon / "repos").unlink()
                _, guidance, stderr = activate()
                self.assertEqual(guidance, install)
                self.assertIn("append its absolute path", stderr)

    def test_mac_shell_keeps_the_activated_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            # The settings of login shells set the prompt, and reset PATH.
            (root / ".bash_profile").write_text("PS1='etrobo> '; export PATH=/usr/bin:/bin\n")
            path = f"{root}/node:{os.environ['PATH']}"
            result = subprocess.run(
                ["bash", "--rcfile", str(ADDON_DIR / "scripts/activate-mac.bashrc"), "-i", "-c",
                 'echo "[$PS1] $PATH ${activated_path-unset}"'],
                env={**os.environ, "HOME": str(root), "PATH": path, "TERM_PROGRAM": "test"},
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(result.stdout.splitlines()[-1], f"[etrobo> ] {path} unset", result.stderr)

        # Only macOS uses the file, for both the activated and the deactivated shell.
        for os_name in ("linux", "mac"):
            for arguments in ((), ("deactivate",)):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary).resolve()
                    addon, activate = self.prepare_activation(root, os_name)
                    (root / "commands/bash").write_text('#!/bin/sh\necho "$*" > "$ARGUMENTS"\n')
                    environment = dict(
                        os.environ, ETROBO_ADDON=str(root), ETROBO_OS=os_name, NVM_DIR=str(root / "nvm"),
                        BEERHALL=str(root / "BeerHall"), CALLS=str(root / "calls"), NVM_FAILS="",
                        ARGUMENTS=str(root / "arguments"),
                        PATH=f"{root / 'commands'}{os.pathsep}{os.environ['PATH']}",
                    )
                    subprocess.run(["/bin/bash", str(ADDON_DIR / "scripts/activate"), *arguments],
                                   env=environment, capture_output=True, check=True)
                    expected = f"--rcfile {addon}/scripts/activate-mac.bashrc -i" if os_name == "mac" else "-i"
                    self.assertEqual((root / "arguments").read_text().strip(), expected)

    def test_windows_activation_guides_by_cause(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            addon, activate = self.prepare_activation(root, "win")
            install = ["jtBrickTiles install", "jtBrickTiles activate"]
            retry = ["jtBrickTiles activate"]

            def attempts(recorded):
                return len([line for line in recorded if line.startswith("windows")])

            # A temporary failure to start PowerShell is retried and leaves no guidance.
            for statuses, count in (("1", 2), ("1 255", 3)):
                recorded, guidance, stderr = activate(statuses)
                self.assertEqual(attempts(recorded), count)
                self.assertEqual(recorded.count("sleep 2"), count - 1)
                self.assertEqual(guidance, [])
                self.assertNotIn("ACTION REQUIRED", stderr)

            # A lasting one does not suggest installing.
            recorded, guidance, stderr = activate("1 1 1")
            self.assertEqual(attempts(recorded), 3)
            self.assertEqual(guidance, retry)
            self.assertIn("could not be started (status 1)", stderr)

            # Failures reported by the setup script itself are not retried.
            for status, expected, message in (
                ("10", install, "is not installed on Windows"),
                ("11", retry, "could not be activated on Windows"),
                ("12", retry, "could not be activated on Windows"),
            ):
                with self.subTest(status=status):
                    recorded, guidance, stderr = activate(status)
                    self.assertEqual(attempts(recorded), 1)
                    self.assertEqual(guidance, expected)
                    self.assertIn(message, stderr)

            # A version or location that was not prepared needs the installer, after switching Node.js.
            state = addon / "logs/node-update.state"
            prepared = state.read_text()
            for content in (prepared.replace("24.22.2", "22"), prepared.replace("clones", "old"), None):
                state.unlink() if content is None else state.write_text(content)
                recorded, guidance, stderr = activate()
                self.assertEqual(attempts(recorded), 1)
                self.assertEqual(guidance, install)
                self.assertIn("are not prepared for Node.js 24.22.2", stderr)

            # The installer would fail as well while Windows does not start, so that comes first.
            _, guidance, stderr = activate("1 1 1")
            self.assertEqual(guidance, retry)
            self.assertIn("are not prepared for Node.js 24.22.2", stderr)
            self.assertLess(stderr.index("- Windows PowerShell"), stderr.index("- The dependencies"))
            _, guidance, _ = activate("11")
            self.assertEqual(guidance, install)

    def test_install_reports_missing_flock(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "jtBrickTiles").mkdir()
            commands = root / "commands"
            commands.mkdir()
            # Provide everything needed up to the lock except flock itself.
            for name in ("git", "realpath", "mkdir"):
                (commands / name).symlink_to(shutil.which(name))
            environment = os.environ.copy()
            environment.update(ETROBO_ADDON=str(root), ETROBO_OS="linux", PATH=str(commands))
            result = subprocess.run(
                ["/bin/bash", str(ADDON_DIR / "scripts/install"), str(root / "repos")],
                env=environment, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("flock was not found", result.stderr)
            self.assertNotIn("Another jtBrickTiles install", result.stderr)
            self.assertFalse((root / "jtBrickTiles/logs").exists())

    def test_mac_install_prepares_only_the_editor(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            addon = root / "jtBrickTiles"
            (addon / "scripts").mkdir(parents=True)
            shutil.copy2(ADDON_DIR / "scripts/install-mac.sh", addon / "scripts/install-mac.sh")
            hall = root / "BeerHall"
            tools = hall / "usr/local/bin"
            tools.mkdir(parents=True)
            commands = root / "commands"
            commands.mkdir()
            git = shutil.which("git")
            # Homebrew makes the tool that it is asked for.
            tool = '#!/usr/bin/env bash\n[ "${0##*/}" != "gh" ] || [ -n "$GH_LOGGED_IN" ]\n'
            for command, body in (
                (tools / "brew", (
                    'echo "brew $*" >> "$CALLS"\n'
                    'if [ "$2" == "$FAIL_TOOL" ]; then exit 1; fi\n'
                    'printf "%s" "$TOOL" > "${0%/*}/$2"; chmod +x "${0%/*}/$2"'
                )),
                (commands / "sudo", 'echo "sudo $*" >> "$CALLS"'),
                (commands / "npm", 'echo "npm $* in ${PWD##*/}" >> "$CALLS"; [ -z "$FAIL_NPM" ]'),
                (commands / "git", (
                    'if [ "$1" == "clone" ]; then\n'
                    '  echo "clone $2" >> "$CALLS"\n'
                    f'  "{git}" init -q "$3"\n'
                    '  if [ "${3##*/}" == "scratch-editor" ]; then echo 20 > "$3/.nvmrc"; fi\n'
                    '  exit 0\n'
                    'fi\n'
                    f'exec "{git}" "$@"'
                )),
            ):
                command.write_text(f"#!/usr/bin/env bash\n{body}\n")
                command.chmod(0o755)
            (hall / ".nvm").mkdir()
            (hall / ".nvm/nvm.sh").write_text('nvm() { echo "nvm $*" >> "$CALLS"; }\n')
            # The shell settings of macOS point to another nvm, which must not be used.
            (root / "nvm").mkdir()
            (root / "nvm/nvm.sh").write_text('nvm() { echo "outside nvm $*" >> "$CALLS"; }\n')
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root), ETROBO_OS="mac", ETROBO_USERPROFILE=str(root / "user"),
                BEERHALL=str(hall), HOME=str(hall), NVM_DIR=str(root / "nvm"), CALLS=str(root / "calls"), TOOL=tool, GH_LOGGED_IN="",
                FAIL_TOOL="", FAIL_NPM="", incomplete="inherited",
                PATH=os.pathsep.join((str(commands), str(tools), environment["PATH"])),
            )

            def install(*arguments, **changes):
                (root / "calls").write_text("")
                result = subprocess.run(
                    ["bash", str(ADDON_DIR / "scripts/install"), *arguments],
                    env={**environment, **changes}, capture_output=True, text=True,
                )
                return result, (root / "calls").read_text().splitlines()

            # Outside BeerHall, nothing is changed.
            for changes in ({"BEERHALL": ""}, {"HOME": str(root)}):
                result, calls = install(**changes)
                self.assertEqual(result.returncode, 1)
                self.assertIn("BeerHall was not found", result.stderr)
                self.assertEqual(calls, [])
                self.assertFalse((addon / "logs").exists())

            # A tool that cannot be installed stops the installation before cloning.
            result, calls = install(FAIL_TOOL="gh")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Could not install gh", result.stderr)
            self.assertEqual(calls, ["brew install flock", "brew install gh"])

            # Without cloning, the tools are still prepared and no link is made.
            result, calls = install("--no-clone")
            self.assertEqual(result.returncode, 10)
            self.assertEqual(calls, ["brew install gh", "brew install shellcheck"])
            self.assertEqual(result.stderr.count("ACTION REQUIRED"), 1)
            self.assertFalse((addon / "repos").is_symlink())
            self.assertFalse((root / "user").exists())

            # All repositories are cloned, but only the editor gets its dependencies.
            clones = [f"clone https://github.com/jtLabHIU/{name}.git"
                      for name in ("scratch-editor", "scratch-desktop", "s3h", "pxt-jtbricktiles")]
            editor = ["nvm install 20", "nvm use 20", "npm install in scratch-editor"]
            result, calls = install(FAIL_NPM="yes")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Could not install scratch-editor dependencies", result.stderr)
            self.assertEqual(calls, clones + editor)
            result, calls = install()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls, editor)
            self.assertEqual((addon / "repos").resolve(), root / "user/jtBrickTilesRepos")
            self.assertEqual(result.stdout.count("gh auth login"), 1)
            result, calls = install(GH_LOGGED_IN="yes")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls, editor)
            self.assertNotIn("gh auth login", result.stdout)

            # Another location is refused, and the link is kept.
            result, calls = install(str(root / "other"))
            self.assertEqual(result.returncode, 1)
            self.assertIn("not supported on macOS yet", result.stderr)
            self.assertEqual(calls, [])
            self.assertEqual((addon / "repos").resolve(), root / "user/jtBrickTilesRepos")
            self.assertFalse((root / "other").exists())

            # A folder that is not a repository is never overwritten.
            shutil.rmtree(root / "user/jtBrickTilesRepos/s3h/.git")
            result, calls = install()
            self.assertEqual(result.returncode, 1)
            self.assertIn("is not a valid Git repository", result.stderr)
            self.assertEqual(calls, [])

            # An installation that is already running is reported.
            (tools / "flock").write_text("#!/usr/bin/env bash\nexit 1\n")
            result, calls = install()
            self.assertEqual(result.returncode, 1)
            self.assertIn("Another jtBrickTiles install is running", result.stderr)
            self.assertEqual(calls, [])

    def test_normal_install_clones_missing_repositories(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "jtBrickTiles").mkdir()
            (root / "jtBrickTiles/scripts").mkdir()
            commands = root / "commands"
            commands.mkdir()
            git = shutil.which("git")
            for name, body in (
                ("sudo", 'echo "sudo $*" >> "$SUDO_CALLS"'),
                ("gh", '[ "$*" == "auth token --hostname github.com" ] && [ -n "$GH_LOGGED_IN" ]'),
                ("dpkg", "echo i386"),
                ("npm", "exit 0"),
                ("git", (
                    'if [ "$1" == "clone" ]; then\n'
                    '  echo "$2" >> "$CALLS"\n'
                    '  mkdir -p "$3/.git"\n'
                    '  if [ "${3##*/}" == "scratch-editor" ]; then echo 20 > "$3/.nvmrc"; fi\n'
                    '  exit 0\n'
                    'fi\n'
                    f'exec "{git}" "$@"'
                )),
            ):
                command = commands / name
                command.write_text(f"#!/usr/bin/env bash\n{body}\n")
                command.chmod(0o755)
            nvm = root / "nvm"
            nvm.mkdir()
            (nvm / "nvm.sh").write_text("nvm() { return 0; }\n")
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root), NVM_DIR=str(nvm), ETROBO_OS="linux",
                PATH=f"{commands}{os.pathsep}{environment['PATH']}",
                CALLS=str(root / "calls"), SUDO_CALLS=str(root / "sudo-calls"), GH_LOGGED_IN="",
                no_clone="inherited", incomplete="inherited", node_ready="inherited",
            )
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), str(root / "repos")],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / "calls").read_text().splitlines(),
                [
                    "https://github.com/jtLabHIU/scratch-editor.git",
                    "https://github.com/jtLabHIU/scratch-desktop.git",
                    "https://github.com/jtLabHIU/s3h.git",
                    "https://github.com/jtLabHIU/pxt-jtbricktiles.git",
                ],
            )
            # The development tools are installed, and a missing login is only explained.
            self.assertIn(
                "sudo apt install -y git curl build-essential python3 gh shellcheck",
                (root / "sudo-calls").read_text().splitlines(),
            )
            self.assertEqual(result.stdout.count("gh auth login"), 1)

            existing = root / "existing-repos"
            for name in ("scratch-editor", "s3h"):
                subprocess.run([git, "init", "-q", str(existing / name)], check=True)
            (existing / "scratch-editor/.nvmrc").write_text("20\n")
            link = root / "jtBrickTiles/repos"
            link.unlink()
            link.symlink_to(existing, target_is_directory=True)
            (root / "calls").write_text("")
            environment["GH_LOGGED_IN"] = "yes"
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), str(existing)],
                env=environment, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (root / "calls").read_text().splitlines(),
                ["https://github.com/jtLabHIU/scratch-desktop.git",
                 "https://github.com/jtLabHIU/pxt-jtbricktiles.git"],
            )
            self.assertNotIn("gh auth login", result.stdout)
            self.assertTrue((existing / "scratch-desktop/.git").is_dir())
            self.assertTrue((root / "repos/s3h/.git").is_dir())
            self.assertIn("Using existing repository", (root / "jtBrickTiles/logs/install_s3h.log").read_text())
            self.assertNotIn("ACTION REQUIRED", result.stderr)

    def test_repos_pull_and_push_fast_forward_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            addon = root / "jtBrickTiles"
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root),
                GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@example.invalid",
                GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@example.invalid",
                GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
            )

            def git(*arguments, cwd=None):
                return subprocess.run(
                    ["git", *arguments], cwd=cwd, env=environment,
                    check=True, capture_output=True, text=True,
                ).stdout.strip()

            def commit(directory, name):
                (directory / name).write_text(name)
                git("add", name, cwd=directory)
                git("commit", "-q", "-m", name, cwd=directory)

            # Each repository is cloned from a bare remote; the seed clone acts as another machine.
            for name, clone in (
                ("jtBrickTiles", addon),
                ("scratch-editor", addon / "repos/scratch-editor"),
                ("scratch-desktop", addon / "repos/scratch-desktop"),
                ("s3h", addon / "repos/s3h"),
                ("pxt-jtbricktiles", addon / "repos/pxt-jtbricktiles"),
            ):
                remote = root / "remotes" / f"{name}.git"
                git("init", "-q", "--bare", "-b", "main", str(remote))
                seed = root / "seed" / name
                git("clone", "-q", str(remote), str(seed))
                git("checkout", "-q", "-b", "main", cwd=seed)
                if name == "jtBrickTiles":
                    (seed / ".gitignore").write_text("/repos\n/logs\n")
                    git("add", ".gitignore", cwd=seed)
                commit(seed, "initial")
                git("push", "-q", "origin", "main", cwd=seed)
                git("clone", "-q", str(remote), str(clone))
            (addon / "scripts").mkdir()
            shutil.copyfile(ADDON_DIR / "scripts/operation-locks.sh", addon / "scripts/operation-locks.sh")

            def repos(*arguments):
                return subprocess.run(
                    ["/bin/bash", str(ADDON_DIR / "scripts/repos"), *arguments],
                    env=environment, capture_output=True, text=True,
                )

            editor = addon / "repos/scratch-editor"
            other = root / "seed/scratch-editor"

            # Usage, version, and argument errors.
            result = repos("--help")
            self.assertEqual(result.returncode, 0)
            self.assertIn("usage: jtBrickTiles repos pull|push", result.stdout)
            self.assertEqual(repos("--version").returncode, 0)
            for arguments in ((), ("fetch",), ("pull", "unknown")):
                with self.subTest(arguments=arguments):
                    result = repos(*arguments)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Error:", result.stderr)

            # Pull fast-forwards the selected repository only.
            commit(other, "remote-change")
            git("push", "-q", "origin", "main", cwd=other)
            result = repos("pull", "desktop")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((editor / "remote-change").exists())
            commit(root / "seed/jtBrickTiles", "addon-change")
            git("push", "-q", "origin", "main", cwd=root / "seed/jtBrickTiles")
            result = repos("pull")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((editor / "remote-change").exists())
            self.assertTrue((addon / "addon-change").exists())
            self.assertIn("jtBrickTiles repos pull completed.", result.stdout)
            self.assertEqual(
                [line for line in result.stdout.splitlines() if line.startswith("== ")],
                ["== pull scratch-editor", "== pull scratch-desktop", "== pull s3h",
                 "== pull pxt-jtbricktiles", "== pull jtBrickTiles"],
            )

            # The MakeCode extension can be pulled and pushed on its own.
            commit(root / "seed/pxt-jtbricktiles", "extension-change")
            git("push", "-q", "origin", "main", cwd=root / "seed/pxt-jtbricktiles")
            result = repos("pull", "pxt")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((addon / "repos/pxt-jtbricktiles/extension-change").exists())
            commit(addon / "repos/pxt-jtbricktiles", "extension-local")
            result = repos("push", "pxt")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                git("rev-parse", "main", cwd=root / "remotes/pxt-jtbricktiles.git"),
                git("rev-parse", "HEAD", cwd=addon / "repos/pxt-jtbricktiles"),
            )

            # The addon itself can be pushed on its own.
            commit(addon, "addon-local")
            result = repos("push", "jtBrickTiles")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                git("rev-parse", "main", cwd=root / "remotes/jtBrickTiles.git"),
                git("rev-parse", "HEAD", cwd=addon),
            )

            # Push sends local commits when the upstream can fast-forward.
            commit(editor, "local-change")
            result = repos("push", "editor")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                git("rev-parse", "main", cwd=root / "remotes/scratch-editor.git"),
                git("rev-parse", "HEAD", cwd=editor),
            )

            # A behind or diverged branch is neither pushed nor merged.
            git("pull", "-q", "--ff-only", cwd=other)
            commit(other, "remote-only")
            git("push", "-q", "origin", "main", cwd=other)
            commit(editor, "local-only")
            local_head = git("rev-parse", "HEAD", cwd=editor)
            remote_head = git("rev-parse", "main", cwd=root / "remotes/scratch-editor.git")
            result = repos("push", "editor")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Run 'jtBrickTiles repos pull' first", result.stderr)
            self.assertEqual(git("rev-parse", "main", cwd=root / "remotes/scratch-editor.git"), remote_head)
            result = repos("pull", "editor")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(git("rev-parse", "HEAD", cwd=editor), local_head)
            self.assertIn("failed for: scratch-editor", result.stderr)

            # Other repositories continue after a failure, and the result still fails.
            git("reset", "-q", "--hard", "HEAD~1", cwd=editor)
            git("checkout", "-q", "--detach", cwd=addon / "repos/s3h")
            result = repos("pull")
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue((editor / "remote-only").exists())
            self.assertIn("detached HEAD", result.stderr)
            self.assertIn("failed for: s3h", result.stderr)
            git("checkout", "-q", "main", cwd=addon / "repos/s3h")

            # A running build or start of the same target blocks pull without waiting.
            holder = subprocess.Popen(
                ["flock", str(addon / "logs/operation-editor.lock"), "sleep", "30"],
                env=environment,
            )
            try:
                for _ in range(50):
                    if subprocess.run(
                        ["flock", "-n", str(addon / "logs/operation-editor.lock"), "true"],
                    ).returncode != 0:
                        break
                    subprocess.run(["sleep", "0.1"])
                result = repos("pull", "editor")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("already being built or run", result.stderr)
                self.assertEqual(repos("pull", "s3h").returncode, 0)
            finally:
                holder.kill()
                holder.wait()

    def test_unknown_subcommand_reports_error_on_stderr(self):
        environment = os.environ.copy()
        environment["ETROBO_ADDON"] = str(ADDON_DIR.parent)
        for subcommand in ("not-a-subcommand", "build-linked"):
            with self.subTest(subcommand=subcommand):
                result = subprocess.run(
                    ["bash", str(ADDON_DIR / "scripts/jtBrickTiles"), subcommand],
                    env=environment,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(subcommand, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_activated_shell_provides_lowercase_alias(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = root / "bin"
            commands.mkdir()
            launcher = commands / "jtBrickTiles"
            launcher.write_text('#!/usr/bin/env bash\nprintf "<%s>" "$@"\nexit 7\n')
            launcher.chmod(0o755)
            environment = os.environ.copy()
            environment.pop("BASH_FUNC_jtbricktiles%%", None)
            environment.update(
                HOME=str(root),
                PATH=f"{commands}:{environment['PATH']}",
                ACTIVATE_SCRIPT=str(ADDON_DIR / "scripts/activate"),
                addon_dir=str(root),
            )
            (root / "scripts").mkdir()
            shutil.copy2(ADDON_DIR / "scripts/activate-mac.bashrc", root / "scripts")
            # Run the real functions, which replace themselves with an interactive shell.
            for os_name in ("linux", "mac"):
                result = subprocess.run(
                    [
                        "bash",
                        "-c",
                        "source <(sed -n '/^open_shell() {$/,/^}$/p; /^start_activated_shell() {$/,/^}$/p' "
                        "\"$ACTIVATE_SCRIPT\"); start_activated_shell",
                    ],
                    input="jtbricktiles build 'two words'\nexit $?\n",
                    env={**environment, "ETROBO_OS": os_name},
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode, 7, result.stderr)
                self.assertIn("<build><two words>", result.stdout)

    def test_tracked_files_do_not_differ_only_in_case(self):
        result = subprocess.run(
            ["git", "-C", str(ADDON_DIR), "ls-files", "-z"],
            capture_output=True,
            text=True,
            check=True,
        )
        # Include directories, which collide in the same way as files.
        paths = set()
        for name in filter(None, result.stdout.split("\0")):
            path = Path(name)
            paths.update(str(item) for item in (path, *path.parents))
        self.assertIn("scripts/jtBrickTiles", paths)
        names = {}
        for path in sorted(paths):
            names.setdefault(path.casefold(), []).append(path)
        self.assertEqual([group for group in names.values() if len(group) > 1], [])

    def test_existing_repository_must_be_valid(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repos = root / "repos"
            logs = root / "logs"
            repository = repos / "scratch-desktop"
            repository.mkdir(parents=True)
            logs.mkdir()
            (repository / ".git").mkdir()

            environment = os.environ.copy()
            environment.update(
                INSTALL_SCRIPT=str(ADDON_DIR / "scripts/install"),
                jt_brick_tiles_repos=str(repos),
                logs_dir=str(logs),
                node_ready="ready",
                ETROBO_OS="linux",
            )
            command = (
                'set -o pipefail; bash() { echo "mock npm install"; }; '
                'source <(sed -n \'/^install_repository() {$/,/^}$/p\' "$INSTALL_SCRIPT"); '
                'install_repository scratch-desktop example'
            )
            result = subprocess.run(
                ["bash", "-c", command], env=environment, capture_output=True, text=True
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not a valid Git repository", result.stderr)
            self.assertNotIn("mock npm install", result.stdout)

            (repository / ".git").rmdir()
            subprocess.run(["git", "init", "-q", str(repository)], check=True)
            result = subprocess.run(
                ["bash", "-c", command], env=environment, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Using existing repository", result.stdout)
            self.assertIn("mock npm install", result.stdout)

    def test_install_rejects_nvm_load_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = root / "commands"
            commands.mkdir()
            for name, body in (("sudo", "exit 0"), ("dpkg", "echo i386")):
                command = commands / name
                command.write_text(f"#!/usr/bin/env bash\n{body}\n")
                command.chmod(0o755)
            nvm = root / "nvm"
            nvm.mkdir()
            (nvm / "nvm.sh").write_text("return 2\n")
            (root / "jtBrickTiles").mkdir()
            environment = os.environ.copy()
            environment.update(
                ETROBO_ADDON=str(root),
                ETROBO_OS="linux",
                NVM_DIR=str(nvm),
                PATH=f"{commands}{os.pathsep}{environment['PATH']}",
            )
            result = subprocess.run(
                ["bash", str(ADDON_DIR / "scripts/install"), str(root / "repos")],
                env=environment,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Could not load nvm", result.stderr)
            self.assertFalse((root / "repos").exists())

    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_node_script_has_script_parameters(self):
        script = subprocess.check_output(
            ["wslpath", "-w", str(ADDON_DIR / "scripts/setup-windows-node.ps1")],
            text=True,
        ).strip()
        environment = os.environ.copy()
        environment["JTBRICKTILES_TEST_SCRIPT"] = script
        environment["WSLENV"] = ":".join(
            filter(None, [environment.get("WSLENV"), "JTBRICKTILES_TEST_SCRIPT"])
        )
        command = (
            "$tokens = $null; $errors = $null; "
            "$ast = [System.Management.Automation.Language.Parser]::ParseFile("
            "$env:JTBRICKTILES_TEST_SCRIPT, [ref]$tokens, [ref]$errors); "
            "if ($errors.Count -ne 0 -or $null -eq $ast.ParamBlock) { exit 1 }; "
            "$names = @($ast.ParamBlock.Parameters | ForEach-Object { $_.Name.VariablePath.UserPath }); "
            "if ('NodeVersion' -notin $names -or 'SwitchOnly' -notin $names) { exit 1 }"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_start_desktop_requires_etrobo_os(self):
        environment = os.environ.copy()
        environment.pop("ETROBO_OS", None)
        environment["ETROBO_ADDON"] = str(ADDON_DIR.parent)
        result = subprocess.run(
            ["bash", str(ADDON_DIR / "scripts/start"), "desktop"],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("etrobo environment not detected", result.stderr)

    def test_start_desktop_rejects_non_windows_os(self):
        environment = os.environ.copy()
        environment["ETROBO_OS"] = "linux"
        environment["ETROBO_ADDON"] = str(ADDON_DIR.parent)
        result = subprocess.run(
            ["bash", str(ADDON_DIR / "scripts/start"), "desktop"],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("only available on Windows", result.stderr)

    def test_build_desktop_requires_etrobo_os(self):
        environment = os.environ.copy()
        environment.pop("ETROBO_OS", None)
        environment["ETROBO_ADDON"] = str(ADDON_DIR.parent)
        result = subprocess.run(
            ["bash", str(ADDON_DIR / "scripts/build"), "desktop"],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("etrobo environment not detected", result.stderr)

    def test_build_desktop_rejects_non_windows_os(self):
        environment = os.environ.copy()
        environment["ETROBO_OS"] = "linux"
        environment["ETROBO_ADDON"] = str(ADDON_DIR.parent)
        result = subprocess.run(
            ["bash", str(ADDON_DIR / "scripts/build"), "desktop"],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("only available on Windows", result.stderr)




    @unittest.skipUnless(
        shutil.which("powershell.exe") and shutil.which("wslpath"),
        "Windows PowerShell and wslpath are required",
    )
    def test_windows_environment_refresh_preserves_path_and_adds_registered_nvm(self):
        helper = subprocess.check_output(
            ["wslpath", "-w", str(ADDON_DIR / "scripts/windows-environment.ps1")], text=True,
        ).strip()
        environment = os.environ.copy()
        environment["JTS_TEST_HELPER"] = helper
        environment["WSLENV"] = ":".join(filter(None, [environment.get("WSLENV"), "JTS_TEST_HELPER"]))
        command = (
            "$env:Path = 'C:\\jtBrickTiles-test-missing'; "
            "$env:NVM_HOME = ''; $env:NVM_SYMLINK = ''; "
            ". $env:JTS_TEST_HELPER; Update-EnvironmentFromRegistry; "
            "if (($env:Path -split ';') -notcontains 'C:\\jtBrickTiles-test-missing') { exit 1 }; "
            "foreach ($scope in @('Machine', 'User')) { "
            "$path = [Environment]::GetEnvironmentVariable('Path', $scope); "
            "foreach ($entry in ($path -split ';')) { "
            "if ($entry -and ($env:Path -split ';') -notcontains $entry) { exit 1 } } }; "
            "foreach ($name in @('NVM_HOME', 'NVM_SYMLINK')) { "
            "$expected = [Environment]::GetEnvironmentVariable($name, 'User'); "
            "if (-not $expected) { $expected = [Environment]::GetEnvironmentVariable($name, 'Machine') }; "
            "if ($expected -and ([Environment]::GetEnvironmentVariable($name, 'Process') -ne $expected "
            "-or ($env:Path -split ';') -notcontains $expected)) { exit 1 } }; "
            "if ($env:NVM_SYMLINK -and "
            "(Test-Path -LiteralPath (Join-Path $env:NVM_SYMLINK 'npm.cmd') -PathType Leaf) "
            "-and -not (Get-Command 'npm.cmd' -CommandType Application -ErrorAction SilentlyContinue)) "
            "{ exit 1 }"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            env=environment, capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stderr)




    def assert_powershell_script_syntax_valid(self, name):
        script = subprocess.check_output(
            ["wslpath", "-w", str(ADDON_DIR / "scripts" / name)], text=True,
        ).strip()
        environment = os.environ.copy()
        environment["JTBRICKTILES_TEST_SCRIPT"] = script
        environment["WSLENV"] = ":".join(
            filter(None, [environment.get("WSLENV"), "JTBRICKTILES_TEST_SCRIPT"])
        )
        command = (
            "$tokens = $null; $errors = $null; "
            "[void][System.Management.Automation.Language.Parser]::ParseFile("
            "$env:JTBRICKTILES_TEST_SCRIPT, [ref]$tokens, [ref]$errors); "
            "if ($errors.Count -gt 0) { $errors | ForEach-Object { "
            "[Console]::Error.WriteLine($_.ToString()) }; exit 1 }"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            env=environment,
            capture_output=True,
            text=True,
            errors="replace",
        )
        self.assertEqual(result.returncode, 0, f"PowerShell syntax error: {result.stderr}")


if __name__ == "__main__":
    unittest.main()
