import json
import os
import subprocess
from pathlib import Path

from gi.repository import Gio, GLib


IDLE_SECONDS = 15 * 60
GLOBAL_SHORTCUT = "Super+Alt+T"
LOCAL_SHORTCUT = "Ctrl+Shift+T"
SHORTCUT_LABEL = "WorkTracker: Start or pause"


class LineReader:
    def __init__(self, stream, callback):
        self.stream = Gio.DataInputStream.new(stream)
        self.callback = callback
        self.cancellable = Gio.Cancellable()
        self.read()

    def read(self):
        self.stream.read_line_async(GLib.PRIORITY_DEFAULT, self.cancellable, self.on_line)

    def on_line(self, stream, result):
        try:
            line, _ = stream.read_line_finish_utf8(result)
        except GLib.Error:
            return
        if line is not None:
            self.callback(line)
            self.read()

    def close(self):
        self.cancellable.cancel()


class IdleMonitor:
    def __init__(self, program, callback):
        self.process = Gio.Subprocess.new(
            [str(program), str(IDLE_SECONDS * 1000)],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDIN_PIPE,
        )
        self.reader = LineReader(self.process.get_stdout_pipe(), callback)

    def close(self):
        self.reader.close()
        self.process.force_exit()


class DesktopShortcut:
    def __init__(self, app_id, on_change):
        self.app_id = app_id
        self.on_change = on_change
        self.registered = False
        self.connection = None
        self.reader = None
        instance = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if instance and runtime:
            self.register()
            socket_path = Path(runtime) / "hypr" / instance / ".socket2.sock"
            try:
                address = Gio.UnixSocketAddress.new(str(socket_path))
                self.connection = Gio.SocketClient.new().connect(address, None)
            except GLib.Error:
                return
            self.reader = LineReader(self.connection.get_input_stream(), self.on_event)

    def hyprctl(self, *args):
        result = subprocess.run(
            ["hyprctl", *args], capture_output=True, text=True, timeout=1, check=True
        )
        return result.stdout.strip()

    def register(self):
        try:
            binds = json.loads(self.hyprctl("-j", "binds"))
            matches = [
                bind for bind in binds if bind["modmask"] == 72
                and (bind["key"].upper() == "T" or bind["keycode"] == 28)
                and not bind["submap"]
            ]
            self.registered = any(bind.get("description") == SHORTCUT_LABEL for bind in matches)
            if not matches:
                action = f"gapplication action {self.app_id} toggle-timer"
                code = (
                    'worktracker_timer_binding = hl.bind("SUPER + ALT + T", '
                    f'hl.dsp.exec_cmd("{action}"), {{ description = "{SHORTCUT_LABEL}" }})'
                )
                self.registered = self.hyprctl("eval", code) == "ok"
        except (OSError, ValueError, subprocess.SubprocessError):
            self.registered = False
        self.on_change(GLOBAL_SHORTCUT if self.registered else LOCAL_SHORTCUT)

    def on_event(self, line):
        if line.startswith("configreloaded>>"):
            self.register()

    def close(self):
        if self.reader is not None:
            self.reader.close()
        if self.connection is not None:
            try:
                self.connection.close(None)
            except GLib.Error:
                pass
        if self.registered:
            try:
                self.hyprctl(
                    "eval",
                    "if worktracker_timer_binding then worktracker_timer_binding:unbind(); "
                    "worktracker_timer_binding = nil end",
                )
            except (OSError, subprocess.SubprocessError):
                pass
