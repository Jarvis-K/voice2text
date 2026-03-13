#!/usr/bin/env python3
"""
voice2paste

Hold a global push-to-talk key, speak Japanese, release the key,
and the transcript is copied to the macOS clipboard.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

try:
    import numpy as np
    import sounddevice as sd
    from openai import OpenAI
    from pynput import keyboard
except ImportError:
    print("Missing dependencies. Run ./setup.sh first.")
    sys.exit(1)

__version__ = "0.1.0"

CONFIG_DIR = Path.home() / ".voice2paste"
CONFIG_FILE = CONFIG_DIR / "config.json"

SAMPLE_RATE = 16000
CHANNELS = 1
DTYPE = "int16"
DEFAULT_KEY = "alt_r"
DEFAULT_MODEL = "gpt-4o-transcribe"
DEFAULT_LANGUAGE = "ja"
DEFAULT_MODE = "clipboard"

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
    "clipboard": "Copy to clipboard only",
    "paste": "Copy and paste automatically",
    "paste_enter": "Copy, paste, then press Enter",
}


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


def notify(title: str, message: str) -> None:
    escaped_title = title.replace('"', '\\"')
    escaped_message = message.replace('"', '\\"')
    script = f'display notification "{escaped_message}" with title "{escaped_title}"'
    subprocess.run(["osascript", "-e", script], capture_output=True)


def copy_to_clipboard(text: str) -> None:
    process = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
    process.communicate(text.encode("utf-8"))


def paste_current_app(mode: str) -> None:
    controller = keyboard.Controller()
    time.sleep(0.08)
    controller.press(keyboard.Key.cmd)
    controller.press("v")
    controller.release("v")
    controller.release(keyboard.Key.cmd)

    if mode == "paste_enter":
        time.sleep(0.05)
        controller.press(keyboard.Key.enter)
        controller.release(keyboard.Key.enter)


def find_real_microphone():
    virtual_keywords = ["blackhole", "soundflower", "loopback", "virtual", "aggregate"]
    devices = sd.query_devices()

    for index, device in enumerate(devices):
        if device["max_input_channels"] <= 0:
            continue
        name = device["name"].lower()
        if not any(keyword in name for keyword in virtual_keywords):
            return index, device["name"]

    return None, "system default"


def audio_to_wav_file(audio_data) -> str:
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    with wave.open(handle.name, "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(audio_data.tobytes())
    return handle.name


class AudioRecorder:
    def __init__(self):
        self.stream = None
        self.audio_frames = []
        self.recording = False
        self.start_time = 0.0
        self.device_id, self.device_name = find_real_microphone()

    def start(self) -> bool:
        self.audio_frames = []
        self.recording = True
        self.start_time = time.time()

        try:
            self.stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=CHANNELS,
                dtype=DTYPE,
                blocksize=1024,
                callback=self._audio_callback,
                device=self.device_id,
            )
            self.stream.start()
            return True
        except sd.PortAudioError as exc:
            print(f"\nMicrophone error: {exc}")
            print("Check System Settings -> Privacy & Security -> Microphone")
            self.recording = False
            return False

    def stop(self):
        self.recording = False
        duration = time.time() - self.start_time

        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

        if duration < 0.3 or not self.audio_frames:
            return None, duration

        return np.concatenate(self.audio_frames), duration

    def _audio_callback(self, indata, frames, time_info, status):
        if self.recording:
            self.audio_frames.append(indata.copy())


class OpenAIJapaneseSTT:
    def __init__(self, api_key: str, model: str, language: str):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.language = language
        self.provider_name = "OpenAI"

    def transcribe(self, audio_data) -> str:
        wav_path = audio_to_wav_file(audio_data)
        try:
            with open(wav_path, "rb") as audio_file:
                result = self.client.audio.transcriptions.create(
                    model=self.model,
                    file=audio_file,
                    language=self.language,
                    prompt="Transcribe the spoken Japanese exactly. Do not translate.",
                )
            return result.text.strip()
        finally:
            os.unlink(wav_path)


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
            if 0 <= choice < len(keys):
                return keys[choice]
        except ValueError:
            pass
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
            if 0 <= choice < len(modes):
                return modes[choice]
        except ValueError:
            pass
        print("Please enter a valid number.")


def setup_config(force: bool = False) -> dict:
    config = load_config()
    if config and not force:
        return config

    print("voice2paste setup wizard")
    print("========================")

    existing_key = config.get("openai_api_key", "")
    if existing_key:
        answer = safe_input("Reuse saved OpenAI API key? [Y/n]: ").lower()
        if answer in ("", "y", "yes"):
            api_key = existing_key
        else:
            api_key = safe_input("OpenAI API key: ")
    else:
        api_key = safe_input("OpenAI API key: ")

    if not api_key:
        print("OpenAI API key is required.")
        sys.exit(1)

    config["openai_api_key"] = api_key
    config["ptt_key"] = select_key(config)
    config["output_mode"] = select_mode(config)
    config["language"] = safe_input(f"Transcription language (default: {config.get('language', DEFAULT_LANGUAGE)}): ") or config.get("language", DEFAULT_LANGUAGE)
    config["model"] = safe_input(f"Model (default: {config.get('model', DEFAULT_MODEL)}): ") or config.get("model", DEFAULT_MODEL)

    save_config(config)
    print(f"\nSaved to {CONFIG_FILE}")
    return config


class Voice2PasteApp:
    def __init__(self, stt: OpenAIJapaneseSTT, ptt_key_name: str, output_mode: str):
        self.stt = stt
        self.ptt_key_name = ptt_key_name
        self.ptt_key = KEY_MAP[ptt_key_name]
        self.output_mode = output_mode
        self.recorder = AudioRecorder()
        self.recording = False
        self.processing = False

    def on_press(self, key):
        if key == self.ptt_key and not self.recording and not self.processing:
            self.recording = True
            if not self.recorder.start():
                self.recording = False
                notify("voice2paste", "Microphone unavailable.")
                return
            print("Recording...", end="", flush=True)

    def on_release(self, key):
        if key == self.ptt_key and self.recording:
            self.recording = False
            audio_data, duration = self.recorder.stop()
            if audio_data is None:
                print(" too short, ignored")
                return

            print(f" stopped ({duration:.1f}s)")
            self.processing = True
            thread = threading.Thread(target=self._process_audio, args=(audio_data,), daemon=True)
            thread.start()

    def _process_audio(self, audio_data):
        try:
            print("Transcribing...", end="", flush=True)
            start = time.time()
            text = self.stt.transcribe(audio_data)
            elapsed = time.time() - start

            if not text:
                print(" empty result")
                notify("voice2paste", "No text was returned.")
                return

            copy_to_clipboard(text)
            if self.output_mode in {"paste", "paste_enter"}:
                paste_current_app(self.output_mode)

            print(f" done ({elapsed:.1f}s)")
            print(f'Text: "{text}"')
            notify("voice2paste", "Japanese transcript copied to clipboard.")
        except Exception as exc:
            print(f"\nError: {exc}")
            notify("voice2paste", f"Transcription failed: {exc}")
        finally:
            self.processing = False

    def run(self):
        print("=" * 56)
        print(f"voice2paste v{__version__}")
        print("=" * 56)
        print(f"PTT key:     {KEY_LABELS[self.ptt_key_name]}")
        print(f"Microphone:  {self.recorder.device_name}")
        print(f"Model:       {self.stt.model}")
        print(f"Language:    {self.stt.language}")
        print(f"Output mode: {MODE_LABELS[self.output_mode]}")
        print("Usage: hold the hotkey to record, release it to transcribe.")
        print("Result goes to the macOS clipboard.")
        if self.output_mode != "clipboard":
            print("Accessibility permission is required for auto-paste.")
        print("\nPermissions to allow:")
        print("  Microphone: System Settings -> Privacy & Security -> Microphone")
        print("  Accessibility: System Settings -> Privacy & Security -> Accessibility")
        print("=" * 56)

        with keyboard.Listener(on_press=self.on_press, on_release=self.on_release) as listener:
            try:
                listener.join()
            except KeyboardInterrupt:
                print("\nBye.")


def parse_args():
    parser = argparse.ArgumentParser(description="Japanese speech to clipboard for macOS.")
    parser.add_argument("--setup", action="store_true", help="Run setup wizard again.")
    parser.add_argument("--key", choices=list(KEY_MAP.keys()), help="Override push-to-talk key for this run.")
    parser.add_argument("--mode", choices=list(MODE_LABELS.keys()), help="Override output mode for this run.")
    parser.add_argument("--language", help="Override transcription language for this run.")
    parser.add_argument("--model", help="Override OpenAI transcription model for this run.")
    return parser.parse_args()


def main():
    args = parse_args()
    config = setup_config(force=args.setup)

    api_key = os.environ.get("OPENAI_API_KEY") or config.get("openai_api_key")
    if not api_key:
        print("Missing OpenAI API key. Run ./run.sh --setup or export OPENAI_API_KEY.")
        sys.exit(1)

    stt = OpenAIJapaneseSTT(
        api_key=api_key,
        model=args.model or config.get("model", DEFAULT_MODEL),
        language=args.language or config.get("language", DEFAULT_LANGUAGE),
    )

    app = Voice2PasteApp(
        stt=stt,
        ptt_key_name=args.key or config.get("ptt_key", DEFAULT_KEY),
        output_mode=args.mode or config.get("output_mode", DEFAULT_MODE),
    )
    app.run()


if __name__ == "__main__":
    main()

