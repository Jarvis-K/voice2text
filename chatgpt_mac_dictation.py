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
import subprocess
import sys
import threading
import time
from pathlib import Path

import ApplicationServices as AS
from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication, NSWorkspace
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

__version__ = "0.1.0"

CONFIG_DIR = Path.home() / ".voice2paste"
CONFIG_FILE = CONFIG_DIR / "chatgpt_mac_config.json"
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
DEFAULT_KEY = "ctrl_r"
DEFAULT_MODE = "clipboard"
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


def safe_input(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        sys.exit(0)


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


def current_frontmost_bundle_id() -> str | None:
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None
    return app.bundleIdentifier()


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


def setup_config(force: bool = False) -> dict:
    config = load_config()
    if config and not force:
        return config

    print("ChatGPT Mac dictation setup")
    print("===========================")
    print("This mode uses ChatGPT for macOS itself, not the OpenAI API.")

    config["ptt_key"] = select_key(config)
    config["output_mode"] = select_mode(config)
    config["restore_previous_app"] = True
    config["stabilize_seconds"] = 1.2
    config["transcript_timeout_seconds"] = 20.0
    config["open_new_chat_before_dictation"] = False

    save_config(config)
    print(f"\nSaved to {CONFIG_FILE}")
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

    def ensure_trusted(self) -> None:
        if AS.AXIsProcessTrusted():
            return
        options = {"AXTrustedCheckOptionPrompt": True}
        AS.AXIsProcessTrustedWithOptions(options)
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
        restore_previous_app: bool,
        stabilize_seconds: float,
        timeout_seconds: float,
        open_new_chat: bool,
    ):
        self.controller = ChatGPTMacController(open_new_chat=open_new_chat)
        self.ptt_key_name = ptt_key_name
        self.ptt_key = KEY_MAP[ptt_key_name]
        self.output_mode = output_mode
        self.restore_previous_app = restore_previous_app
        self.stabilize_seconds = stabilize_seconds
        self.timeout_seconds = timeout_seconds
        self.is_recording = False
        self.processing = False
        self.baseline = ""
        self.previous_bundle_id = None

    def on_press(self, key):
        if key != self.ptt_key or self.is_recording or self.processing:
            return

        self.processing = True
        try:
            self.previous_bundle_id = current_frontmost_bundle_id()
            self.controller.ensure_trusted()
            self.baseline = self.controller.start_dictation()
            self.is_recording = True
            print("ChatGPT dictation started...", flush=True)
        except Exception as exc:
            print(f"Start failed: {exc}")
            notify("voice2paste", f"Start failed: {exc}")
            self.processing = False

    def on_release(self, key):
        if key != self.ptt_key or not self.is_recording:
            return

        self.is_recording = False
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
                print("No transcript was captured.")
                notify("voice2paste", "No transcript was captured.")
                return

            copy_to_clipboard(text)
            print(f'Transcript: "{text}"')
            if self.restore_previous_app and self.previous_bundle_id and self.previous_bundle_id != CHATGPT_BUNDLE_ID:
                activate_bundle(self.previous_bundle_id)
                time.sleep(0.2)

            if self.output_mode == "paste":
                keystroke([keyboard.Key.cmd], "v")

            notify("voice2paste", "Transcript copied to clipboard.")
        except Exception as exc:
            print(f"Stop failed: {exc}")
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
        print(f"Restore app: {'ON' if self.restore_previous_app else 'OFF'}")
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


def parse_args():
    parser = argparse.ArgumentParser(description="Use ChatGPT macOS dictation as a global Japanese speech-to-text hotkey.")
    parser.add_argument("--setup", action="store_true", help="Run setup again.")
    parser.add_argument("--dump-ui", action="store_true", help="Print the current ChatGPT accessibility tree summary.")
    parser.add_argument("--key", choices=list(KEY_MAP.keys()), help="Override push-to-talk key.")
    parser.add_argument("--mode", choices=list(MODE_LABELS.keys()), help="Override output mode.")
    parser.add_argument("--open-new-chat", action="store_true", help="Legacy main-window flag kept for compatibility.")
    return parser.parse_args()


def main():
    args = parse_args()
    config = load_config()
    if args.setup or (not config and not args.dump_ui):
        config = setup_config(force=True)

    controller = ChatGPTMacController(open_new_chat=args.open_new_chat or config.get("open_new_chat_before_dictation", False))

    if args.dump_ui:
        controller.ensure_trusted()
        controller.ensure_launcher_open()
        controller.dump_ui()
        return

    app = ChatGPTMacHotkeyApp(
        ptt_key_name=args.key or config.get("ptt_key", DEFAULT_KEY),
        output_mode=args.mode or config.get("output_mode", DEFAULT_MODE),
        restore_previous_app=config.get("restore_previous_app", True),
        stabilize_seconds=float(config.get("stabilize_seconds", 1.2)),
        timeout_seconds=float(config.get("transcript_timeout_seconds", 20.0)),
        open_new_chat=args.open_new_chat or config.get("open_new_chat_before_dictation", False),
    )
    app.run()


if __name__ == "__main__":
    main()
