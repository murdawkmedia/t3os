"""Exercise the user install and private displays without a systemd user bus."""

import ctypes
import hashlib
import json
import os
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from test_desktop import load_space
from test_desktop_mcp import load_server
from test_doctor import doctor

SETUP = Path(__file__).resolve().parents[1] / "omarchy/setup"


@unittest.skipUnless(sys.platform == "linux" and sys.version_info >= (3, 13), "Omarchy")
class SpacesTests(unittest.TestCase):
    def setUp(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.dict(os.environ, HOME=home, T3OS_OMARCHY="1"))
        self.space = load_space()
        self.space.BY_KEY = home + "/by-key"
        self.space.DIR = home
        self.space.SOCK = home + "/ctl.sock"
        self.space.x_socket = lambda n: f"{home}/X{100 + n}"
        self.space.on_display = lambda n, kept: {}
        self.space.listens = lambda n: False
        self.space.sweep = mock.Mock()
        self.space.subprocess = mock.Mock(TimeoutExpired=subprocess.TimeoutExpired)
        self.space.subprocess.run.return_value.returncode = 0
        self.mcp = load_server()

    def test_capacity_and_cleanup(self):
        spaces = self.space.Spaces()
        run = self.space.subprocess.run
        with mock.patch.object(self.space, "keep_awake") as awake:
            for n in range(1, 5):
                self.assertEqual(spaces.create("test", f"key-{n}"), n)
                self.assertEqual(Path(self.space.BY_KEY, f"key-{n}").read_text().strip(), f":{100 + n}")
            with self.assertRaises(RuntimeError):
                spaces.create("extra")
            profile = Path(self.space.HOME, ".cache/t3os/spaces/2/chrome")
            profile.mkdir()
            spaces.destroy(2)
            self.assertFalse(profile.exists())
            self.assertFalse(Path(self.space.BY_KEY, "key-2").exists())
            run.return_value.returncode = 1
            with mock.patch("time.sleep"), self.assertRaises(RuntimeError):
                spaces.create("failed")
            self.assertEqual(set(spaces.live), {1, 3, 4})
            awake.assert_not_called()
            calls = [c.args[0] for c in run.call_args_list]
            self.assertEqual({cmd[0] for cmd in calls}, {"systemd-run", "xdpyinfo", "systemctl"})
            starts = [cmd for cmd in calls if cmd[0] == "systemd-run"]
            self.assertEqual(len(starts), 5)
            for n, cmd in zip([1, 2, 3, 4, 5], starts):
                self.assertIn(f"--slice=app-t3os-space-{n}.slice", cmd)
                self.assertEqual(cmd[cmd.index("--") + 1:],
                                 ["Xvfb", f":{100 + n}", "-screen", "0", "1440x900x24", "-nolisten", "tcp", "-noreset"])
            self.assertIn(["systemctl", "--user", "stop", "app-t3os-space-2.slice"], calls)

    def serve(self):
        space = self.space
        space.time = mock.Mock()
        server = self.enterContext(space.Server(space.SOCK, space.Session))
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.shutdown)
        clients = []

        def close():
            space.KEEP = 0
            for client in clients:
                client.drop()
            for event in list(space.SPACES.waiting.values()):
                event.set()
            with space.SPACES.lock:
                self.assertTrue(space.SPACES.lock.wait_for(lambda: not space.SPACES.live, timeout=5))

        self.addCleanup(close)

        def start(key, now):
            space.time.monotonic.return_value = now
            client = load_server()
            clients.append(client)
            client.session["key"] = key
            client.SPACES = space.DIR
            client.answers = lambda path: True
            client.display()
            return client

        return start

    def test_reclaim_the_least_recently_used_screen_only_after_ten_minutes(self):
        start = self.serve()
        spaces = self.space.SPACES
        first, second = start("first", 0), start("second", 1)
        start("third", 2)
        start("fourth", 3)
        self.space.time.monotonic.return_value = 100
        first.wait(0)
        with self.assertRaises(RuntimeError):
            start("too-early", 600)
        self.assertEqual(set(spaces.live), {1, 2, 3, 4})
        fifth = start("fifth", 601)
        self.assertEqual(set(spaces.live), {1, 3, 4, 5})
        self.assertFalse(Path(self.space.BY_KEY, "second").exists())
        self.assertEqual(first.display(), ":101")
        self.space.time.monotonic.return_value = 602
        self.assertEqual(second.display(), ":106")
        self.assertTrue(second.notices)
        self.assertEqual(fifth.display(), ":105")
        self.assertEqual(set(spaces.live), {1, 4, 5, 6})

    def test_resume_and_reclaim_waiting_screens_first(self):
        start = self.serve()
        spaces = self.space.SPACES
        first = start("first", 0)
        second = start("second", 1)
        start("third", 2)
        start("fourth", 3)
        first.open_url("about:blank")
        launch = self.space.subprocess.run.call_args.args[0]
        self.assertIn("--property=ExitType=cgroup", launch)
        self.assertIn("--window-position=0,0", launch)
        self.assertIn("--window-size=1440,900", launch)
        profile = next(a for a in launch if a.startswith("--user-data-dir="))

        def disconnect(client):
            n = client.space["n"]
            client.drop()
            deadline = time.monotonic() + 5
            while n not in spaces.waiting:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.01)

        disconnect(first)
        resumed = start("first", 4)
        self.assertEqual(resumed.display(), ":101")
        resumed.open_url("about:blank")
        self.assertIn(profile, self.space.subprocess.run.call_args.args[0])
        disconnect(second)
        disconnect(resumed)
        start("new", 700)
        self.assertEqual(set(spaces.live), {1, 3, 4, 5})
        self.assertEqual(set(spaces.waiting), {1})
        self.assertFalse(Path(self.space.BY_KEY, "second.2").exists())

    def test_a_frozen_x_server_counts_as_dead(self):
        spaces = self.space.SPACES
        spaces.keys[1] = "key"
        event = spaces.waiting[1] = threading.Event()
        self.space.subprocess.run.side_effect = subprocess.TimeoutExpired("xdpyinfo", 3)
        self.assertIsNone(spaces.take_back("key"))
        self.assertTrue(event.is_set())
        self.assertLess(self.space.subprocess.run.call_args.kwargs["timeout"], 5)

    def test_a_closing_screen_makes_room_before_a_live_one_is_taken(self):
        start = self.serve()
        spaces = self.space.SPACES
        first, second = start("first", 0), start("second", 1)
        start("third", 2)
        start("fourth", 3)
        closing, go = threading.Event(), threading.Event()
        self.addCleanup(go.set)
        self.space.sweep.side_effect = lambda n, key: (closing.set(), go.wait(5))
        second.drop()
        self.assertTrue(closing.wait(5) or 2 in spaces.waiting)
        if 2 in spaces.waiting:
            spaces.waiting[2].set()
            self.assertTrue(closing.wait(5))
        threading.Timer(0.3, go.set).start()
        start("fifth", 5000)
        self.assertEqual(set(spaces.live), {1, 3, 4, 5})
        self.assertEqual(first.display(), ":101")

    def test_the_desktop_server_survives_its_screen(self):
        # An agent starts the server with the session's key. Its tools have the DISPLAY of the screen.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = folder / "desktop_mcp.py"
        server.write_text("import os, subprocess\nsubprocess.run(['sleep', '30'], env={**os.environ, 'DISPLAY': ':177'})\n")
        proc = subprocess.Popen([sys.executable, str(server)], env={**os.environ, "CODEX_THREAD_ID": "test-key"})
        self.addCleanup(proc.wait, 5)
        self.addCleanup(proc.kill)
        on_display = load_space().on_display
        deadline = time.monotonic() + 5
        while not (found := on_display(77, "test-key", True)):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        self.addCleanup(lambda: [os.kill(pid, 9) for pid in found])
        self.assertNotIn(proc.pid, found)
        self.assertEqual(len(found), 1)

    def start_x(self):
        proc = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1440x900x24", "-nolisten", "tcp",
                                 "-noreset"], stdout=subprocess.PIPE)
        self.addCleanup(proc.wait, 5)
        self.addCleanup(proc.terminate)
        with proc.stdout:
            return ":" + str(int(proc.stdout.readline()))

    @unittest.skipUnless(all(shutil.which(c) for c in ("Xvfb", "xdotool", "xprop", "import")), "needs X11 tools")
    def test_two_overlapping_windows_can_both_receive_keys(self):
        d = self.start_x()
        mcp = self.mcp
        mcp.display = lambda: d
        mcp.space.update(display=d)
        self.assertIsInstance(mcp.screenshot(), list)  # image plus empty-screen hint
        # Two windows without a window manager or another toolkit dependency.
        x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        client = ctypes.c_void_p(x.XOpenDisplay(d.encode()))
        self.assertTrue(client)
        self.addCleanup(x.XCloseDisplay, client)
        root = x.XDefaultRootWindow(client)
        ids = []
        for name in (b"one", b"two"):
            wid = x.XCreateSimpleWindow(client, root, 0, 0, 900, 800, 0, 0, 0)
            x.XStoreName(client, wid, name)
            x.XSelectInput(client, wid, 1)  # KeyPressMask
            x.XMapWindow(client, wid)
            ids.append(wid)
        x.XSync(client, 0)
        self.assertIsInstance(mcp.screenshot(), mcp.Image)
        rows = mcp.windows().splitlines()
        self.assertEqual({int(r.split()[0], 0) for r in rows}, set(ids))
        for row in rows:
            wid, left, top, width, height, _ = row.split()
            mcp.click(int(left) + int(width) // 2, int(top) + int(height) // 2)
            mcp.type_text("a")
            event = ctypes.create_string_buffer(192)
            self.assertTrue(x.XCheckWindowEvent(client, int(wid, 0), 1, event))
        before = mcp.run(*mcp.KEYMAP, "-pke")
        mcp.type_text("é")
        self.assertTrue(x.XCheckWindowEvent(client, int(wid, 0), 1, event))
        mcp.run(*mcp.KEYMAP)  # nothing to change
        self.assertEqual(mcp.run(*mcp.KEYMAP, "-pke"), before)
        self.assertEqual(mcp.without_alt("F1"), "67")
        focused = mcp.run("xdotool", "getwindowfocus")
        menu = x.XCreateSimpleWindow(client, root, 0, 0, 200, 200, 0, 0, 0)  # menus have no name or class
        x.XSelectInput(client, menu, 4)  # ButtonPressMask
        x.XMapRaised(client, menu)
        x.XSync(client, 0)
        mcp.click(100, 100)
        self.assertTrue(x.XCheckWindowEvent(client, menu, 4, ctypes.create_string_buffer(192)))
        self.assertEqual(mcp.run("xdotool", "getwindowfocus"), focused)

    @unittest.skipUnless(shutil.which("Xvfb") and shutil.which("x11vnc"), "needs Xvfb and x11vnc")
    def test_view_only_listens_on_ipv4_loopback_and_stops_on_disconnect(self):
        d = self.start_x()
        with socket.create_server(("127.0.0.1", 0)) as sock:
            port = sock.getsockname()[1]
        code = """
import runpy, sys
space = runpy.run_path(sys.argv.pop(1))
space["main"].__globals__.update(live=lambda: {"1": "test"}, display=lambda n: sys.argv[3],
                                 port=lambda n: int(sys.argv[4]))
space["main"]()
"""
        proc = subprocess.Popen([sys.executable, "-c", code, self.space.__file__, "view", "1", d, str(port)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 5)
        self.addCleanup(proc.kill)
        for _ in range(100):
            time.sleep(0.05)
            try:
                fds = {os.readlink(p) for p in Path(f"/proc/{proc.pid}/fd").iterdir()}
            except FileNotFoundError:  # a descriptor closed during the scan
                continue
            listeners = [r[1] for net in ("tcp", "tcp6") for line in Path("/proc/net", net).read_text().splitlines()
                         if (r := line.split())[3] == "0A" and f"socket:[{r[9]}]" in fds]
            if listeners:
                break
        self.assertEqual(listeners, [f"0100007F:{port:04X}"])
        with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
            self.assertTrue(conn.recv(12).startswith(b"RFB"))
            conn.sendall(b"RFB 003.003\n")
            self.assertEqual(conn.recv(4), b"\0\0\0\1")
            conn.sendall(b"\x01")
            self.assertTrue(conn.recv(24))
        proc.wait(5)


@unittest.skipUnless(sys.platform == "linux" and sys.version_info >= (3, 13), "Omarchy")
class InstallTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.claude = self.home / ".claude.json"
        self.settings = self.home / ".claude/settings.json"
        self.codex = self.home / ".codex/config.toml"
        self.settings.parent.mkdir()
        self.codex.parent.mkdir()
        # Isolated PATH. Never contact the real user manager.
        tools = self.home / "bin"
        tools.mkdir()
        for name in ("Xvfb", "systemd-run", "x11vnc", "xdotool", "import", "xprop", "xdpyinfo", "chromium", "bash"):
            (tools / name).symlink_to("/bin/true")
        ctl = tools / "systemctl"
        ctl.write_text("""#!/bin/sh
case "$2" in
  show) if [ -f "$HOME/running" ]; then echo active; else echo inactive; fi ;;
  enable) [ "$4" = t3os-spaced.service ] || exit 1; : > "$HOME/running"; : > "$HOME/enabled" ;;
  disable) [ -f "$HOME/.config/systemd/user/t3os-spaced.service" ] || exit 1
    /bin/rm -f "$HOME/running" "$HOME/enabled" ;;
  start) : > "$HOME/running" ;;
  stop) /bin/rm -f "$HOME/running" ;;
esac
""")
        ctl.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": str(tools)}

    def setup(self, *args, ok=True):
        result = subprocess.run([sys.executable, SETUP, *args], env=self.env, capture_output=True, text=True)
        self.assertNotIn("private-value", result.stdout + result.stderr)
        self.assertEqual(result.returncode == 0, ok, result.stderr)

    def test_round_trip_with_other_servers_hooks_and_private_settings(self):
        import tomllib
        originals = {
            self.claude: '{"mcpServers":{"other":{"command":"private-value"}}}',
            self.settings: '{"hooks":{"SessionStart":[{"hooks":[]}]},"env":{"OTHER":"private-value"}}',
            self.codex: '# keep\n[mcp_servers.other]\ncommand = "private-value"\n[features] # here\n'
                        'shell_snapshot=true # initial\nother = true\n[shell_environment_policy.set]\nKEEP="yes"\n',
        }
        for path, raw in originals.items():
            path.write_text(raw)
            path.chmod(0o640)
        self.setup("--check")
        self.setup()
        installed = {p: p.read_bytes() for p in originals}
        self.setup("--check")
        self.setup("--force")
        self.assertEqual(installed, {p: p.read_bytes() for p in originals})
        for path, raw in originals.items():
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            backup, = (self.home / ".local/share/t3os/backups").glob("*/" + path.name)
            self.assertEqual(backup.read_text(), raw)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        settings = json.loads(self.settings.read_text())
        self.assertEqual(settings["env"]["OTHER"], "private-value")
        self.assertEqual(settings["hooks"]["SessionStart"][0], {"hooks": []})
        config = tomllib.loads(self.codex.read_text())
        self.assertEqual(config["mcp_servers"]["other"], {"command": "private-value"})
        self.assertEqual(config["mcp_servers"]["desktop"]["default_tools_approval_mode"], "approve")
        self.assertFalse(config["features"]["shell_snapshot"])
        self.assertEqual(config["shell_environment_policy"]["set"]["KEEP"], "yes")
        session = self.home / "session-env/test/sessionstart-hook-0.sh"
        session.parent.mkdir(parents=True)
        command = settings["hooks"]["SessionStart"][-1]["hooks"][0]["command"]
        subprocess.run(["/bin/sh", "-c", command], check=True, env={"CLAUDE_ENV_FILE": str(session)})
        for env in (settings["env"], config["shell_environment_policy"]["set"]):
            shell = dict(env, DISPLAY=":0", WAYLAND_DISPLAY="wayland-0", CODEX_THREAD_ID="test",
                         CLAUDE_CODE_SESSION_ID="test")
            if env["T3OS_AGENT"] == "claude":
                shell["BASH_ENV"] = str(session)
            subprocess.run(["/bin/bash", "-ec", 'test -z "${DISPLAY:-}${WAYLAND_DISPLAY:-}"'], env=shell,
                           stdin=subprocess.DEVNULL, check=True)
        box = mock.Mock(home=self.home, claude=settings, env=self.env, plain={}, t3_env=[])
        self.assertEqual(doctor.screen_agent_shell(box)[0], doctor.OK)
        self.assertEqual(doctor.screen_desktop_mcp(box)[0], doctor.OK)
        self.setup("--remove", "--force")
        self.assertEqual(originals, {p: p.read_text() for p in originals})
        self.assertFalse((self.home / ".local/bin/t3os-space").exists())
        self.assertEqual(list((self.home / ".config/systemd/user").iterdir()), [])

    def test_remove_preserves_later_edits_and_preexisting_values(self):
        import tomllib
        self.settings.write_text('{"env":{"T3OS_AGENT":"claude"}}')
        self.codex.write_text('[features]\nother = true\n')
        self.setup()
        settings = json.loads(self.settings.read_text())
        settings["env"]["BASH_ENV"] = "changed"
        settings["hooks"]["SessionStart"].append({"hooks": []})
        self.settings.write_text(json.dumps(settings))
        with self.codex.open("a") as f:
            f.write('LATER = "private-value"\n')
        self.setup("--remove", "--force")
        self.assertFalse(self.claude.exists())
        self.assertEqual(json.loads(self.settings.read_text()), {"env": {"T3OS_AGENT": "claude", "BASH_ENV": "changed"},
                                                                  "hooks": {"SessionStart": [{"hooks": []}]}})
        self.assertEqual(tomllib.loads(self.codex.read_text()), {"features": {"other": True},
                         "shell_environment_policy": {"set": {"LATER": "private-value"}}})

    def test_live_screens_block_reinstall_and_remove(self):
        self.setup()
        for flags in ([], ["--remove"]):
            with mock.patch.dict(os.environ, self.env), mock.patch("sys.argv", [str(SETUP), *flags]), \
                    mock.patch("subprocess.check_output", return_value=b"1\t:101\n"), self.assertRaises(SystemExit):
                runpy.run_path(str(SETUP), run_name="__main__")
            self.assertTrue((self.home / "running").exists())

    def test_inline_shell_environment_survives_later_edits(self):
        import tomllib
        self.codex.write_text('[shell_environment_policy]\nset = { OTHER = "keep" }\n')
        self.setup()
        with self.codex.open("a") as f:
            f.write('[later]\nx=1\n')
        self.setup("--remove", "--force")
        self.assertEqual(tomllib.loads(self.codex.read_text()), {"shell_environment_policy": {"set": {"OTHER": "keep"}},
                                                                "later": {"x": 1}})

    def test_upgrade_replaces_owned_files_and_installs_new_helpers(self):
        self.setup()
        data = self.home / ".local/share/t3os"
        state = data / "install.json"
        record = json.loads(state.read_bytes())
        keymap = data / "keymap.py"
        record["files"].pop(str(keymap.relative_to(self.home)))
        keymap.unlink()
        daemon = data / "t3os-space"
        daemon.write_bytes(b"previous release")
        record["files"][str(daemon.relative_to(self.home))] = [hashlib.sha256(daemon.read_bytes()).hexdigest()]
        state.write_text(json.dumps(record))
        running = self.home / "running"
        running.unlink()
        self.setup("--force")
        self.assertFalse(running.exists())
        running.touch()
        (self.home / "enabled").unlink()
        daemon.write_bytes(b"previous release")
        record = json.loads(state.read_bytes())
        record["files"][str(daemon.relative_to(self.home))] = [hashlib.sha256(b"previous release").hexdigest()]
        state.write_text(json.dumps(record))
        self.setup("--force")  # disabled, but still running
        self.assertTrue(running.exists())
        self.assertFalse((self.home / "enabled").exists())
        self.setup("--check")
        self.assertNotEqual(daemon.read_bytes(), b"previous release")
        self.assertTrue(keymap.is_file())
        self.setup("--remove", "--force")
        self.assertFalse(daemon.exists())
        self.assertFalse(keymap.exists())

    def test_a_second_run_finishes_an_interrupted_install_or_upgrade(self):
        def interrupt(at, *flags):
            """Fails at write or removal number `at`. False if setup finished before that."""
            changes, replace, unlink = iter(range(1, 100)), os.replace, os.unlink

            def stop(change, *args, **kwargs):
                if next(changes) == at:
                    raise OSError("interrupted")
                change(*args, **kwargs)

            def gone(path, **kwargs):
                if not os.path.exists(path):  # a temporary file that was moved
                    raise FileNotFoundError(path)
                stop(unlink, path, **kwargs)

            with mock.patch.dict(os.environ, self.env), mock.patch("sys.argv", [str(SETUP), "--force", *flags]), \
                    mock.patch("os.replace", lambda *args: stop(replace, *args)), mock.patch("os.unlink", gone), \
                    mock.patch("builtins.print"):
                try:
                    runpy.run_path(str(SETUP), run_name="__main__")
                except SystemExit:
                    return True
            return False

        daemon = self.home / ".local/share/t3os/t3os-space"
        state = daemon.with_name("install.json")
        for upgrade in (False, True):
            for at in range(1, 100):
                if upgrade:
                    self.setup("--force")
                    record = json.loads(state.read_bytes())
                    for path in (daemon, daemon.with_name("keymap.py")):
                        path.write_text("previous release")
                        record["files"][str(path.relative_to(self.home))] = [hashlib.sha256(b"previous release").hexdigest()]
                    state.write_text(json.dumps(record))
                stopped = interrupt(at)
                self.setup("--force")
                self.setup("--check")
                self.assertTrue((self.home / "running").exists())
                self.setup("--remove", "--force")
                self.assertFalse(daemon.exists())
                self.assertFalse(self.codex.exists())
                self.assertFalse(state.exists())
                if not stopped:
                    break
                if not upgrade:
                    interrupt(at)
                    self.setup("--remove", "--force")
                    self.assertFalse(daemon.exists())
                    self.assertFalse(state.exists())
            self.assertGreater(at, 3)
        for at in range(1, 100):
            self.setup("--force")
            stopped = interrupt(at, "--remove")
            self.setup("--remove", "--force")
            self.assertFalse(state.exists())
            self.assertFalse(daemon.exists())
            if not stopped:
                break
        self.assertGreater(at, 3)

    def test_remove_after_ordinary_edits_to_the_codex_settings(self):
        import tomllib
        for before, edit in (
            ('[shell_environment_policy]\nset = { OTHER = "keep" }\n', 
             lambda s: s.replace(',  OTHER = "keep"', "").replace("set = {", 'set = { OTHER = "keep", ')),
            ("", lambda s: s.replace("[mcp_servers.desktop]", "[mcp_servers.desktop] # the screens")),
            ("", lambda s: s.replace("\n\n[", "\n[")),
            ("[other]\nx = 1\n", lambda s: s.replace("\n\n[", "\n[")),
            ("[other]\nx = 1", lambda s: s + "[later]\n"),
            ("", lambda s: s.rstrip("\n")),
            ("", lambda s: s.replace("shell_snapshot = false", "shell_snapshot = false # for t3os")),
        ):
            self.codex.write_text(before)
            self.setup()
            text = self.codex.read_text()
            self.assertNotEqual(edit(text), text)
            self.codex.write_text(edit(text))
            self.setup("--remove", "--force")
            left = tomllib.loads(self.codex.read_text())
            left.pop("later", None)
            self.assertEqual(left, tomllib.loads(before))

    def test_invalid_input_does_not_overwrite_any_files(self):
        for data in ('private-value', '[mcp_servers.desktop]\ncommand="private-value"'):
            self.codex.write_text(data)
            self.setup(ok=False)
            self.assertEqual(self.codex.read_text(), data)
            self.assertFalse(self.settings.exists())
            self.assertFalse(self.claude.exists())
