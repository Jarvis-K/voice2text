#!/usr/bin/env python3
"""
Use the ChatGPT macOS launcher as a global push-to-talk transcription tool.

Flow:
1. Press a global hotkey.
2. Open the ChatGPT launcher overlay.
3. Press the launcher dictation button once.
4. Release the hotkey to press send and finish dictation.
5. Read the launcher text area via Accessibility, copy it to the clipboard,
   then optionally switch back and paste into the previous app.
"""

from __future__ import annotations

import argparse
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import ApplicationServices as AS
    import objc
    from AppKit import (
        NSApplication,
        NSApplicationActivateIgnoringOtherApps,
        NSApplicationActivationPolicyAccessory,
        NSBackingStoreBuffered,
        NSColor,
        NSFloatingWindowLevel,
        NSFont,
        NSFontWeightMedium,
        NSLineBreakByWordWrapping,
        NSScreen,
        NSTextAlignmentCenter,
        NSTextField,
        NSRunningApplication,
        NSView,
        NSWindow,
        NSWindowCollectionBehaviorCanJoinAllSpaces,
        NSWindowCollectionBehaviorFullScreenAuxiliary,
        NSWindowStyleMaskBorderless,
        NSWorkspace,
    )
    from Foundation import NSMakeRect, NSObject, NSTimer
    from pynput import keyboard
    from Quartz import (
        CGEventCreate,
        CGEventCreateMouseEvent,
        CGEventGetLocation,
        CGEventPost,
        CGWindowListCopyWindowInfo,
        kCGEventLeftMouseDown,
        kCGEventLeftMouseUp,
        kCGEventMouseMoved,
        kCGHIDEventTap,
        kCGMouseButtonLeft,
        kCGNullWindowID,
        kCGWindowListOptionOnScreenOnly,
    )
except ImportError:
    print("Missing dependencies. Run ./setup.sh first.")
    sys.exit(1)

__version__ = "0.1.0"

CONFIG_DIR = Path.home() / ".voice2paste"
CONFIG_FILE = CONFIG_DIR / "chatgpt_mac_config.json"
LAST_TRANSCRIPT_FILE = CONFIG_DIR / "last_transcript.txt"
CHATGPT_BUNDLE_ID = "com.openai.chat"
CHAT_WINDOW_TITLE = "ChatGPT"
LAUNCHER_WINDOW_LAYER = 8
DEFAULT_LAUNCHER_SHORTCUT = {
    "carbonKeyCode": 49,
    "carbonModifiers": 2048,
}
CARBON_MODIFIER_MAP = (
    (256, "command down"),
    (512, "shift down"),
    (2048, "option down"),
    (4096, "control down"),
)
SHORTCUT_MODIFIER_LABELS = (
    (256, "Command"),
    (512, "Shift"),
    (2048, "Option"),
    (4096, "Control"),
)
CARBON_KEY_LABELS = {
    36: "Return",
    48: "Tab",
    49: "Space",
    51: "Delete",
    53: "Escape",
}
DEFAULT_KEY = "ctrl_r"
DEFAULT_MODE = "clipboard"
DEFAULT_PRESET = "plain"
DEFAULT_APP_AWARE_ROUTING = False
DEFAULT_STATUS_FEEDBACK_MODE = "both"
LAUNCHER_WINDOW_ID = "ChatGPTLauncherPanel"
SEND_BUTTON_ID = "MessageInputPrimaryButtonContainerPart.PrimaryButton"
DICTATION_BUTTON_KEYWORDS = (
    "dictation",
    "dictate",
    "microphone",
    "mic",
    "speech",
    "听写",
)
DICTATION_BUTTON_EXCLUDE_KEYWORDS = (
    "record meeting",
    "meeting",
    "录制会议",
)
SEND_BUTTON_KEYWORDS = ("send", "发送")

KEY_MAP = {
    "alt_r": keyboard.Key.alt_r,
    "alt_l": keyboard.Key.alt_l,
    "cmd_r": keyboard.Key.cmd_r,
    "ctrl_r": keyboard.Key.ctrl_r,
    "f18": keyboard.KeyCode.from_vk(0x4F),
    "f19": keyboard.KeyCode.from_vk(0x50),
    "f20": keyboard.KeyCode.from_vk(0x5A),
}

KEY_LABELS = {
    "alt_r": "Right Option (⌥)",
    "alt_l": "Left Option (⌥)",
    "cmd_r": "Right Command (⌘)",
    "ctrl_r": "Right Control (⌃)",
    "f18": "F18",
    "f19": "F19",
    "f20": "F20",
}

MODE_LABELS = {
    "clipboard": "Copy transcript to clipboard",
    "paste": "Copy transcript and paste into the previous app",
}

PRESET_LABELS = {
    "plain": "Plain transcript",
    "prompt": "Task prompt",
    "code-edit": "Code edit request",
    "bug-report": "Bug report",
    "terminal-command": "Terminal command request",
}

PRESET_HINTS = {
    "plain": "Keep the transcript unchanged.",
    "prompt": "Wrap the transcript as a send-ready task.",
    "code-edit": "Turn the transcript into a code change request.",
    "bug-report": "Turn the transcript into a debugging request.",
    "terminal-command": "Turn the transcript into a shell-command request.",
}

STATUS_FEEDBACK_LABELS = {
    "terminal": "Terminal only",
    "hud": "HUD only",
    "both": "Terminal + HUD",
}

HUD_STATE_COLORS = {
    "ROUTING": (0.55, 0.72, 0.98),
    "LISTENING": (0.35, 0.84, 0.58),
    "TRANSCRIBING": (0.96, 0.77, 0.33),
    "COPIED": (0.50, 0.78, 0.98),
    "PASTED": (0.49, 0.86, 0.71),
    "EMPTY": (0.95, 0.65, 0.30),
    "ERROR": (0.96, 0.43, 0.43),
}

BUILT_IN_APP_DEFAULTS = {
    "com.microsoft.VSCode": {
        "profile_name": "VS Code",
        "output_mode": "paste",
        "vibe_preset": "code-edit",
        "restore_previous_app": True,
    },
    "com.anthropic.claudefordesktop": {
        "profile_name": "Claude",
        "output_mode": "paste",
        "vibe_preset": "prompt",
        "restore_previous_app": True,
    },
    "com.apple.Terminal": {
        "profile_name": "Terminal",
        "output_mode": "clipboard",
        "vibe_preset": "terminal-command",
        "restore_previous_app": True,
    },
    "com.googlecode.iterm2": {
        "profile_name": "iTerm",
        "output_mode": "clipboard",
        "vibe_preset": "terminal-command",
        "restore_previous_app": True,
    },
}


class ChatGPTAutomationError(RuntimeError):
    pass


def load_config() -> dict:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    return {}


def save_config(config: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, indent=2, ensure_ascii=False))
    CONFIG_FILE.chmod(0o600)


def save_last_transcript(text: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    LAST_TRANSCRIPT_FILE.write_text(text, encoding="utf-8")
    LAST_TRANSCRIPT_FILE.chmod(0o600)


def safe_input(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        sys.exit(0)


def prompt_yes_no(prompt: str, default: bool = True) -> bool:
    suffix = "Y/n" if default else "y/N"
    while True:
        answer = safe_input(f"{prompt} [{suffix}]: ").casefold()
        if not answer:
            return default
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no"}:
            return False
        print("Please answer yes or no.")


def get_attr(element, attribute):
    try:
        error, value = AS.AXUIElementCopyAttributeValue(element, attribute, None)
    except Exception:
        return None
    return value if error == 0 else None


def perform_action(element, action: str) -> None:
    try:
        error = AS.AXUIElementPerformAction(element, action)
    except Exception as exc:
        raise ChatGPTAutomationError(f"Accessibility action {action!r} failed: {exc}") from exc
    if error != 0:
        raise ChatGPTAutomationError(f"Accessibility action {action!r} failed with error code {error}.")


def ax_point(element):
    value = get_attr(element, AS.kAXPositionAttribute)
    if value is None:
        return None
    ok, point = AS.AXValueGetValue(value, AS.kAXValueCGPointType, None)
    if not ok:
        return None
    return float(point.x), float(point.y)


def ax_size(element):
    value = get_attr(element, AS.kAXSizeAttribute)
    if value is None:
        return None
    ok, size = AS.AXValueGetValue(value, AS.kAXValueCGSizeType, None)
    if not ok:
        return None
    return float(size.width), float(size.height)


def normalized_text(value) -> str:
    if value is None:
        return ""
    return str(value).strip().casefold()


def click_element_center(element) -> None:
    point = ax_point(element)
    size = ax_size(element)
    if point is None or size is None:
        perform_action(element, AS.kAXPressAction)
        return

    current_event = CGEventCreate(None)
    current_location = CGEventGetLocation(current_event) if current_event is not None else None
    center = (point[0] + size[0] / 2, point[1] + size[1] / 2)

    mouse_down = CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, center, kCGMouseButtonLeft)
    mouse_up = CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, center, kCGMouseButtonLeft)
    CGEventPost(kCGHIDEventTap, mouse_down)
    time.sleep(0.01)
    CGEventPost(kCGHIDEventTap, mouse_up)

    if current_location is not None:
        restore_move = CGEventCreateMouseEvent(
            None,
            kCGEventMouseMoved,
            (current_location.x, current_location.y),
            kCGMouseButtonLeft,
        )
        CGEventPost(kCGHIDEventTap, restore_move)


def walk_ui(root, limit: int = 1200):
    queue = [root]
    seen = set()
    visited = 0
    while queue and visited < limit:
        node = queue.pop(0)
        key = repr(node)
        if key in seen:
            continue
        seen.add(key)
        visited += 1
        yield node
        children = get_attr(node, AS.kAXChildrenAttribute) or []
        queue.extend(children)


def copy_to_clipboard(text: str) -> None:
    process = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
    process.communicate(text.encode("utf-8"))


def notify(title: str, message: str) -> None:
    escaped_title = title.replace('"', '\\"')
    escaped_message = message.replace('"', '\\"')
    script = f'display notification "{escaped_message}" with title "{escaped_title}"'
    subprocess.run(["osascript", "-e", script], capture_output=True)


def current_frontmost_application() -> tuple[str | None, str | None]:
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None, None
    bundle_id = app.bundleIdentifier()
    name = app.localizedName() or bundle_id
    return bundle_id, str(name) if name else bundle_id


def bundle_display_name(bundle_id: str | None) -> str | None:
    if not bundle_id:
        return None
    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id)
    if apps:
        name = apps[0].localizedName()
        if name:
            return str(name)
    return bundle_id


def find_application_path(bundle_id: str) -> str | None:
    result = subprocess.run(
        ["mdfind", f"kMDItemCFBundleIdentifier == '{bundle_id}'"],
        capture_output=True,
        text=True,
        check=False,
    )
    for line in result.stdout.splitlines():
        candidate = line.strip()
        if candidate.endswith(".app"):
            return candidate
    return None


def format_launcher_shortcut(shortcut: dict) -> str:
    key_code = int(shortcut.get("carbonKeyCode", DEFAULT_LAUNCHER_SHORTCUT["carbonKeyCode"]))
    modifier_mask = int(shortcut.get("carbonModifiers", DEFAULT_LAUNCHER_SHORTCUT["carbonModifiers"]))
    labels = [label for bit, label in SHORTCUT_MODIFIER_LABELS if modifier_mask & bit]
    labels.append(CARBON_KEY_LABELS.get(key_code, f"KeyCode {key_code}"))
    return " + ".join(labels)


def print_status(state: str, message: str) -> None:
    print(f"[{state}] {message}", flush=True)


def print_doctor_check(status: str, title: str, detail: str | None = None) -> None:
    print(f"[{status}] {title}")
    if detail:
        print(f"      {detail}")


def compact_text(text: str) -> str:
    return " ".join(text.split())


def format_preset_output(preset_name: str, text: str) -> str:
    if preset_name == "plain":
        return text

    request = compact_text(text)
    templates = {
        "prompt": (
            "Task:\n"
            f"{request}\n\n"
            "Please respond with the most direct useful result."
        ),
        "code-edit": (
            "Code edit request\n"
            f"Task:\n{request}\n\n"
            "Please:\n"
            "- make the smallest reasonable change\n"
            "- preserve existing behavior unless the request says otherwise\n"
            "- include tests or validation notes if they matter"
        ),
        "bug-report": (
            "Bug report\n"
            f"Issue:\n{request}\n\n"
            "Please include:\n"
            "- likely root cause\n"
            "- minimal fix\n"
            "- how to verify the fix"
        ),
        "terminal-command": (
            "Terminal command request\n"
            f"Goal:\n{request}\n\n"
            "Please provide:\n"
            "- the exact command\n"
            "- a short explanation\n"
            "- a safer alternative if the command could be destructive"
        ),
    }
    return templates.get(preset_name, text)


def normalize_app_default(override: object) -> dict | None:
    if not isinstance(override, dict):
        return None

    normalized = {}
    profile_name = override.get("profile_name") or override.get("label")
    if isinstance(profile_name, str) and profile_name.strip():
        normalized["profile_name"] = profile_name.strip()

    output_mode = override.get("output_mode") or override.get("mode")
    if output_mode in MODE_LABELS:
        normalized["output_mode"] = output_mode

    vibe_preset = override.get("vibe_preset") or override.get("preset")
    if vibe_preset in PRESET_LABELS:
        normalized["vibe_preset"] = vibe_preset

    restore_previous_app = override.get("restore_previous_app")
    if isinstance(restore_previous_app, bool):
        normalized["restore_previous_app"] = restore_previous_app

    return normalized or None


def load_user_app_defaults(config: dict) -> dict[str, dict]:
    raw_defaults = config.get("app_defaults", {})
    if not isinstance(raw_defaults, dict):
        return {}

    normalized = {}
    for bundle_id, override in raw_defaults.items():
        if not isinstance(bundle_id, str) or not bundle_id.strip():
            continue
        candidate = normalize_app_default(override)
        if candidate:
            normalized[bundle_id.strip()] = candidate
    return normalized


def resolve_effective_route(
    *,
    bundle_id: str | None,
    app_name: str | None,
    base_output_mode: str,
    base_vibe_preset: str,
    base_restore_previous_app: bool,
    app_aware_routing: bool,
    user_app_defaults: dict[str, dict],
    lock_output_mode: bool = False,
    lock_vibe_preset: bool = False,
) -> dict:
    effective = {
        "bundle_id": bundle_id,
        "app_name": app_name or bundle_display_name(bundle_id) or bundle_id or "Current app",
        "output_mode": base_output_mode,
        "vibe_preset": base_vibe_preset,
        "restore_previous_app": base_restore_previous_app,
        "app_aware_routing": app_aware_routing,
        "profile_name": None,
        "profile_source": "base",
    }

    if not app_aware_routing or not bundle_id:
        return effective

    override = user_app_defaults.get(bundle_id)
    profile_source = "custom"
    if override is None:
        override = BUILT_IN_APP_DEFAULTS.get(bundle_id)
        profile_source = "built-in"

    if not override:
        return effective

    if not lock_output_mode and override.get("output_mode") in MODE_LABELS:
        effective["output_mode"] = override["output_mode"]
    if not lock_vibe_preset and override.get("vibe_preset") in PRESET_LABELS:
        effective["vibe_preset"] = override["vibe_preset"]

    restore_previous_app = override.get("restore_previous_app")
    if isinstance(restore_previous_app, bool):
        effective["restore_previous_app"] = restore_previous_app

    effective["profile_name"] = override.get("profile_name") or effective["app_name"]
    effective["profile_source"] = profile_source
    return effective


def format_route_summary(route: dict) -> str:
    base = (
        f"{route['app_name']} -> mode={route['output_mode']}, "
        f"preset={route['vibe_preset']}, "
        f"restore={'on' if route['restore_previous_app'] else 'off'}"
    )
    if not route["app_aware_routing"]:
        return f"{base} (app-aware off)"
    if route["profile_name"]:
        return f"{base} ({route['profile_source']} profile: {route['profile_name']})"
    return f"{base} (no app-specific match)"


def hud_ttl_for_state(state: str) -> float | None:
    if state in {"LISTENING", "TRANSCRIBING"}:
        return None
    if state == "ROUTING":
        return 1.0
    return 1.8


class HUDStatusClient:
    def __init__(self, enabled: bool):
        self.enabled = enabled
        self.process = None

    def start(self) -> None:
        if not self.enabled or self.process is not None:
            return

        try:
            self.process = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "--hud-helper"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
        except Exception:
            self.process = None

    def show(self, state: str, message: str, ttl: float | None = None) -> bool:
        if not self.enabled:
            return False
        self.start()
        if self.process is None or self.process.stdin is None:
            return False

        payload = {
            "action": "show",
            "state": state,
            "message": message,
            "ttl": hud_ttl_for_state(state) if ttl is None else ttl,
        }
        try:
            self.process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
            return True
        except Exception:
            self.close()
            return False

    def close(self) -> None:
        if self.process is None:
            return
        try:
            if self.process.stdin is not None:
                self.process.stdin.write(json.dumps({"action": "stop"}) + "\n")
                self.process.stdin.flush()
                self.process.stdin.close()
        except Exception:
            pass
        try:
            self.process.terminate()
            self.process.wait(timeout=0.5)
        except Exception:
            pass
        self.process = None


class Voice2PasteHUDController(NSObject):
    def init(self):
        self = objc.super(Voice2PasteHUDController, self).init()
        if self is None:
            return None

        self.command_queue = queue.Queue()
        self.hide_deadline = None
        self.should_stop = False
        self.window = None
        self.state_label = None
        self.message_label = None
        self.dot_view = None
        self._build_window()
        threading.Thread(target=self._read_stdin, daemon=True).start()
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.1,
            self,
            "tick:",
            None,
            True,
        )
        return self

    @objc.python_method
    def _build_window(self) -> None:
        screen = NSScreen.mainScreen()
        if screen is None:
            return
        visible_frame = screen.visibleFrame()
        width = 360.0
        height = 108.0
        margin = 24.0
        x = visible_frame.origin.x + visible_frame.size.width - width - margin
        y = visible_frame.origin.y + visible_frame.size.height - height - margin
        frame = NSMakeRect(x, y, width, height)

        window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame,
            NSWindowStyleMaskBorderless,
            NSBackingStoreBuffered,
            False,
        )
        window.setReleasedWhenClosed_(False)
        window.setOpaque_(False)
        window.setBackgroundColor_(NSColor.colorWithCalibratedWhite_alpha_(0.08, 0.88))
        window.setHasShadow_(True)
        window.setLevel_(NSFloatingWindowLevel)
        window.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary
        )
        window.setIgnoresMouseEvents_(True)

        content_view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, width, height))
        content_view.setWantsLayer_(True)
        layer = content_view.layer()
        if layer is not None:
            layer.setCornerRadius_(18.0)
            layer.setBackgroundColor_(NSColor.colorWithCalibratedWhite_alpha_(0.08, 0.88).CGColor())
            layer.setBorderWidth_(1.0)
            layer.setBorderColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.09).CGColor())
        window.setContentView_(content_view)

        dot_view = NSView.alloc().initWithFrame_(NSMakeRect(22, 70, 12, 12))
        dot_view.setWantsLayer_(True)
        dot_layer = dot_view.layer()
        if dot_layer is not None:
            dot_layer.setCornerRadius_(6.0)
            dot_layer.setBackgroundColor_(NSColor.colorWithCalibratedRed_green_blue_alpha_(0.55, 0.72, 0.98, 1.0).CGColor())
        content_view.addSubview_(dot_view)

        state_label = NSTextField.alloc().initWithFrame_(NSMakeRect(42, 64, width - 60, 24))
        state_label.setEditable_(False)
        state_label.setBordered_(False)
        state_label.setDrawsBackground_(False)
        state_label.setFont_(NSFont.systemFontOfSize_weight_(13.0, NSFontWeightMedium))
        state_label.setTextColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.95))
        state_label.setStringValue_("voice2paste")
        content_view.addSubview_(state_label)

        message_label = NSTextField.alloc().initWithFrame_(NSMakeRect(20, 18, width - 40, 42))
        message_label.setEditable_(False)
        message_label.setBordered_(False)
        message_label.setDrawsBackground_(False)
        message_label.setAlignment_(NSTextAlignmentCenter)
        message_label.setFont_(NSFont.systemFontOfSize_(15.0))
        message_label.setTextColor_(NSColor.colorWithCalibratedWhite_alpha_(1.0, 0.92))
        message_label.setLineBreakMode_(NSLineBreakByWordWrapping)
        message_label.setUsesSingleLineMode_(False)
        message_label.setStringValue_("voice2paste is ready")
        content_view.addSubview_(message_label)

        self.window = window
        self.state_label = state_label
        self.message_label = message_label
        self.dot_view = dot_view

    @objc.python_method
    def _read_stdin(self) -> None:
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                self.command_queue.put(json.loads(raw))
            except json.JSONDecodeError:
                continue
        self.command_queue.put({"action": "stop"})

    @objc.python_method
    def _set_dot_color(self, state: str) -> None:
        if self.dot_view is None or self.dot_view.layer() is None:
            return
        red, green, blue = HUD_STATE_COLORS.get(state, (0.55, 0.72, 0.98))
        self.dot_view.layer().setBackgroundColor_(
            NSColor.colorWithCalibratedRed_green_blue_alpha_(red, green, blue, 1.0).CGColor()
        )

    @objc.python_method
    def _show(self, state: str, message: str, ttl: float | None) -> None:
        if self.window is None:
            return
        self._set_dot_color(state)
        self.state_label.setStringValue_(f"voice2paste • {state}")
        self.message_label.setStringValue_(message)
        self.window.orderFrontRegardless()
        self.window.setAlphaValue_(1.0)
        self.hide_deadline = None if ttl is None else time.time() + float(ttl)

    @objc.python_method
    def _hide(self) -> None:
        if self.window is not None:
            self.window.orderOut_(None)
        self.hide_deadline = None

    def tick_(self, _timer) -> None:
        while True:
            try:
                command = self.command_queue.get_nowait()
            except queue.Empty:
                break

            action = command.get("action")
            if action == "show":
                self._show(
                    str(command.get("state", "STATUS")),
                    str(command.get("message", "")),
                    command.get("ttl"),
                )
            elif action == "hide":
                self._hide()
            elif action == "stop":
                self.should_stop = True

        if self.hide_deadline is not None and time.time() >= self.hide_deadline:
            self._hide()

        if self.should_stop:
            self._hide()
            NSApplication.sharedApplication().terminate_(None)


def run_status_hud_helper() -> None:
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    Voice2PasteHUDController.alloc().init()
    app.run()


def activate_bundle(bundle_id: str) -> bool:
    for app in NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id):
        app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        return True
    return False


def keystroke(modifiers: list[keyboard.Key], key: str) -> None:
    controller = keyboard.Controller()
    for modifier in modifiers:
        controller.press(modifier)
    controller.press(key)
    controller.release(key)
    for modifier in reversed(modifiers):
        controller.release(modifier)


def run_osascript(script: str) -> str:
    result = subprocess.run(
        ["osascript"],
        input=script,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        raise ChatGPTAutomationError(stderr or stdout or "AppleScript failed.")
    return result.stdout.strip()


def select_key(config: dict) -> str:
    keys = list(KEY_MAP.keys())
    current_key = config.get("ptt_key", DEFAULT_KEY)

    print("\nPush-to-talk key")
    for idx, key_name in enumerate(keys, start=1):
        suffix = " (current)" if key_name == current_key else ""
        print(f"  {idx}) {KEY_LABELS[key_name]}{suffix}")

    while True:
        answer = safe_input(f"Select key [1-{len(keys)}] (Enter = keep current): ")
        if not answer:
            return current_key
        try:
            choice = int(answer) - 1
        except ValueError:
            choice = -1
        if 0 <= choice < len(keys):
            return keys[choice]
        print("Please enter a valid number.")


def select_mode(config: dict) -> str:
    modes = list(MODE_LABELS.keys())
    current_mode = config.get("output_mode", DEFAULT_MODE)

    print("\nOutput mode")
    for idx, mode in enumerate(modes, start=1):
        suffix = " (current)" if mode == current_mode else ""
        print(f"  {idx}) {MODE_LABELS[mode]}{suffix}")

    while True:
        answer = safe_input(f"Select mode [1-{len(modes)}] (Enter = keep current): ")
        if not answer:
            return current_mode
        try:
            choice = int(answer) - 1
        except ValueError:
            choice = -1
        if 0 <= choice < len(modes):
            return modes[choice]
        print("Please enter a valid number.")


def select_status_feedback_mode(config: dict) -> str:
    modes = list(STATUS_FEEDBACK_LABELS.keys())
    current_mode = config.get("status_feedback_mode", DEFAULT_STATUS_FEEDBACK_MODE)

    print("\nStatus feedback")
    for idx, mode_name in enumerate(modes, start=1):
        suffix = " (current)" if mode_name == current_mode else ""
        print(f"  {idx}) {STATUS_FEEDBACK_LABELS[mode_name]}{suffix}")

    while True:
        answer = safe_input(f"Select status feedback [1-{len(modes)}] (Enter = keep current): ")
        if not answer:
            return current_mode
        try:
            choice = int(answer) - 1
        except ValueError:
            choice = -1
        if 0 <= choice < len(modes):
            return modes[choice]
        print("Please enter a valid number.")


def select_preset(config: dict) -> str:
    presets = list(PRESET_LABELS.keys())
    current_preset = config.get("vibe_preset", DEFAULT_PRESET)

    print("\nVibe coding preset")
    for idx, preset_name in enumerate(presets, start=1):
        suffix = " (current)" if preset_name == current_preset else ""
        print(f"  {idx}) {PRESET_LABELS[preset_name]}{suffix}")
        print(f"     {PRESET_HINTS[preset_name]}")

    while True:
        answer = safe_input(f"Select preset [1-{len(presets)}] (Enter = keep current): ")
        if not answer:
            return current_preset
        try:
            choice = int(answer) - 1
        except ValueError:
            choice = -1
        if 0 <= choice < len(presets):
            return presets[choice]
        print("Please enter a valid number.")


def select_app_aware_routing(config: dict) -> bool:
    current_value = bool(config.get("app_aware_routing", True))
    print("\nApp-aware routing")
    print("When enabled, voice2paste can switch mode and preset based on the frontmost app.")
    print("Built-in profiles currently cover VS Code, Claude, Terminal, and iTerm.")
    return prompt_yes_no("Enable app-aware routing?", default=current_value)


def select_restore_previous_app(config: dict) -> bool:
    current_value = bool(config.get("restore_previous_app", True))
    print("\nReturn to previous app after dictation")
    print("This matters most when output mode is paste.")
    if current_value:
        print("Current: ON")
    else:
        print("Current: OFF")
    return prompt_yes_no("Restore the previously focused app before finishing output?", default=current_value)


def setup_config(force: bool = False) -> dict:
    config = load_config()
    if config and not force:
        return config

    print("ChatGPT Mac dictation setup")
    print("===========================")
    print("This mode uses ChatGPT for macOS itself, not the OpenAI API.")

    config["ptt_key"] = select_key(config)
    config["output_mode"] = select_mode(config)
    config["status_feedback_mode"] = select_status_feedback_mode(config)
    config["vibe_preset"] = select_preset(config)
    config["app_aware_routing"] = select_app_aware_routing(config)
    config["restore_previous_app"] = select_restore_previous_app(config)
    config["stabilize_seconds"] = 1.2
    config["transcript_timeout_seconds"] = 20.0
    config["open_new_chat_before_dictation"] = False

    save_config(config)
    print(f"\nSaved to {CONFIG_FILE}")
    print("Tip: run ./run.sh --doctor once permissions are granted.")
    return config


class ChatGPTMacController:
    def __init__(self, open_new_chat: bool = False):
        self.open_new_chat = open_new_chat
        self.launcher_shortcut = self.load_launcher_shortcut()

    def wait_until(self, fn, timeout: float = 3.0, interval: float = 0.1):
        deadline = time.time() + timeout
        last_error = None
        while time.time() < deadline:
            try:
                value = fn()
                if value is not None and value is not False:
                    return value
            except Exception as exc:
                last_error = exc
            time.sleep(interval)
        if last_error is not None:
            raise last_error
        return None

    def accessibility_trusted(self, prompt: bool = False) -> bool:
        if prompt:
            options = {"AXTrustedCheckOptionPrompt": True}
            return bool(AS.AXIsProcessTrustedWithOptions(options))
        return bool(AS.AXIsProcessTrusted())

    def ensure_trusted(self) -> None:
        if self.accessibility_trusted():
            return
        self.accessibility_trusted(prompt=True)
        raise ChatGPTAutomationError(
            "Accessibility permission is required. Allow your terminal or Python app in System Settings -> Privacy & Security -> Accessibility."
        )

    def pid(self) -> int:
        apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_(CHATGPT_BUNDLE_ID)
        if apps:
            return int(apps[0].processIdentifier())
        try:
            output = subprocess.check_output(["pgrep", "-x", "ChatGPT"]).decode().strip().splitlines()
        except subprocess.CalledProcessError:
            output = []
        if not output:
            raise ChatGPTAutomationError("ChatGPT is not running.")
        return int(output[0])

    def app_element(self):
        return AS.AXUIElementCreateApplication(self.pid())

    def is_running(self) -> bool:
        return bool(NSRunningApplication.runningApplicationsWithBundleIdentifier_(CHATGPT_BUNDLE_ID))

    def ensure_running_in_background(self, delay: float = 0.4) -> None:
        if self.is_running():
            time.sleep(delay)
            return

        subprocess.run(["open", "-g", "-j", "-a", "ChatGPT"], check=False)
        if not self.wait_until(self.is_running, timeout=10.0, interval=0.1):
            raise ChatGPTAutomationError("Unable to launch ChatGPT in the background.")
        time.sleep(delay)

    def main_window(self):
        app = self.app_element()
        window = get_attr(app, AS.kAXMainWindowAttribute)
        if window is not None:
            return window
        windows = get_attr(app, AS.kAXWindowsAttribute) or []
        if windows:
            return windows[0]
        return None

    def ensure_chat_window(self, create_new_chat: bool = False, activate_app: bool = False):
        if activate_app:
            if not activate_bundle(CHATGPT_BUNDLE_ID):
                subprocess.run(["open", "-a", "ChatGPT"], check=False)
                time.sleep(0.4)
                activate_bundle(CHATGPT_BUNDLE_ID)
            time.sleep(0.4)
        window = self.wait_until(self.main_window)
        if window is None:
            raise ChatGPTAutomationError("Unable to find a ChatGPT window.")
        title = get_attr(window, AS.kAXTitleAttribute)
        if title == CHAT_WINDOW_TITLE and not create_new_chat:
            return window

        keystroke([keyboard.Key.cmd], "n")
        time.sleep(0.6)
        window = self.wait_until(self.main_window)
        if window is None:
            raise ChatGPTAutomationError("Unable to find a ChatGPT window after Cmd+N.")
        title = get_attr(window, AS.kAXTitleAttribute)
        if title != CHAT_WINDOW_TITLE:
            raise ChatGPTAutomationError(f"Expected the ChatGPT chat window, found {title!r}.")
        return window

    def load_launcher_shortcut(self) -> dict:
        try:
            raw = subprocess.check_output(
                ["defaults", "read", CHATGPT_BUNDLE_ID, "KeyboardShortcuts_toggleLauncher"],
                text=True,
            ).strip()
            shortcut = json.loads(raw)
            if "carbonKeyCode" in shortcut and "carbonModifiers" in shortcut:
                return shortcut
        except (subprocess.CalledProcessError, json.JSONDecodeError):
            pass
        return dict(DEFAULT_LAUNCHER_SHORTCUT)

    def launcher_window(self):
        app = self.app_element()
        windows = get_attr(app, AS.kAXWindowsAttribute) or []
        fallback = None
        for window in windows:
            ident = get_attr(window, AS.kAXIdentifierAttribute)
            subrole = get_attr(window, AS.kAXSubroleAttribute)
            if ident == LAUNCHER_WINDOW_ID:
                return window
            if subrole == "AXSystemDialog" and fallback is None:
                fallback = window
        return fallback

    def window_has_dictation_surface(self, window) -> bool:
        has_send_button = False
        has_text_area = False
        for node in walk_ui(window, limit=300):
            role = get_attr(node, AS.kAXRoleAttribute)
            if role == "AXTextArea":
                has_text_area = True
            elif role == "AXButton":
                ident = get_attr(node, AS.kAXIdentifierAttribute)
                text = self.element_search_text(node)
                if ident == SEND_BUTTON_ID or any(keyword in text for keyword in SEND_BUTTON_KEYWORDS):
                    has_send_button = True
            if has_send_button and has_text_area:
                return True
        return False

    def dictation_surface_window(self):
        window = self.launcher_window()
        if window is not None:
            return window

        app = self.app_element()
        windows = get_attr(app, AS.kAXWindowsAttribute) or []
        for window in windows:
            if self.window_has_dictation_surface(window):
                return window
        return None

    def launcher_visible(self) -> bool:
        if self.launcher_window() is not None:
            return True
        for window in CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID):
            if window.get("kCGWindowOwnerName") != "ChatGPT":
                continue
            if int(window.get("kCGWindowLayer", -1)) != LAUNCHER_WINDOW_LAYER:
                continue
            return True
        return False

    def send_launcher_shortcut(self) -> None:
        key_code = int(self.launcher_shortcut.get("carbonKeyCode", DEFAULT_LAUNCHER_SHORTCUT["carbonKeyCode"]))
        modifier_mask = int(
            self.launcher_shortcut.get("carbonModifiers", DEFAULT_LAUNCHER_SHORTCUT["carbonModifiers"])
        )
        modifiers = [token for bit, token in CARBON_MODIFIER_MAP if modifier_mask & bit]
        using_clause = f" using {{{', '.join(modifiers)}}}" if modifiers else ""
        run_osascript(f'tell application "System Events" to key code {key_code}{using_clause}')

    def ensure_launcher_open(self) -> None:
        if self.launcher_visible():
            return

        self.ensure_running_in_background(delay=0.6)

        for _ in range(2):
            self.send_launcher_shortcut()
            if self.wait_until(self.launcher_visible, timeout=2.5, interval=0.1):
                return
            time.sleep(0.2)

        raise ChatGPTAutomationError("Unable to open the ChatGPT launcher with the configured shortcut.")

    def dismiss_launcher_if_visible(self) -> None:
        if not self.launcher_visible():
            return
        self.send_launcher_shortcut()
        self.wait_until(lambda: not self.launcher_visible(), timeout=1.0, interval=0.05)

    def require_launcher_window(self):
        window = self.wait_until(self.dictation_surface_window, timeout=2.0, interval=0.05)
        if window is None:
            raise ChatGPTAutomationError("ChatGPT dictation surface is not visible.")
        return window

    def launcher_text_area(self):
        window = self.require_launcher_window()
        for node in walk_ui(window):
            if get_attr(node, AS.kAXRoleAttribute) == "AXTextArea":
                return node
        return None

    def require_launcher_text_area(self):
        text_area = self.wait_until(self.launcher_text_area, timeout=1.5, interval=0.05)
        if text_area is not None:
            return text_area
        raise ChatGPTAutomationError("Unable to find the ChatGPT launcher text area.")

    def current_surface_text(self) -> str | None:
        text_area = self.launcher_text_area()
        if text_area is None:
            return None
        value = get_attr(text_area, AS.kAXValueAttribute)
        return "" if value is None else str(value)

    def launcher_buttons(self):
        window = self.require_launcher_window()
        return [node for node in walk_ui(window) if get_attr(node, AS.kAXRoleAttribute) == "AXButton"]

    def element_search_text(self, element) -> str:
        parts = (
            get_attr(element, AS.kAXTitleAttribute),
            get_attr(element, AS.kAXDescriptionAttribute),
            get_attr(element, AS.kAXValueAttribute),
            get_attr(element, AS.kAXIdentifierAttribute),
        )
        return " ".join(part for part in (normalized_text(value) for value in parts) if part)

    def send_button(self, buttons=None):
        buttons = buttons or self.launcher_buttons()
        for button in buttons:
            if get_attr(button, AS.kAXIdentifierAttribute) == SEND_BUTTON_ID:
                return button
        for button in buttons:
            if any(keyword in self.element_search_text(button) for keyword in SEND_BUTTON_KEYWORDS):
                return button
        raise ChatGPTAutomationError("Unable to find the ChatGPT launcher send button.")

    def dictation_button(self):
        buttons = self.launcher_buttons()
        for button in buttons:
            text = self.element_search_text(button)
            if not text:
                continue
            if any(keyword in text for keyword in DICTATION_BUTTON_EXCLUDE_KEYWORDS):
                continue
            if any(keyword in text for keyword in DICTATION_BUTTON_KEYWORDS):
                return button

        # Geometry fallback for future UI changes where labels disappear again.
        send_button = self.send_button(buttons)
        send_point = ax_point(send_button)
        text_area = self.require_launcher_text_area()
        text_point = ax_point(text_area)
        text_size_value = ax_size(text_area)
        if send_point is not None and text_point is not None and text_size_value is not None:
            action_threshold_y = text_point[1] + text_size_value[1] - 5
            best_button = None
            best_x = float("-inf")
            for button in buttons:
                if button == send_button:
                    continue
                point = ax_point(button)
                size_value = ax_size(button)
                if point is None or size_value is None:
                    continue
                x, y = point
                width, _ = size_value
                if y < action_threshold_y or width >= 50 or x >= send_point[0]:
                    continue
                text = self.element_search_text(button)
                if any(keyword in text for keyword in DICTATION_BUTTON_EXCLUDE_KEYWORDS):
                    continue
                if x > best_x:
                    best_button = button
                    best_x = x
            if best_button is not None:
                return best_button

        raise ChatGPTAutomationError("Unable to find the ChatGPT launcher dictation button.")

    def read_launcher_text(self) -> str:
        value = get_attr(self.require_launcher_text_area(), AS.kAXValueAttribute)
        return "" if value is None else str(value)

    def press_launcher_dictation_button(self) -> None:
        click_element_center(self.dictation_button())

    def press_launcher_send_button(self) -> None:
        click_element_center(self.send_button())

    def start_dictation(self) -> str:
        self.ensure_launcher_open()
        baseline = self.read_launcher_text()
        self.press_launcher_dictation_button()
        return baseline

    def stop_dictation(self) -> str:
        self.ensure_launcher_open()
        self.press_launcher_send_button()
        return ""

    def read_transcript(self, baseline: str, stabilize_seconds: float, timeout_seconds: float) -> str:
        start = time.time()
        stable_since = None
        last_value = None
        candidate = ""

        while time.time() - start < timeout_seconds:
            current_value = self.current_surface_text()
            if current_value is None:
                time.sleep(0.15)
                continue
            if current_value != last_value:
                last_value = current_value
                stable_since = time.time()
            elif stable_since is not None and time.time() - stable_since >= stabilize_seconds:
                candidate = current_value
                break
            time.sleep(0.15)

        if not candidate:
            candidate = last_value or ""

        if baseline and candidate.startswith(baseline):
            candidate = candidate[len(baseline):]

        return candidate.strip()

    def dump_ui(self) -> None:
        if self.launcher_visible():
            window = self.require_launcher_window()
            for node in walk_ui(window):
                role = get_attr(node, AS.kAXRoleAttribute)
                subrole = get_attr(node, AS.kAXSubroleAttribute)
                title = get_attr(node, AS.kAXTitleAttribute)
                desc = get_attr(node, AS.kAXDescriptionAttribute)
                value = get_attr(node, AS.kAXValueAttribute)
                ident = get_attr(node, AS.kAXIdentifierAttribute)
                point = ax_point(node)
                size_value = ax_size(node)
                if any(item is not None for item in (title, desc, value, ident, point, size_value)):
                    print(
                        f"role={role!r} subrole={subrole!r} title={title!r} desc={desc!r} "
                        f"value={value!r} id={ident!r} pos={point!r} size={size_value!r}"
                    )
            return

        window = self.ensure_chat_window(create_new_chat=self.open_new_chat, activate_app=True)
        for node in walk_ui(window):
            role = get_attr(node, AS.kAXRoleAttribute)
            subrole = get_attr(node, AS.kAXSubroleAttribute)
            title = get_attr(node, AS.kAXTitleAttribute)
            desc = get_attr(node, AS.kAXDescriptionAttribute)
            value = get_attr(node, AS.kAXValueAttribute)
            ident = get_attr(node, AS.kAXIdentifierAttribute)
            if any(item is not None for item in (title, desc, value, ident)):
                print(
                    f"role={role!r} subrole={subrole!r} title={title!r} desc={desc!r} value={value!r} id={ident!r}"
                )


class ChatGPTMacHotkeyApp:
    def __init__(
        self,
        ptt_key_name: str,
        output_mode: str,
        status_feedback_mode: str,
        vibe_preset: str,
        app_aware_routing: bool,
        user_app_defaults: dict[str, dict],
        lock_output_mode: bool,
        lock_vibe_preset: bool,
        restore_previous_app: bool,
        stabilize_seconds: float,
        timeout_seconds: float,
        open_new_chat: bool,
    ):
        self.controller = ChatGPTMacController(open_new_chat=open_new_chat)
        self.ptt_key_name = ptt_key_name
        self.ptt_key = KEY_MAP[ptt_key_name]
        self.output_mode = output_mode
        self.status_feedback_mode = status_feedback_mode
        self.vibe_preset = vibe_preset
        self.app_aware_routing = app_aware_routing
        self.user_app_defaults = user_app_defaults
        self.lock_output_mode = lock_output_mode
        self.lock_vibe_preset = lock_vibe_preset
        self.restore_previous_app = restore_previous_app
        self.stabilize_seconds = stabilize_seconds
        self.timeout_seconds = timeout_seconds
        self.is_recording = False
        self.processing = False
        self.baseline = ""
        self.previous_bundle_id = None
        self.previous_app_name = None
        self.effective_route = None
        self.hud = HUDStatusClient(enabled=status_feedback_mode in {"hud", "both"})

    def emit_runtime_status(self, state: str, message: str) -> None:
        hud_shown = self.hud.show(state, message)
        if self.status_feedback_mode in {"terminal", "both"} or not hud_shown:
            print_status(state, message)

    def on_press(self, key):
        if key != self.ptt_key or self.is_recording or self.processing:
            return

        self.processing = True
        try:
            self.previous_bundle_id, self.previous_app_name = current_frontmost_application()
            self.effective_route = resolve_effective_route(
                bundle_id=self.previous_bundle_id,
                app_name=self.previous_app_name,
                base_output_mode=self.output_mode,
                base_vibe_preset=self.vibe_preset,
                base_restore_previous_app=self.restore_previous_app,
                app_aware_routing=self.app_aware_routing,
                user_app_defaults=self.user_app_defaults,
                lock_output_mode=self.lock_output_mode,
                lock_vibe_preset=self.lock_vibe_preset,
            )
            self.emit_runtime_status("ROUTING", format_route_summary(self.effective_route))
            self.controller.ensure_trusted()
            self.baseline = self.controller.start_dictation()
            self.is_recording = True
            self.emit_runtime_status("LISTENING", "Speak now. Release the hotkey to finish.")
        except Exception as exc:
            self.emit_runtime_status("ERROR", f"Start failed: {exc}")
            notify("voice2paste", f"Start failed: {exc}")
            self.processing = False

    def on_release(self, key):
        if key != self.ptt_key or not self.is_recording:
            return

        self.is_recording = False
        self.emit_runtime_status("TRANSCRIBING", "Waiting for ChatGPT to finalize the transcript...")
        thread = threading.Thread(target=self._finish_dictation, daemon=True)
        thread.start()

    def _finish_dictation(self):
        try:
            self.controller.stop_dictation()
            text = self.controller.read_transcript(
                baseline=self.baseline,
                stabilize_seconds=self.stabilize_seconds,
                timeout_seconds=self.timeout_seconds,
            )

            if not text:
                self.emit_runtime_status("EMPTY", "No transcript was captured.")
                notify("voice2paste", "No transcript was captured.")
                return

            route = self.effective_route or resolve_effective_route(
                bundle_id=self.previous_bundle_id,
                app_name=self.previous_app_name,
                base_output_mode=self.output_mode,
                base_vibe_preset=self.vibe_preset,
                base_restore_previous_app=self.restore_previous_app,
                app_aware_routing=self.app_aware_routing,
                user_app_defaults=self.user_app_defaults,
                lock_output_mode=self.lock_output_mode,
                lock_vibe_preset=self.lock_vibe_preset,
            )

            output_text = format_preset_output(route["vibe_preset"], text)
            copy_to_clipboard(output_text)
            save_last_transcript(output_text)
            result_message = "Transcript copied to clipboard."
            status_state = "COPIED"
            if route["restore_previous_app"] and self.previous_bundle_id and self.previous_bundle_id != CHATGPT_BUNDLE_ID:
                activate_bundle(self.previous_bundle_id)
                time.sleep(0.2)

            if route["output_mode"] == "paste":
                keystroke([keyboard.Key.cmd], "v")
                status_state = "PASTED"
                target_name = self.previous_app_name or bundle_display_name(self.previous_bundle_id)
                if target_name and self.previous_bundle_id != CHATGPT_BUNDLE_ID:
                    result_message = f"Transcript pasted into {target_name}."
                else:
                    result_message = "Transcript pasted."

            self.emit_runtime_status(status_state, f"{result_message} Saved to {LAST_TRANSCRIPT_FILE}.")
            notify("voice2paste", result_message)
        except Exception as exc:
            self.emit_runtime_status("ERROR", f"Stop failed: {exc}")
            notify("voice2paste", f"Stop failed: {exc}")
        finally:
            self.processing = False

    def run(self):
        self.controller.ensure_trusted()
        print("=" * 64)
        print(f"ChatGPT Mac Dictation Hotkey v{__version__}")
        print("=" * 64)
        print(f"PTT key:     {KEY_LABELS[self.ptt_key_name]}")
        print(f"Output mode: {MODE_LABELS[self.output_mode]}")
        print(f"Status UI:   {STATUS_FEEDBACK_LABELS[self.status_feedback_mode]}")
        print(f"Preset:      {PRESET_LABELS[self.vibe_preset]}")
        print(f"App-aware:   {'ON' if self.app_aware_routing else 'OFF'}")
        print(f"Restore app: {'ON' if self.restore_previous_app else 'OFF'}")
        print(f"Recovery:    Last transcript saved to {LAST_TRANSCRIPT_FILE}")
        print("Press and hold the hotkey to start ChatGPT dictation.")
        print("Release the hotkey to stop, copy the transcript, and optionally paste it.")
        print("Required permissions:")
        print("  ChatGPT -> Microphone")
        print("  Terminal / Python -> Accessibility")
        print("=" * 64)
        with keyboard.Listener(on_press=self.on_press, on_release=self.on_release) as listener:
            try:
                listener.join()
            except KeyboardInterrupt:
                print("\nBye.")
            finally:
                self.hud.close()


def parse_args():
    parser = argparse.ArgumentParser(description="Use ChatGPT macOS dictation as a global speech-to-text hotkey.")
    parser.add_argument("--setup", action="store_true", help="Run setup again.")
    parser.add_argument("--doctor", action="store_true", help="Run a preflight check for setup, permissions, and launcher access.")
    parser.add_argument("--dump-ui", action="store_true", help="Print the current ChatGPT accessibility tree summary.")
    parser.add_argument("--key", choices=list(KEY_MAP.keys()), help="Override push-to-talk key.")
    parser.add_argument("--mode", choices=list(MODE_LABELS.keys()), help="Override output mode.")
    parser.add_argument("--status-ui", choices=list(STATUS_FEEDBACK_LABELS.keys()), help="Override runtime status feedback for this run.")
    parser.add_argument("--preset", choices=list(PRESET_LABELS.keys()), help="Override the vibe-coding preset.")
    app_aware_group = parser.add_mutually_exclusive_group()
    app_aware_group.add_argument("--app-aware", action="store_true", help="Enable app-aware routing for this run.")
    app_aware_group.add_argument("--no-app-aware", action="store_true", help="Disable app-aware routing for this run.")
    parser.add_argument("--hud-helper", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--open-new-chat", action="store_true", help="Legacy main-window flag kept for compatibility.")
    return parser.parse_args()


def resolve_app_aware_routing(args, config: dict) -> bool:
    if args.app_aware:
        return True
    if args.no_app_aware:
        return False
    return bool(config.get("app_aware_routing", DEFAULT_APP_AWARE_ROUTING))


def resolve_status_feedback_mode(args, config: dict) -> str:
    if args.status_ui in STATUS_FEEDBACK_LABELS:
        return args.status_ui
    return config.get("status_feedback_mode", DEFAULT_STATUS_FEEDBACK_MODE)


def run_doctor(
    controller: ChatGPTMacController,
    config: dict,
    app_aware_routing: bool,
    status_feedback_mode: str,
) -> int:
    failures = 0
    warnings = 0
    user_app_defaults = load_user_app_defaults(config)

    print("=" * 64)
    print("voice2paste doctor")
    print("=" * 64)

    if config:
        detail = (
            f"Hotkey: {config.get('ptt_key', DEFAULT_KEY)} | "
            f"Mode: {config.get('output_mode', DEFAULT_MODE)} | "
            f"Preset: {config.get('vibe_preset', DEFAULT_PRESET)} | "
            f"Status UI: {status_feedback_mode} | "
            f"App-aware: {'ON' if app_aware_routing else 'OFF'} | "
            f"Restore app: {'ON' if config.get('restore_previous_app', True) else 'OFF'}"
        )
        print_doctor_check("OK", f"Config loaded from {CONFIG_FILE}.", detail)
    else:
        warnings += 1
        print_doctor_check("WARN", "Config file not found.", "Run ./run.sh --setup to create one.")

    if user_app_defaults:
        print_doctor_check("OK", "Custom app defaults loaded.", f"{len(user_app_defaults)} override(s) in config.")
    else:
        print_doctor_check("OK", "Custom app defaults loaded.", "No custom overrides in config.")

    app_path = find_application_path(CHATGPT_BUNDLE_ID)
    if app_path:
        print_doctor_check("OK", "ChatGPT for macOS is installed.", app_path)
    else:
        failures += 1
        print_doctor_check("FAIL", "ChatGPT for macOS was not found.", "Install and sign in to the desktop app first.")

    if controller.accessibility_trusted():
        print_doctor_check("OK", "Accessibility permission is granted.")
        accessibility_ready = True
    else:
        failures += 1
        accessibility_ready = False
        print_doctor_check(
            "FAIL",
            "Accessibility permission is missing.",
            "Allow your terminal or Python app in System Settings -> Privacy & Security -> Accessibility.",
        )

    if controller.is_running():
        print_doctor_check("OK", "ChatGPT is already running.")
    else:
        warnings += 1
        print_doctor_check("WARN", "ChatGPT is not running right now.", "voice2paste can launch it on demand.")

    current_bundle_id, current_app_name = current_frontmost_application()
    if current_bundle_id:
        route = resolve_effective_route(
            bundle_id=current_bundle_id,
            app_name=current_app_name,
            base_output_mode=config.get("output_mode", DEFAULT_MODE),
            base_vibe_preset=config.get("vibe_preset", DEFAULT_PRESET),
            base_restore_previous_app=bool(config.get("restore_previous_app", True)),
            app_aware_routing=app_aware_routing,
            user_app_defaults=user_app_defaults,
        )
        print_doctor_check("OK", "Current app routing preview.", format_route_summary(route))

    print_doctor_check("OK", "Launcher shortcut resolved.", format_launcher_shortcut(controller.launcher_shortcut))

    if app_path and accessibility_ready:
        background_ready = False
        try:
            controller.ensure_running_in_background(delay=0.2)
            background_ready = True
            print_doctor_check("OK", "ChatGPT can be launched in the background.")
        except Exception as exc:
            failures += 1
            print_doctor_check("FAIL", "Unable to launch ChatGPT in the background.", str(exc))

        if background_ready:
            launcher_was_visible = controller.launcher_visible()
            try:
                controller.ensure_launcher_open()
                print_doctor_check("OK", "Launcher smoke test passed.")
            except Exception as exc:
                failures += 1
                print_doctor_check("FAIL", "Launcher smoke test failed.", str(exc))
            finally:
                if not launcher_was_visible:
                    try:
                        controller.dismiss_launcher_if_visible()
                    except Exception:
                        pass
    else:
        print_doctor_check("SKIP", "Launcher smoke test skipped.", "Fix the failing checks above first.")

    print("=" * 64)
    if failures:
        print("Result: blocked. Fix the failing checks above before daily use.")
        return 1
    if warnings:
        print("Result: ready, but review the warnings above.")
        return 0
    print("Result: ready. The core dictation path looks healthy.")
    return 0


def main():
    args = parse_args()
    if args.hud_helper:
        run_status_hud_helper()
        return

    config = load_config()
    if args.setup or (not config and not args.dump_ui and not args.doctor):
        config = setup_config(force=True)

    app_aware_routing = resolve_app_aware_routing(args, config)
    status_feedback_mode = resolve_status_feedback_mode(args, config)
    user_app_defaults = load_user_app_defaults(config)
    controller = ChatGPTMacController(open_new_chat=args.open_new_chat or config.get("open_new_chat_before_dictation", False))

    if args.dump_ui:
        controller.ensure_trusted()
        controller.ensure_launcher_open()
        controller.dump_ui()
        return

    if args.doctor:
        raise SystemExit(run_doctor(controller, config, app_aware_routing, status_feedback_mode))

    app = ChatGPTMacHotkeyApp(
        ptt_key_name=args.key or config.get("ptt_key", DEFAULT_KEY),
        output_mode=args.mode or config.get("output_mode", DEFAULT_MODE),
        status_feedback_mode=status_feedback_mode,
        vibe_preset=args.preset or config.get("vibe_preset", DEFAULT_PRESET),
        app_aware_routing=app_aware_routing,
        user_app_defaults=user_app_defaults,
        lock_output_mode=args.mode is not None,
        lock_vibe_preset=args.preset is not None,
        restore_previous_app=config.get("restore_previous_app", True),
        stabilize_seconds=float(config.get("stabilize_seconds", 1.2)),
        timeout_seconds=float(config.get("transcript_timeout_seconds", 20.0)),
        open_new_chat=args.open_new_chat or config.get("open_new_chat_before_dictation", False),
    )
    app.run()


if __name__ == "__main__":
    main()
