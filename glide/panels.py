"""The windows you open on purpose: lists (help, notes, history) and settings."""
import os
import subprocess
import sys
import winreg
import winsound
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from . import store, themes
from .commands import is_risky, parse
from .talk import is_noise

VOICES = Path.home() / ".cache/glide/voices"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
SPEAKING = {"Slow": 1.0, "Normal": 0.8, "Fast": 0.65}
STYLE = ("QDialog { background: #131417; } QLabel, QCheckBox { color: #f5f6f8; font: 10pt 'Segoe UI'; }"
         "QPlainTextEdit, QLineEdit, QComboBox { background: #1d1f23; color: #ffffff; border: 1px solid #33363d;"
         " border-radius: 8px; padding: 6px; font: 10pt 'Segoe UI'; }"
         "QComboBox QAbstractItemView { background: #1d1f23; color: #ffffff; }"
         "QPushButton { background: #2b2e34; color: #ffffff; border: none; border-radius: 8px; padding: 7px 14px; }"
         "QPushButton:hover { background: #3a3e46; }")


def _dialog(title):
    box = QDialog(None, Qt.WindowStaysOnTopHint)
    box.setWindowTitle(f"Glide: {title}")
    box.setStyleSheet(STYLE)
    return box


def text_window(title, body, clear=None):
    box = _dialog(title)
    text = QPlainTextEdit(body)
    text.setReadOnly(True)
    layout = QVBoxLayout(box)
    layout.addWidget(text)
    buttons = QHBoxLayout()
    buttons.addStretch()
    if clear:
        button = QPushButton("Clear")
        button.clicked.connect(lambda: (clear(), text.setPlainText("")))
        buttons.addWidget(button)
    close = QPushButton("Close")
    close.clicked.connect(box.close)
    buttons.addWidget(close)
    layout.addLayout(buttons)
    box.resize(540, 460)
    text.moveCursor(text.textCursor().MoveOperation.End if clear else text.textCursor().MoveOperation.Start)
    return box


def history_window():
    return text_window("History", "\n".join(store.history()) or "Nothing yet.", clear=store.clear_history)


def worth_learning(heard, meant):
    """Only when what came out is not a command itself, or that command would be lost."""
    before, after = parse(heard), parse(meant)
    return (len(store.bare(heard)) >= 4 and not is_noise(heard) and bool(before) and before[0][0] == "ask"
            and bool(after) and after[0][0] != "ask" and not is_risky(meant))


def review_window():
    """The recordings Glide did not understand, one at a time: play it, type what you said."""
    box = _dialog("Fix my mistakes")
    layout = QVBoxLayout(box)
    told = QLabel()
    told.setWordWrap(True)
    entry = QLineEdit()
    entry.setPlaceholderText("What did you say? For example: open Gmail")
    layout.addWidget(told)
    layout.addWidget(entry)
    row = QHBoxLayout()
    layout.addLayout(row)
    skipped, buttons = set(), []

    def now():
        return next((i for i in reversed(store.unclear()) if not i["meant"] and i["file"] not in skipped), None)

    def show(note=""):
        item = now()
        left = sum(not i["meant"] for i in store.unclear())
        told.setText(note + (f"{left} to go. Glide heard: \u201c{item['heard']}\u201d" if item else
                             "Nothing more to fix. Recordings stay on this computer and unexplained ones are deleted after 14 days."))
        entry.clear()
        for button in (entry, *buttons[:4]):
            button.setEnabled(bool(item))
        if item:
            play()

    def play():
        item = now()
        if item:
            try:
                winsound.PlaySound(str(store.path("unclear") / item["file"]), winsound.SND_FILENAME | winsound.SND_ASYNC)
            except RuntimeError:
                pass

    def save():
        item, meant = now(), entry.text().strip()
        if not item or not meant:
            return
        store.explain_unclear(item, meant)
        learnt = worth_learning(item["heard"], meant)
        if learnt:
            store.learn({item["heard"]: meant})
        show("Saved. Next time I will know. " if learnt else "Saved for training. ")

    def skip():
        skipped.add(now()["file"])
        show()

    def delete():
        winsound.PlaySound(None, 0)
        store.forget_unclear(now())
        show()

    def delete_all():
        winsound.PlaySound(None, 0)
        store.forget_unclear()
        show()
    for label, do in (("Play again", play), ("Save", save), ("Skip", skip), ("Delete", delete), ("Delete all recordings", delete_all)):
        button = QPushButton(label)
        button.setAutoDefault(False)
        button.clicked.connect(do)
        row.addWidget(button)
        buttons.append(button)
    entry.returnPressed.connect(save)
    box.setMinimumWidth(560)
    show()
    return box


# --- start with Windows ---
def _command():
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pyw}" "{Path(__file__).parent.parent / "run_glide.py"}"'


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, "Glide")[0])
    except OSError:
        return False


def start_with_windows(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, "Glide", 0, winreg.REG_SZ, _command())
        elif starts_with_windows():
            winreg.DeleteValue(key, "Glide")


def microphones():
    import sounddevice as sd
    api = sd.query_hostapis(sd.default.hostapi)
    # With the audio system's name, or a headset listed under several of them cannot be opened.
    return [f"{sd.query_devices(i)['name']}, {api['name']}" for i in api["devices"]
            if sd.query_devices(i)["max_input_channels"] > 0]


def settings_window(orb):
    box = _dialog("Settings")
    form = QFormLayout(box)

    def choice(label, options, chosen, changed):
        combo = QComboBox()
        combo.addItems(options)
        combo.setCurrentText(chosen)
        combo.currentTextChanged.connect(changed)
        form.addRow(label, combo)

    def tick(label, on, changed):
        check = QCheckBox(label)
        check.setChecked(on)
        check.toggled.connect(changed)
        form.addRow(check)

    rates = {value: name for name, value in SPEAKING.items()}
    choice("Theme", list(themes.THEMES), themes.current.name, orb.set_theme)
    choice("Reply voice", [v.stem for v in sorted(VOICES.glob("en_*.onnx"))], orb.worker.voice_name,
           lambda v: orb.keep("voice_name", v))
    choice("Speaking speed", list(SPEAKING), rates.get(orb.worker.rate, "Normal"),
           lambda v: orb.keep("rate", SPEAKING[v]))
    choice("Microphone", ["Windows default", *microphones()], orb.worker.mic or "Windows default",
           lambda v: orb.keep("mic", "" if v == "Windows default" else v))
    tick("Speak replies", orb.worker.speak_replies, lambda on: orb.keep("speak_replies", on))
    tick('Wake word: say "Hey Glide" (keeps the microphone open)', orb.worker.wake_on, lambda on: orb.keep("wake_on", on))
    tick("One command per click (listens once, then stops)", orb.worker.one_shot, lambda on: orb.keep("one_shot", on))
    tick("Let me interrupt Glide by talking", orb.worker.barge_in, lambda on: orb.keep("barge_in", on))
    tick("Keep unclear recordings on this computer, so I can fix them", orb.worker.save_unclear, lambda on: orb.keep("save_unclear", on))
    if (store.path("my-voice") / "model.bin").exists():
        tick("Use the recogniser trained on my voice (from the next start)", bool(store.get("my_voice", True)), lambda on: store.put("my_voice", on))
    tick("Look things up on Wikipedia (sends only the words you ask about)", bool(store.get("wikipedia", False)),
         lambda on: store.put("wikipedia", on))
    tick("Turn other sound down while listening", orb.worker.lower_sound, lambda on: orb.keep("lower_sound", on))
    tick("Hide the orb when not in use", orb.autohide, orb.set_autohide)
    tick("Malayalam + English (uses Google)", orb.worker.bilingual, orb.set_bilingual)
    tick("Start Glide when Windows starts", starts_with_windows(), start_with_windows)
    city = QLineEdit(store.get("city", ""))
    city.setPlaceholderText("for the weather; the name is sent online")
    city.editingFinished.connect(lambda: store.put("city", city.text().strip()))
    form.addRow("My city", city)
    for label, do in (("Edit my own commands", lambda: subprocess.Popen(["notepad.exe", str(store.commands_file())])),
                      ("Forget the words learnt from my voice", store.forget_words),
                      ("Open my data folder", lambda: os.startfile(store.path("")))):
        button = QPushButton(label)
        button.clicked.connect(do)
        form.addRow(button)
    box.setMinimumWidth(440)
    return box
