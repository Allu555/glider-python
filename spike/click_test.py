"""Glide spike (throwaway): how accurately and how fast can a model pick a click target?

Predicts only. It never moves the mouse or clicks.

  py -3.11 click_test.py --provider ollama
  py -3.11 click_test.py --provider openai --model gpt-6.2-sol

Methods:
  vision - screenshot -> x,y
  uia    - list of Windows UI Automation elements (text only) -> element id
"""
import argparse
import base64
import ctypes
import ctypes.wintypes
import io
import json
import os
import statistics
import subprocess
import time
import winreg
from pathlib import Path

# Must run before any window or capture call, or coordinates are scaled by Windows.
ctypes.windll.shcore.SetProcessDpiAwareness(2)

import tkinter as tk

import mss
import requests
import uiautomation as auto
import win32con
import win32gui
from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "results"
PASS_HIT_RATE = 0.95   # fixed before running
PASS_MEDIAN_S = 2.0


def grab(left, top, width, height):
    with mss.MSS() as sct:
        shot = sct.grab({"left": left, "top": top, "width": width, "height": height})
    return Image.frombytes("RGB", shot.size, shot.rgb)


def find_window(title):
    """Win32 lookup: UI Automation's root search can miss Store apps such as Calculator."""
    found = []

    def check(hwnd, _):
        if (win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) == title
                and win32gui.GetClassName(hwnd) != "Windows.UI.Core.CoreWindow"):
            found.append(hwnd)

    win32gui.EnumWindows(check, None)
    return found[0] if found else None


def visible_bounds(hwnd):
    """The drawn window frame, without the invisible resize border that shows what is behind."""
    rect = ctypes.wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect))
    return rect.left + 2, rect.top + 2, rect.right - 2, rect.bottom - 2


def really_on_screen(hwnd, bounds):
    """True only if this window is what is drawn at sample points across the captured area.

    Windows can call a window visible when it is hidden ("cloaked"), and we would
    then capture whatever is behind it.
    """
    cloaked = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    if cloaked.value:
        return False
    left, top, right, bottom = bounds
    for fx in (0.1, 0.3, 0.5, 0.7, 0.9):
        for fy in (0.1, 0.3, 0.5, 0.7, 0.9):
            point = (int(left + (right - left) * fx), int(top + (bottom - top) * fy))
            if win32gui.GetAncestor(win32gui.WindowFromPoint(point), win32con.GA_ROOT) != hwnd:
                return False
    return True


def pin_on_top(hwnd):
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)


# ---------- targets ----------

def synthetic_scene():
    """Our own window: similar labels and small shapes. Ground truth is exact."""
    root = tk.Tk()
    root.title("Glide click test")
    root.geometry("900x600+60+60")
    root.attributes("-topmost", True)
    canvas = tk.Canvas(root, width=900, height=600, bg="white", highlightthickness=0)
    canvas.pack()
    targets = []

    def button(label, x, y, w, h):
        canvas.create_rectangle(x, y, x + w, y + h, fill="#e8e8e8", outline="#555")
        canvas.create_text(x + w / 2, y + h / 2, text=label, font=("Segoe UI", 9))
        targets.append((f"the '{label}' button", (x, y, x + w, y + h)))

    for label, x, y in [("Save", 30, 20), ("Save As", 130, 20), ("Save All", 230, 20),
                        ("Delete", 760, 20), ("Cancel", 640, 540), ("Send", 780, 540),
                        ("Settings", 30, 540), ("Search", 400, 280), ("Sign out", 760, 280),
                        ("Refresh", 30, 280)]:
        button(label, x, y, 84, 28)

    shapes = [("red circle", "oval", "red", 210, 130), ("blue square", "rect", "blue", 690, 150),
              ("green circle", "oval", "green", 520, 440), ("orange square", "rect", "orange", 150, 420),
              ("purple circle", "oval", "purple", 450, 110), ("black square", "rect", "black", 820, 410)]
    for name, kind, color, x, y in shapes:
        box = (x, y, x + 16, y + 16)
        (canvas.create_oval if kind == "oval" else canvas.create_rectangle)(*box, fill=color, outline="")
        targets.append((f"the small {name}", box))

    root.update()
    time.sleep(0.8)
    root.update()
    image = grab(canvas.winfo_rootx(), canvas.winfo_rooty(), canvas.winfo_width(), canvas.winfo_height())
    root.destroy()
    return {"name": "synthetic", "image": image, "targets": targets, "elements": None}


CLICKABLE = {"ButtonControl", "CheckBoxControl", "ComboBoxControl", "RadioButtonControl",
             "MenuItemControl", "TabItemControl", "HyperlinkControl"}


def app_scene(name, command, title):
    """A real app. Ground truth comes from Windows UI Automation."""
    hwnd = find_window(title)
    already_open = hwnd is not None
    if not already_open:
        subprocess.Popen(command)
        for _ in range(30):
            time.sleep(0.5)
            if hwnd := find_window(title):
                break
    if not hwnd:
        print(f"skip {name}: window '{title}' not found")
        return None
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    pin_on_top(hwnd)
    time.sleep(1.5)

    window = auto.ControlFromHandle(hwnd)
    left, top, right, bottom = visible_bounds(hwnd)
    if not really_on_screen(hwnd, (left, top, right, bottom)):
        print(f"skip {name}: window is not actually on screen, so nothing was captured")
        return None
    image = grab(left, top, right - left, bottom - top)
    elements, seen = [], set()
    for control, _depth in auto.WalkControl(window, maxDepth=12):
        r = control.BoundingRectangle
        label = (control.Name or "").strip()
        if control.ControlTypeName not in CLICKABLE or not label or label in seen:
            continue
        if control.IsOffscreen or r.width() <= 0 or r.height() <= 0:
            continue
        seen.add(label)
        box = (r.left - left, r.top - top, r.right - left, r.bottom - top)
        kind = control.ControlTypeName.replace("Control", "")
        elements.append({"id": len(elements), "name": label, "type": kind, "box": box})

    if not already_open:  # close only what we started
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    targets = [(f"the '{e['name']}' {e['type'].lower()}", e["box"]) for e in elements]
    return {"name": name, "image": image, "targets": targets[:20], "elements": elements}


# ---------- providers ----------

def png_b64(image):
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


class Ollama:
    def __init__(self, model):
        self.model = model
        self.scale = "0-1000"

    def ask(self, prompt, schema, image=None):
        message = {"role": "user", "content": prompt}
        if image:
            message["images"] = [png_b64(image)]
        r = requests.post("http://localhost:11434/api/chat", timeout=600, json={
            "model": self.model, "messages": [message], "stream": False, "think": False,
            "format": schema, "options": {"temperature": 0}})
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])

    def raw_point(self, image, what):
        units = ("pixels" if self.scale == "pixels"
                 else "normalised 0-1000 on both axes, (0,0) is top-left")
        schema = {"type": "object", "required": ["x", "y"],
                  "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}}
        d = self.ask(f"This screenshot is {image.width}x{image.height}. Give the centre of {what} "
                     f"as x,y in {units}.", schema, image)
        return d["x"], d["y"]

    def to_pixels(self, image, x, y):
        if self.scale == "pixels":
            return x, y
        return x * image.width / 1000, y * image.height / 1000

    def point(self, image, what):
        return self.to_pixels(image, *self.raw_point(image, what))

    def pick(self, listing, what):
        schema = {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}
        return self.ask(f"UI elements:\n{listing}\nReply with the id of {what}.", schema)["id"]

    def calibrate(self, scene):
        """Find which coordinate convention the model answers in. These calls are not scored."""
        results = {}
        for scale in ("0-1000", "pixels"):
            self.scale = scale
            results[scale] = sum(
                inside(self.point(scene["image"], what), box) for what, box in scene["targets"][:4])
        self.scale = max(results, key=results.get)
        print(f"calibration hits out of 4: {results} -> using {self.scale}")


class OpenAI:
    URL = "https://api.openai.com/v1/responses"

    def __init__(self, model):
        self.model = model
        self.key = os.environ.get("OPENAI_API_KEY") or user_env("OPENAI_API_KEY")
        if not self.key:
            raise SystemExit("OPENAI_API_KEY is not set. Add it to your Windows user environment variables.")

    def post(self, body):
        r = requests.post(self.URL, timeout=120, headers={"Authorization": f"Bearer {self.key}"},
                          json={"model": self.model, **body})
        if not r.ok:
            raise SystemExit(f"OpenAI error {r.status_code}: {r.json().get('error', {}).get('message')}")
        return r.json()

    def point(self, image, what):
        url = f"data:image/png;base64,{png_b64(image)}"
        content = [{"type": "input_text", "text": f"Click {what} once. The screenshot is attached."},
                   {"type": "input_image", "image_url": url, "detail": "original"}]
        data = self.post({"tools": [{"type": "computer"}], "input": [{"role": "user", "content": content}]})
        for _ in range(3):
            call = next((o for o in data["output"] if o["type"] == "computer_call"), None)
            if call is None:
                break
            actions = call.get("actions") or [call.get("action", {})]
            for a in actions:
                if a.get("type") in ("click", "double_click", "move"):
                    return a["x"], a["y"]
            # The model asked for a screenshot first; send the same one back.
            data = self.post({"tools": [{"type": "computer"}], "previous_response_id": data["id"], "input": [{
                "type": "computer_call_output", "call_id": call["call_id"],
                "output": {"type": "computer_screenshot", "image_url": url, "detail": "original"}}]})
        return -1, -1

    def pick(self, listing, what):
        data = self.post({"input": f"UI elements:\n{listing}\nReply with only the numeric id of {what}."})
        text = "".join(c.get("text", "") for o in data["output"] if o["type"] == "message"
                       for c in o["content"])
        return int("".join(ch for ch in text if ch.isdigit()) or -1)


def user_env(name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


# ---------- scoring ----------

def inside(point, box):
    x, y = point
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def run(provider, scene, method):
    rows = []
    for what, box in scene["targets"]:
        start = time.perf_counter()
        try:
            if method == "vision":
                point = provider.point(scene["image"], what)
            else:
                listing = "\n".join(f"{e['id']}: {e['type']} \"{e['name']}\"" for e in scene["elements"])
                i = provider.pick(listing, what)
                if 0 <= i < len(scene["elements"]):
                    b = scene["elements"][i]["box"]
                    point = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
                else:
                    point = (-1, -1)
        except (requests.RequestException, KeyError, ValueError) as error:
            print(f"  error on {what}: {error}")
            point = (-1, -1)
        seconds = time.perf_counter() - start
        small = min(box[2] - box[0], box[3] - box[1]) < 24
        rows.append({"scene": scene["name"], "method": method, "target": what, "box": box,
                     "point": point, "hit": inside(point, box), "seconds": seconds, "small": small})
        print(f"  {'hit ' if rows[-1]['hit'] else 'MISS'} {seconds:6.1f}s  {method}  {what}", flush=True)
    return rows


def mark_misses(scene, rows):
    misses = [r for r in rows if not r["hit"] and r["method"] == "vision"]
    if not misses:
        return
    image = scene["image"].copy()
    draw = ImageDraw.Draw(image)
    for r in misses:
        x, y = r["point"]
        draw.rectangle(r["box"], outline="green", width=2)
        cx, cy = (r["box"][0] + r["box"][2]) / 2, (r["box"][1] + r["box"][3]) / 2
        draw.line((cx, cy, x, y), fill="red", width=1)
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="red")
    image.save(OUT / f"misses_{scene['name']}.png")


def summarise(label, rows):
    if not rows:
        return
    times = sorted(r["seconds"] for r in rows)
    hits = sum(r["hit"] for r in rows)
    print(f"{label:22} {hits:3}/{len(rows):<3} {hits / len(rows):5.0%}   "
          f"median {statistics.median(times):5.1f}s   p90 {times[int(0.9 * (len(times) - 1))]:5.1f}s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["ollama", "openai"], default="ollama")
    parser.add_argument("--model")
    parser.add_argument("--capture-only", action="store_true", help="check the targets without any model")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)

    provider = None
    if not args.capture_only:
        model = args.model or ("qwen3.5:4b" if args.provider == "ollama" else "gpt-6.2-sol")
        provider = (Ollama if args.provider == "ollama" else OpenAI)(model)

    scenes = [s for s in (synthetic_scene(),
                          app_scene("calculator", "calc.exe", "Calculator"),
                          app_scene("charmap", "charmap.exe", "Character Map")) if s]
    for s in scenes:
        s["image"].save(OUT / f"{s['name']}.png")
        print(f"{s['name']}: {s['image'].size[0]}x{s['image'].size[1]}, {len(s['targets'])} targets")
    if args.capture_only:
        return

    if args.provider == "ollama":
        provider.calibrate(scenes[0])
    else:
        provider.point(scenes[0]["image"], "the 'Save' button")  # warm-up, not scored

    rows = []
    for s in scenes:
        rows += run(provider, s, "vision")
        if s["elements"]:
            rows += run(provider, s, "uia")
        mark_misses(s, [r for r in rows if r["scene"] == s["name"]])

    print(f"\n=== {args.provider} {provider.model} ===")
    for method in ("vision", "uia"):
        chosen = [r for r in rows if r["method"] == method]
        summarise(f"{method} all", chosen)
        summarise(f"{method} small targets", [r for r in chosen if r["small"]])
        if chosen:
            rate = sum(r["hit"] for r in chosen) / len(chosen)
            median = statistics.median(r["seconds"] for r in chosen)
            ok = rate >= PASS_HIT_RATE and median <= PASS_MEDIAN_S
            print(f"{method}: {'PASS' if ok else 'FAIL'} (needs {PASS_HIT_RATE:.0%} and <= {PASS_MEDIAN_S}s)")
    safe = provider.model.replace(":", "-")
    (OUT / f"{args.provider}_{safe}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
