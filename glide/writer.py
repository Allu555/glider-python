"""Writing for you: "open Notepad and write an essay about aliens", "open VS Code and write a snake game".

What is written goes in a new file in Downloads\\Glide, so nothing of yours is ever typed over. Programs are never run."""
import ast
import builtins
import os
import re
import subprocess
import symtable
import sys
import time
from pathlib import Path

VSCODE = r"(?:visual studio(?: code)?|(?:vs|v\.? ?s\.?|bs|we ?s)[ -]?(?:code|court|coat|cord))"
START = re.compile(rf"^(?:(?:open|launch|start)(?: up)? (?:the |my )?(?:(?P<vscode>{VSCODE})|(?P<notepad>note ?pads?))[,.]?(?: and)?(?: then)?,? (?:please )?)?"
                   r"(?P<verb>write|create|make|generate|build|compose|code|develop)(?: down)?(?: me| for me)? (?P<what>.+?)"
                   r"(?:,? (?:and |then )+save (?:it|this|the file))?$", re.I | re.S)
LANGUAGES = (("c++", r"c ?\+\+|c plus plus|cpp", "cpp"), ("c#", r"c ?#|c sharp", "cs"), ("javascript", r"java ?script|node(?: ?js)?", "js"),
             ("typescript", r"type ?script", "ts"), ("python", r"python|pyth?ons?|pie ?thon", "py"), ("java", r"java", "java"),
             ("html", r"html|web ?sites?|web ?pages?|landing page", "html"), ("css", r"css", "css"), ("sql", r"sql", "sql"),
             ("php", r"php", "php"), ("go", r"golang", "go"), ("rust", r"rust", "rs"), ("kotlin", r"kotlin", "kt"),
             ("powershell", r"power ?shell", "ps1"), ("batch", r"batch(?: file)?", "bat"), ("c", r"(?<=in )c(?= |$)|c(?= (?:program|code|language)\b)", "c"))
ENDING = {name: ending for name, _, ending in LANGUAGES}
CODE = re.compile(r"\b(?:program(?:me)?|script|algorithm|web ?site|web ?page|(?:code|function)(?= (?:for|to|of|in|that|which|about|using)\b)|code$)", re.I)
MAYBE = re.compile(r"\b(?:apps?|applications?|games?|calculator|tool|software|project|class|function|code|hello world)\b", re.I)
PIECE = re.compile(r"\b(?:essay|poem|letter|story|paragraph|article|speech|report|blog(?: post)?|e-?mail|application|summary|description|"
                   r"list|joke|script|notes?|introduction|caption|song|lyrics|recipe|review|plan)s?\b", re.I)
FILLER = set("a an the some me my for to of in on about and with using that which code program programme script write simple basic big bigger "
             "large long small short lines line words essay new please like something from it is can file language good nice".split())


def _language(what):
    for name, words, _ in LANGUAGES:
        if re.search(rf"(?<![\w+#])(?:{words})(?![\w+#])", what, re.I):
            return name
    return None


def read(text):
    """("write", "app|language or text|what") when something is to be made up, else None."""
    text = re.sub(r"^(?:(?:hey |ok |okay )?glide[, ]+)?(?:(?:can|could|would|will) you )?(?:please )?", "", text.strip(" .!?\n"), flags=re.I)
    found = START.match(text)
    if not found or "|" in text:
        return None
    what, verb = found["what"].strip(" ,."), found["verb"].lower()
    app = "vs code" if found["vscode"] else "notepad" if found["notepad"] else ""
    language, piece = _language(what), PIECE.search(what)
    program = bool(CODE.search(what)) and not re.match(r"the code (?:is|was)\b", what, re.I) or (
        MAYBE.search(what) is not None and (language or app == "vs code" or verb in ("code", "develop"))) or (
        language is not None and re.search(r"\bin [\w+# ]+$", what) is not None and verb in ("write", "code"))
    if piece and piece[0].lower().startswith("script") and not language and re.search(r"\b(?:movie|film|play|video|drama)\b", what, re.I):
        program = False                         # a film script
    if program or (app == "vs code" and not piece):
        if len(set(re.findall(r"[a-z+#]+", what.lower())) - FILLER) < 1:
            return None                         # "write a program": for what?
        return ("write", f"{app}|{language or 'python'}|{what}")
    if app and verb in ("write", "compose", "create", "make", "generate"):
        essay = re.match(r"((?:an?|the)? ?(?:\w+ ){0,3}essay) for (?!my |me\b|school|class|college|homework)(.+)", what, re.I)
        if essay:                               # "an essay for aliens"
            what = f"{essay[1]} about {essay[2]}"
        if piece and re.match(r"(?:an?|the|some|two|three|five|ten|\d+|\w+ (?:essay|poem|story|letter)|essay|poem|story|letter)\b", what, re.I) and len(what.split()) > 2:
            return ("write", f"{app}|text|{what}")
        if re.match(r"(?:something |a (?:bit|little) )?about .+", what, re.I):
            return ("write", f"{app}|text|a text {what[what.lower().index('about'):]}")
    return None


def size(what):
    """(lines or words asked for, or None): "400 to 300 lines" means up to 400."""
    from .skills import digits
    plain = digits(what.lower())
    numbers = re.search(r"(\d+)(?:(?: ?(?:to|or|-) ?)(\d+))? ?-?(lines?|words?|pages?)\b", plain)
    if numbers:
        most = max(int(n) for n in numbers.groups()[:2] if n)
        return most * 400 if numbers[3].startswith("page") else most
    return None


def wants_much(what):
    return re.search(r"\b(?:big|bigger|large|larger|long|longer|full|complete|advanced|detailed)\b", what, re.I) is not None


def folder():
    """Downloads\\Glide. Windows protects Documents from programs it does not know, and Downloads is not copied online."""
    place = Path.home() / "Downloads" / "Glide"
    place.mkdir(parents=True, exist_ok=True)
    return place


def new_file(what, kind):
    """A path that does not exist yet, named after the subject."""
    subject = what
    for name, words, _ in LANGUAGES:
        if name == kind and kind != "html":
            subject = re.sub(rf"(?<![\w+#])(?:{words})(?![\w+#])", " ", subject, flags=re.I)
    words = [w for w in re.findall(r"[^\W_]+", subject.lower()) if w not in FILLER and not w.isdigit()][:4]
    name = "_".join(words)[:50] or "writing"
    if re.fullmatch(r"con|prn|aux|nul|(?:com|lpt)\d", name):
        name += "_file"
    ending, place = ENDING.get(kind, "txt"), folder()
    path, n = place / f"{name}.{ending}", 2
    while path.exists():
        path, n = place / f"{name}_{n}.{ending}", n + 1
    return path


def only_code(text):
    """What is inside the ``` marks, or everything when there are none."""
    begins = re.search(r"```[\w+#-]*[ ]*\n", text)
    if not begins:
        return text if not text.lstrip().startswith("```") else ""
    return re.split(r"\n```", text[begins.end():], maxsplit=1)[0]


def _missing(code):
    """Names that are used where nothing gives them a meaning, such as another function's own name."""
    if re.search(r"^\s*from \S+ import \*", code, re.M):
        return []                               # anything may come from there
    top = symtable.symtable(code, "program", "exec")
    known = set(dir(builtins)) | {"__file__", "__name__", "__doc__"} | {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    missing, tables = set(), [top]
    while tables:
        table = tables.pop()
        tables += table.get_children()
        for symbol in table.get_symbols():
            if symbol.is_declared_global() and symbol.is_assigned():
                known.add(symbol.get_name())
            elif symbol.is_referenced() and symbol.is_global():
                missing.add(symbol.get_name())
            elif table is top and symbol.is_referenced():
                missing.add(symbol.get_name())
    return sorted(missing - known)


def with_imports(code):
    """The same program with forgotten "import json" lines added."""
    try:
        missing = _missing(code)
    except (SyntaxError, ValueError):
        return code
    forgotten = [f"import {n}\n" for n in missing if n in sys.stdlib_module_names]
    return "".join(forgotten) + code


def fault(code):
    """What is certainly wrong with a Python program, without running it: "" if nothing is found."""
    try:
        ast.parse(code)
    except (SyntaxError, ValueError) as error:
        return f"line {getattr(error, 'lineno', '?')}: {getattr(error, 'msg', error)}"
    missing = _missing(code)
    return f"these names are used but never defined or imported: {', '.join(missing)}" if missing else ""


def vscode():
    for root in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("PROGRAMFILES", "")):
        program = Path(root, "Microsoft VS Code", "Code.exe")
        if program.exists():
            return program
    return None


def show(path, app):
    program = vscode() if app == "vs code" else None
    subprocess.Popen([str(program or "notepad.exe"), str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def run(engine, argument):
    """Write it, showing it as it grows. True when it is done."""
    app, kind, what = argument.split("|", 2)
    say, code = engine.ui.say, kind != "text"
    app = app or "vs code"
    if app == "vs code" and not vscode():
        app = "notepad"
    try:
        path = new_file(what, kind)
        path.touch()
    except OSError:
        say("Windows did not let me save a file in Downloads.")
        return False
    live = app == "vs code"                     # it shows a file that changes; Notepad does not
    say(f"Writing {'the program' if code else 'it'} now.")
    if live:
        engine.desktop.show_file(path, app)
    text, saved, stopped = "", time.monotonic(), False
    for text in engine.write(kind, what):
        if engine.stopped.is_set():
            stopped = True
            break
        if time.monotonic() - saved > 1.2:
            saved = time.monotonic()
            shown = only_code(text) if code else text
            if live and shown:
                path.write_text(shown, encoding="utf-8")
            engine.ui_step(f"Writing\u2026 {len(shown.splitlines())} lines" if code else f"Writing\u2026 {len(shown.split())} words")
    text = (only_code(text) if code else text).strip()
    if text:
        path.write_text(text + "\n", encoding="utf-8")
    if stopped:
        return False
    if not text:
        if path.stat().st_size == 0:
            path.unlink(missing_ok=True)        # only the empty file made a moment ago
        say("I could not write that. Is Ollama running?")
        return False
    if not live:
        engine.desktop.show_file(path, app)
    if not code:
        say(f"Done, {len(text.split())} words. It is saved in Downloads, Glide.")
        return True
    lines = len(text.splitlines())
    wrong = fault(text) if kind == "python" else ""
    say(f"Done, {lines} line{'s' if lines != 1 else ''}. It is saved in Downloads, Glide. "
        + ("But I think it still has a mistake: " + wrong.split(":")[0] + "." if wrong else "I have not run it, so please test it."))
    return True
