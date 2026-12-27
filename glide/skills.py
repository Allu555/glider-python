"""The everyday helpers: what you can say for them, and what each one does."""
import ast
import datetime
import operator
import os
import re
import time

import requests

from . import extras, more, store

# Shown by "what can I say". Keep it in step with parse() below.
HELP = """Open and control
  open YouTube / calculator / settings, close Notepad, minimise, maximise
  play <song>, play the second video, pause, scroll down, search <words>
  click <name>, show numbers, type <words>, start typing ... stop typing

Everyday
  what time is it, what is the date, battery
  set a timer for 5 minutes, remind me in 10 minutes to <do something>
  remind me at 5 pm to <do something>, set an alarm for 6 am
  my timers, cancel timers
  note down <words>, read my notes, clear my notes
  what is 45 times 12, 20 percent of 150
  take a screenshot, set volume to 30, set brightness to 50
  open my <file name>, find file <name>
  weather in <city>, my city is <city>

Remembers
  remind me every day at 8 to take medicine, every Monday at 9 to <do something>, my reminders
  add milk to my list, what's on my list, remove milk from my list
  remember my exam is on Monday, when is my exam, what do you remember
  add <song> to my songs, my songs
  good morning   (time, weather, reminders and your list)

Computer
  lock the computer, shut down in 30 minutes, cancel shutdown, restart, sleep
  turn Wi-Fi off, turn Bluetooth on
  put YouTube on the left and Notepad on the right

Words
  read what I selected, make this shorter, fix the grammar, make this formal
  how do you say <words> in Malayalam, translate this to Hindi
  read the screen, save this page in my notes

In a YouTube video
  full screen, skip 30 seconds, go back 10 seconds, skip the ad, captions, faster, slower
  like this video, start from the beginning

  make the video small

Windows and pages
  switch to Chrome, what is open, zoom in, zoom out, normal size
  go to the bottom of the page, find <words> on this page
  volume up three times, scroll down twice

Ask me
  who is <name>, what is <thing>, tell me about <topic>   (from Wikipedia)
  who is the chief minister of Kerala, how old is Mammootty, how tall is Mount Everest
  convert 5 km to miles, how many grams in a pound
  how much space is left, why is my laptop slow, focus for 25 minutes

Write for me   (saved as a new file in Downloads, Glide)
  open Notepad and write an essay about aliens
  open Notepad and write hello world in Python
  open VS Code and write a 300 line program for a library
  (to have your exact words typed, say "type ...")

Several things at once
  open YouTube, find a cooking video and play it
  search for lofi on YouTube and play the second one
  open notepad, write a short poem about rain, then save it
  open YouTube, wait five seconds and scroll down

Browser tabs
  go to tab three, close tab two, next tab, previous tab

Show me
  show me where the volume is, where do I click to change the brightness
  where is the search button   (it draws a circle; then say "click it")

Follow on
  again, make it louder, play it, search it on YouTube
  do this: <a job with several steps>   (you see the plan first)

Smarter
  read this page, summarise this page
  message <name> on WhatsApp <words>   (typed for you; you press Enter)
  undo that

Glide
  show my mistakes   (listen to what I did not understand, and tell me what you meant)
  that was wrong   (then say what you meant: Glide remembers it)
  stop, stop listening, open Glide settings, show history, your own commands (see Settings)"""

UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600}
SMALL = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
         "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
AMOUNT = r"(\d+|half an?|an?)"
UNIT = r"(second|sec|minute|min|hour|hr)s?"


def digits(text):
    """"twenty five minutes" -> "25 minutes"."""
    for word, value in TENS.items():
        text = re.sub(rf"\b{word}[ -]({'|'.join(SMALL[1:10])})\b",
                      lambda m, v=value: str(v + SMALL.index(m.group(1))), text)
        text = re.sub(rf"\b{word}\b", str(value), text)
    return re.sub(rf"\b({'|'.join(SMALL)})\b", lambda m: str(SMALL.index(m.group(1))), text)


def seconds(amount, unit):
    number = 0.5 if amount.startswith("half") else 1 if amount in ("a", "an") else int(amount)
    return int(number * UNITS[unit])


def spoken_time(total):
    hours, rest = divmod(int(total), 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{n} {word}{'s' if n != 1 else ''}" for n, word in
             ((hours, "hour"), (minutes, "minute"), (secs, "second")) if n]
    return " and ".join(parts) or "0 seconds"


_OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
              ast.Pow: operator.pow, ast.USub: operator.neg}


def _value(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise ValueError("too big")
        return _OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPERATORS:
        return _OPERATORS[type(node.op)](_value(node.operand))
    raise ValueError("not a sum")


def sum_of(text):
    """The arithmetic in a sentence as "45*12", or None if the sentence is not a sum."""
    text = digits(text.lower()).strip(" .?!")
    text = re.sub(r"^(?:what is|what's|whats|how much is|calculate|tell me)\s+", "", text).replace(",", "")
    for words, sign in ((r"percent of|% of", "/100*"), (r"plus", "+"), (r"minus", "-"),
                        (r"multiplied by|times|into|(?<=\d) ?x ?(?=\d)", "*"), (r"divided by|over", "/"),
                        (r"to the power(?: of)?", "**")):
        text = re.sub(words, f" {sign} ", text)
    text = text.replace(" ", "")
    return text if re.fullmatch(r"-?\d+(?:\.\d+)?(?:(?:/100\*|\*\*|[-+*/])\d+(?:\.\d+)?)+", text) else None


def work_out(expression):
    result = _value(ast.parse(expression, mode="eval").body)
    return f"{round(result, 4):g}" if isinstance(result, float) else str(result)


def parse(text):
    """(action, argument) for a helper command, else None."""
    raw = text.strip().rstrip(" .!?")
    raw = re.sub(r"^(?:(?:hey )?glide[, ]+)?(?:(?:can|could|would) you )?(?:please )?", "", raw, flags=re.I)
    low = re.sub(r"\s+", " ", raw.lower()).replace("’", "'")

    def is_(pattern, subject=low):
        return re.fullmatch(pattern, subject, re.I)

    if (WORKING.search(text) or low == "hear me") and len(text.split()) < 16:
        return ("working", "")
    if low in ("time", "the time", "date", "the date"):
        return (low.split()[-1], "")
    if low in ("what do you want", "what do you want to do", "what do you do", "what can you do", "who are you", "what are you", "what should i say", "what can i say"):
        return ("abilities", "")
    # --- the ones that carry your own words come first ---
    every = extras.parse_first(raw, digits)
    if every:
        return every
    note = is_(r"(?:note down|note that|take (?:a )?note(?: of| that)?|make a note(?: of| that)?)[:,]? (.+)", raw)
    if note:
        return ("note", note.group(1))
    timed = digits(low)
    remind = (is_(rf"remind me (?:in|after) {AMOUNT} {UNIT} (?:to |that |about )?(.+)", timed)
              or is_(rf"remind me (?:to |about )?(.+?) (?:in|after) {AMOUNT} {UNIT}", timed))
    if remind:
        g = remind.groups()
        amount, unit, what = g if g[1] in UNITS else (g[1], g[2], g[0])
        return ("timer", f"{seconds(amount, unit)}|{what}")
    clock = r"(\d{1,2})(?:[:. ](\d{2}))? ?(am|pm|o'clock)?"
    plain = re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", timed)
    at = (is_(rf"remind me (?:(tomorrow|today) )?at {clock}(?: (tomorrow|today))?(?: (?:to |that |about )?(.+))?", plain)
          or is_(rf"(?:set |put )?(?:an |the )?alarm (?:for |at )(?:(tomorrow|today) at )?{clock}(?: (tomorrow|today))?()", plain))
    if at:
        day, hour, minute, half, later_day, what = at.groups()
    else:
        at = is_(rf"remind me (?:to |about )?(.+?) (?:(tomorrow|today) )?at {clock}(?: (tomorrow|today))?", plain)
        if at:
            what, day, hour, minute, half, later_day = at.groups()
    if at and int(hour) < 24 and int(minute or 0) < 60:
        half = half if half in ("am", "pm") else ""
        return ("alarm", f"{hour}:{minute or '00'}|{half}|{day or later_day or ''}|{what or ''}")
    timer = (is_(rf"(?:set |start )?(?:a |an )?timer (?:for |of )?{AMOUNT} {UNIT}", timed)
             or is_(rf"(?:set |start )?(?:a |an )?{AMOUNT} {UNIT} timer", timed))
    if timer:
        return ("timer", f"{seconds(*timer.groups())}|")
    message = (is_(r"(?:send (?:a )?)?message (?:to )?(.+?) (?:on|in) whatsapp[,:]? (?:saying |that )?(.+)", raw)
               or is_(r"(?:send (?:a )?)?whatsapp (?:message )?(?:to )?(.+?) (?:saying|that) (.+)", raw)
               or is_(r"send (?:a )?message to (.+?) (?:saying|that) (.+)", raw))
    if message:
        return ("message", f"{message.group(1)}|{message.group(2)}")

    # --- fixed phrases ---
    phrases = {
        r"(?:start|begin) (?:typing|dictation|dictating)|dictation(?: mode)?|type what i say": "dictate",
        r"(?:what(?:'s| is) the (?:current )?time|what time is it|time|(?:the )?current time|tell me the time)(?: (?:right )?now)?": "time",
        r"(?:what(?:'s| is) (?:the date|today's date)|what day is (?:it|today)|today's date|date)": "date",
        r"(?:(?:how much |what(?:'s| is) (?:the |my )?)?battery(?: (?:level|left|percentage|status))?)": "battery",
        r"(?:what can i say|help|help me|show (?:the )?commands|what can you do)": "help",
        r"(?:(?:show |what are )?my timers|timers|show (?:the )?timers)": "timers",
        r"(?:cancel|stop|clear|delete) (?:all )?(?:the |my )?(?:timers?|reminders?)": "cancel_timers",
        r"(?:read|show|what are) (?:out )?(?:me )?my notes": "read_notes",
        r"open (?:my )?notes": "open_notes",
        r"(?:clear|delete) (?:all )?(?:my )?notes": "clear_notes",
        r"(?:take|capture) (?:a )?screen ?shot|screen ?shot": "screenshot",
        r"read (?:this |the )?(?:page|article)(?: (?:aloud|out|to me))?|read (?:this )?out": "read_page",
        r"(?:summari[sz]e|give me a summary of) (?:this |the )?(?:page|article)|summari[sz]e this"
        r"|what is this (?:page|article) about": "summarise",
        r"undo (?:that|it|the last (?:one|thing))": "undo",
        r"(?:open |show )?(?:glide )?settings for glide|(?:open |show )?glide settings": "settings",
        r"(?:open |show )?(?:my )?(?:glide )?history": "history",
        r"(?:show |fix |review )(?:my |the |your )?(?:mistakes|unclear (?:words|recordings))|(?:let me )?teach you": "review",
    }
    for pattern, action in phrases.items():
        if is_(pattern):
            return (action, "")

    # "That's the weather", "It's a battery": the first words are often misheard from "what's".
    said = is_(r"(?:it's|that's|it is|that is)(?: a| the)? (battery|weather|date|time)")
    if said:
        return (said.group(1), "")

    level = is_(r"(?:set |change |put |turn |make |increase |raise |decrease |reduce |lower )?(?:up |down )?(?:the |my )?"
                r"(volume|brightness) (?:up |down )?(?:to |at )?(\d{1,3})(?: ?(?:percent|%))?", digits(low))
    if level:
        return (level.group(1), str(min(100, int(level.group(2)))))
    step = is_(r"(?:(increase|raise|turn up|decrease|reduce|lower|turn down) (?:the )?brightness|brightness (up|down))")
    if step:
        up = (step.group(1) or step.group(2)) in ("increase", "raise", "turn up", "up")
        return ("brightness", "+" if up else "-")
    expression = sum_of(raw)
    if expression:
        return ("sum", expression)
    city = is_(r"(?:my city is|set my city to|i live in) (.+)", raw)
    if city:
        return ("city", city.group(1))
    weather = is_(r"(?:(?:what(?:'s| is)|how(?:'s| is)) )?(?:the )?weather(?: like)?(?: (?:in|at|of|for) (.+?))?"
                  r"(?: today| now)?", raw)
    if weather:
        return ("weather", weather.group(1) or "")
    found = is_(r"(?:find|search for|open) (?:the |my )?file (?:called |named )?(.+)"
                r"|(?:find|open) (?:the |my )?(.+?) (?:file|document)")
    if found:
        return ("file", found.group(1) or found.group(2))
    return extras.parse(raw, low) or more.parse(raw, low, digits)


WORKING = re.compile(r"\b(?:are you (?:working|there|listening|ok|okay)|can you hear me|do you hear me|"
                     r"(?:check|make sure)\b.*\b(?:it is|it's|you are|you're|if you are) working)\b", re.I)


def next_time(clock, half, day, now=None):
    """When that is: without am or pm, whichever comes first."""
    now = now or datetime.datetime.now()
    hour, minute = map(int, clock.split(":"))
    if half:
        hours = [hour % 12 + (12 if half == "pm" else 0)]
    else:
        hours = [hour] if hour > 12 or hour == 0 else [hour % 12, hour % 12 + 12]
    start = now + datetime.timedelta(days=1) if day == "tomorrow" else now
    if day == "tomorrow" and not half and len(hours) == 2:
        hours = [hour % 12] if hour % 12 >= 6 else [hour % 12 + 12]         # "tomorrow at 9" is morning, "at 5" is not
    choices = [start.replace(hour=h, minute=minute, second=0, microsecond=0) for h in hours]
    later = [c for c in choices if c > now]
    return min(later) if later else min(choices) + datetime.timedelta(days=1)


def weather(city):
    """A sentence about today's weather. Only the city name is sent online (open-meteo, no key)."""
    place = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1},
                         timeout=8).json().get("results")
    if not place:
        return f"I could not find a place called {city}."
    place = place[0]
    data = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
        "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 1,
        "current": "temperature_2m,weather_code", "daily": "temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max"}).json()
    code = data["current"]["weather_code"]
    sky = next(words for limit, words in ((0, "clear"), (3, "partly cloudy"), (48, "foggy"), (57, "drizzly"),
                                          (67, "rainy"), (77, "snowy"), (82, "showery"), (99, "stormy"))
               if code <= limit)
    day = data["daily"]
    return (f"{place['name']}: {round(data['current']['temperature_2m'])} degrees and {sky}. Today "
            f"{round(day['temperature_2m_min'][0])} to {round(day['temperature_2m_max'][0])}, "
            f"rain chance {day['precipitation_probability_max'][0]} percent.")


def battery():
    import psutil
    found = psutil.sensors_battery()
    if not found:
        return "I can't read a battery on this computer."
    return f"Battery {round(found.percent)} percent{', charging' if found.power_plugged else ''}."


def screenshot():
    """Save the screen; returns the file. Windows may protect Pictures from programs, so then Downloads."""
    from PIL import ImageGrab
    from win32com.shell import shell, shellcon
    image = ImageGrab.grab(all_screens=True)
    name = f"screenshot-{time.strftime('%Y%m%d-%H%M%S')}.png"
    pictures = shell.SHGetFolderPath(0, shellcon.CSIDL_MYPICTURES, None, 0)
    for base in (pictures, os.path.join(os.path.expanduser("~"), "Downloads")):
        try:
            os.makedirs(os.path.join(base, "Glide"), exist_ok=True)
            file = os.path.join(base, "Glide", name)
            image.save(file)
            return file
        except OSError as error:
            print(f"cannot save the screenshot in {base}: {error}", flush=True)
    raise OSError("no folder would take the screenshot")


def today():
    return datetime.datetime.now().strftime("It is %A, %d %B %Y.")


def now():
    return datetime.datetime.now().strftime("It is %I:%M %p.").replace("It is 0", "It is ")


# Easy to undo or only reads something: fine to do even when the speech was faint.
HARMLESS = {"working", "abilities", "time", "date", "battery", "help", "timers", "read_notes", "sum", "weather", "history", "settings", "review"} | extras.HARMLESS | more.HARMLESS
ACTIONS = HARMLESS | {"note", "timer", "alarm", "cancel_timers", "open_notes", "clear_notes", "screenshot", "volume",
                      "brightness", "city", "file", "read_page", "summarise", "message", "undo", "dictate"} | extras.ACTIONS | more.ACTIONS


def run(engine, action, argument):
    """Do one helper step for the engine. True to carry on with the next step."""
    say, desktop, ui = engine.ui.say, engine.desktop, engine.ui
    if action in more.ACTIONS:
        return more.run(engine, action, argument)
    if action in extras.ACTIONS:
        return extras.run(engine, action, argument, weather)
    if action == "time":
        say(now())
    elif action == "date":
        say(today())
    elif action == "working":
        say("Yes, I am working, and I can hear you.")
    elif action == "abilities":
        say("I am Glide. I can open apps, play music and videos, search, click, type and set reminders. Say help for the full list.")
    elif action == "battery":
        say(battery())
    elif action == "help":
        ui.show("What you can say", HELP)
        say("The list is on your screen.")
    elif action in ("history", "settings", "review"):
        ui.show(action, "")
    elif action == "sum":
        try:
            say(f"{work_out(argument)}.")
        except (ValueError, ZeroDivisionError, OverflowError, SyntaxError):
            say("I can't work that out.")
            return False
    elif action == "note":
        store.add_note(argument)
        engine.undo = lambda: store.save_notes(store.notes()[:-1])
        say(f"Noted: {argument}")
    elif action == "read_notes":
        found = store.notes()
        if found:
            ui.show("My notes", "\n".join(found))
        say(". ".join(n.split("  ", 1)[-1] for n in found[-5:]) if found else "You have no notes.")
    elif action == "open_notes":
        store.path("notes.txt").touch()
        os.startfile(store.path("notes.txt"))
    elif action == "clear_notes":
        return engine._confirm("Delete all your notes? Say yes or no.", lambda: store.save_notes([]))
    elif action == "timer":
        length, _, message = argument.partition("|")
        item = store.add_timer(int(length), message)
        engine.undo = lambda: store.remove_timer(item)
        say(f"{'I will remind you' if message else 'Timer set'} in {spoken_time(int(length))}.")
    elif action == "alarm":
        clock, half, day, message = argument.split("|", 3)
        when = next_time(clock, half, day)
        item = store.add_timer((when - datetime.datetime.now()).total_seconds(), message)
        engine.undo = lambda: store.remove_timer(item)
        which = "tomorrow" if when.date() > datetime.date.today() else "today"
        say(f"I will remind you {which} at {when.strftime('%I:%M %p').lstrip('0')}.")
    elif action == "timers":
        found = store.timers()
        say(". ".join(f"{t['message'] or 'Timer'} in {spoken_time(max(0, t['due'] - time.time()))}" for t in found)
            if found else "You have no timers.")
    elif action == "cancel_timers":
        if store.repeats():
            def every():
                store.clear_timers()
                store.save_repeats([])
                say("All reminders cancelled.")
            return engine._confirm("Cancel all reminders, also the repeating ones? Say yes or no.", every)
        store.clear_timers()
        say("Timers cancelled.")
    elif action == "screenshot":
        file = screenshot()
        engine.undo = lambda: os.remove(file)
        say(f"Screenshot saved in {os.path.basename(os.path.dirname(os.path.dirname(file)))}, in the Glide folder.")
    elif action in ("volume", "brightness"):
        return _level(engine, action, argument)
    elif action == "city":
        store.put("city", argument)
        say(f"I will use {argument} for the weather.")
    elif action == "weather":
        city = argument or store.get("city")
        if not city:
            say("Say 'weather in' and your city, or 'my city is' and its name.")
            return False
        try:
            say(weather(city))
        except (requests.RequestException, KeyError, ValueError):
            say("I could not get the weather. Is the internet on?")
            return False
    elif action == "file":
        return engine.open_file(argument, problem=f"I can't find a file called {argument}.")
    elif action in ("read_page", "summarise"):
        text = desktop.page_text()
        if len(text) < 80:
            say("I can't read the text in this window.")
            return False
        if action == "read_page":
            say(text[:900])
        else:
            say("One moment, reading.")
            say(engine.summarise(text) or "I could not summarise it.")
    elif action == "message":
        return engine.message(*argument.split("|", 1))
    elif action == "dictate":
        engine.dictating = True
        say("Typing what you say. Say 'stop typing' when you finish.")
    elif action == "undo":
        undo, engine.undo = engine.undo, None
        if undo:
            undo()
            say("Undone.")
        else:
            say("There is nothing to undo.")
    return True


def _level(engine, kind, argument):
    read, write = ((engine.desktop.volume, engine.desktop.set_volume) if kind == "volume"
                   else (engine.desktop.brightness, engine.desktop.set_brightness))
    before = read()
    if before is None:
        engine.ui.say(f"I can't change the {kind} on this computer.")
        return False
    wanted = max(0, min(100, before + (20 if argument == "+" else -20))) if argument in "+-" else int(argument)
    write(wanted)
    engine.undo = lambda: write(before)
    engine.ui.say(f"{kind.capitalize()} {wanted}.")
    return True
