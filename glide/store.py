"""What Glide remembers: notes, timers, history, your own commands and a few settings.

Kept outside the project folder, which OneDrive copies online.
"""
import datetime
import json
import os
import re
import time
from pathlib import Path

FOLDER = Path(os.environ.get("LOCALAPPDATA", Path.home()), "Glide")
EXAMPLE = """# Your own commands. One per line:   name: first step; second step; third step
# Each step is something you could say to Glide. Say the name to run them all.
study mode: open notepad; set volume to 30
good night: take note finished for today; set brightness to 30
"""


def path(name):
    FOLDER.mkdir(parents=True, exist_ok=True)
    return FOLDER / name


def _read(name, default):
    try:
        return json.loads(path(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(name, value):
    path(name).write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")


# --- settings ---
def get(key, default=None):
    return _read("settings.json", {}).get(key, default)


def put(key, value):
    settings = _read("settings.json", {})
    settings[key] = value
    _write("settings.json", settings)


# --- notes ---
def notes():
    try:
        return [n for n in path("notes.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
    except OSError:
        return []


def save_notes(lines):
    path("notes.txt").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def add_note(text):
    save_notes([*notes(), f"{time.strftime('%d %b %H:%M')}  {text}"])


# --- timers ---
def timers():
    return _read("timers.json", [])


def add_timer(seconds, message):
    item = {"due": time.time() + seconds, "message": message}
    _write("timers.json", [*timers(), item])
    return item


def remove_timer(item):
    _write("timers.json", [t for t in timers() if t != item])


def clear_timers():
    _write("timers.json", [])


def due_timers():
    """The timers whose time has come, taken off the list."""
    now, all_of_them = time.time(), timers()
    due = [t for t in all_of_them if t["due"] <= now]
    if due:
        _write("timers.json", [t for t in all_of_them if t["due"] > now])
    return due


# --- repeating reminders ---
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def next_repeat(when, clock, after=None):
    """The next time a repeating reminder is due, in seconds since 1970."""
    after = datetime.datetime.fromtimestamp(time.time() if after is None else after)
    hour, minute = map(int, clock.split(":"))
    days = {"weekday": range(5), "weekend": (5, 6)}.get(when) or ([DAYS.index(when)] if when in DAYS else range(7))
    for ahead in range(8):
        at = (after + datetime.timedelta(days=ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if at > after and at.weekday() in days:
            return at.timestamp()


def repeats():
    return _read("repeats.json", [])


def save_repeats(items):
    _write("repeats.json", items)


def add_repeat(when, clock, message):
    item = {"when": when, "clock": clock, "message": message, "next": next_repeat(when, clock)}
    save_repeats([*repeats(), item])
    return item


def due_repeats():
    """The repeating reminders whose time has come, each moved on to its next time."""
    now, items = time.time(), repeats()
    due = [dict(r) for r in items if r["next"] <= now]
    if due:
        save_repeats([{**r, "next": next_repeat(r["when"], r["clock"])} if r["next"] <= now else r for r in items])
    return due


# --- the to-do list, what you told Glide, and your songs ---
def _words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower().replace("'s", "")) if w not in PLAIN}


PLAIN = set("a an the my i you your our we is are was am be do does did to of on in at for and or it its that this "
            "when what where who which how time day about me tell have has will please".split())


def closest(words, items):
    """The item sharing the most words with what was said, or None."""
    said = _words(words)
    scores = [len(said & _words(i)) / max(len(said), 1) for i in items]
    return items[scores.index(max(scores))] if items and max(scores) >= 0.5 else None


def todos():
    return _read("todo.json", [])


def save_todos(items):
    _write("todo.json", items)


def facts():
    return _read("facts.json", [])


def save_facts(items):
    _write("facts.json", items)


def recall(question):
    """What you told Glide about that; the newest if there are several. None if nothing fits well."""
    return closest(question, facts()[::-1]) if _words(question) else None


def songs():
    try:
        return [s.strip() for s in path("songs.txt").read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    except OSError:
        return []


def save_songs(names):
    path("songs.txt").write_text("".join(f"{n}\n" for n in names), encoding="utf-8")


def add_song(name):
    if name.lower() not in [s.lower() for s in songs()]:
        save_songs([*songs(), name])


# --- what your voice is often heard as ---
def bare(text):
    return text.strip().strip(".,!? ").lower()


def corrected(text):
    """What you meant, if this is a known way your words come out."""
    return _read("corrections.json", {}).get(bare(text), text)


def learn(pairs):
    """{heard: meant}"""
    _write("corrections.json", {**_read("corrections.json", {}), **{bare(h): m for h, m in pairs.items()}})


def forget_words():
    _write("corrections.json", {})


# --- history ---
# --- recordings Glide could not make sense of, kept on this computer so you can say what they meant ---
KEEP_SOUNDS, KEEP_DAYS = 100, 14


def unclear():
    return _read("unclear.json", [])


def save_unclear(items):
    _write("unclear.json", items)


def _drop_sound(item):
    path("unclear").joinpath(Path(item["file"]).name).unlink(missing_ok=True)


def add_unclear(audio, heard, rate=16000):
    import wave

    import numpy as np
    path("unclear").mkdir(exist_ok=True)
    name = time.time_ns()
    while (path("unclear") / f"{name}.wav").exists():       # Windows' clock ticks slowly: two can share a moment
        name += 1
    item = {"file": f"{name}.wav", "heard": heard, "meant": "", "when": time.time()}
    with wave.open(str(path("unclear") / item["file"]), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    items = [*unclear(), item]
    waiting = [i for i in items if not i["meant"]]
    old = [i for i in waiting if i["when"] < time.time() - KEEP_DAYS * 86400]
    old += [i for i in waiting if i not in old][:max(0, len(waiting) - len(old) - KEEP_SOUNDS)]
    for i in old:
        _drop_sound(i)
    save_unclear([i for i in items if i not in old])


def explain_unclear(item, meant):
    save_unclear([{**i, "meant": meant} if i["file"] == item["file"] else i for i in unclear()])


def forget_unclear(item=None):
    """One recording, or all of them."""
    items = unclear()
    for i in items:
        if item is None or i["file"] == item["file"]:
            _drop_sound(i)
    save_unclear([] if item is None else [i for i in items if i["file"] != item["file"]])


def add_history(who, text):
    lines = history()[-399:]
    lines.append(f"{time.strftime('%d %b %H:%M')}  {who}: {text}")
    path("history.txt").write_text("\n".join(lines), encoding="utf-8")


def history():
    try:
        return path("history.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def clear_history():
    path("history.txt").write_text("", encoding="utf-8")


# --- your own commands ---
def commands_file():
    file = path("my_commands.txt")
    if not file.exists():
        file.write_text(EXAMPLE, encoding="utf-8")
    return file


def own_commands():
    """{name: [step, ...]}"""
    found = {}
    for line in commands_file().read_text(encoding="utf-8-sig").splitlines():
        name, separator, steps = line.partition(":")
        if separator and not line.lstrip().startswith("#"):
            found[name.strip().lower()] = [s.strip() for s in steps.split(";") if s.strip()]
    return found
