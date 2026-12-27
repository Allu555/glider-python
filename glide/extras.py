"""Things Glide remembers for you (facts, lists, songs, repeating reminders) and larger jobs:
window layout, selected text, translation, switching the computer off, the morning summary."""
import ctypes
import datetime
import re
import time

import requests

from . import store
from .malayalam import translate

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
LANGUAGES = {"malayalam": "ml", "english": "en", "hindi": "hi", "tamil": "ta", "telugu": "te", "kannada": "kn",
             "arabic": "ar", "french": "fr", "spanish": "es", "german": "de", "japanese": "ja", "korean": "ko",
             "chinese": "zh-CN", "russian": "ru", "italian": "it", "urdu": "ur", "bengali": "bn", "marathi": "mr",
             "gujarati": "gu", "punjabi": "pa", "portuguese": "pt", "dutch": "nl", "turkish": "tr"}
_LANGUAGE = "|".join(LANGUAGES)
_LIST = r"(?:the |my )?(?:to ?do |shopping |grocery |task )?list"
_CLOCK = r"(\d{1,2})(?:[:. ](\d{2}))? ?(am|pm|o'clock)?"
_EVERY = rf"(?:every ?(day|morning|afternoon|evening|night|weekday|weekend|{'|'.join(DAYS)})|(daily))"
_SELECTED = r"(?:this|it|that|(?:the |my )?(?:selection|selected text|text)|what i(?:'ve| have)? selected)"

# "and" and "then" inside these belong to your own words.
WHOLE = {"repeat", "todo_add", "todo_done", "fact", "recall", "forget", "arrange", "say_in", "song_add", "task", "save_page"}
HARMLESS = {"todos", "recall", "repeats", "songs", "morning", "say_in", "facts", "read_selection", "again", "louder",
            "read_screen", "off_cancel", "point", "which_language"}
ACTIONS = HARMLESS | WHOLE | {"todo_clear", "forget_all", "lock", "off", "radio", "rewrite", "translate_selection"}
# Never taken from a playing video: they keep something or change the computer.
PERSONAL = ACTIONS - {"louder"}


def parse_first(text, digits):
    """Repeating reminders: before the one-time ones, which would swallow "every day"."""
    low = re.sub(r"\s+", " ", re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", digits(text.lower()))).strip(" .!?")
    if "every" not in low and "daily" not in low:
        return None
    for pattern, order in (
            (rf"remind me {_EVERY}(?: at {_CLOCK})? (?:to |that |about )?(.+)", (0, 1, 2, 3, 4, 5)),
            (rf"remind me at {_CLOCK} {_EVERY} (?:to |that |about )?(.+)", (3, 4, 0, 1, 2, 5)),
            (rf"remind me (?:to |about )?(.+?) {_EVERY}(?: at {_CLOCK})?", (1, 2, 3, 4, 5, 0)),
            (rf"remind me (?:to |about )?(.+?) at {_CLOCK} {_EVERY}", (4, 5, 1, 2, 3, 0))):
        found = re.fullmatch(pattern, low)
        if found:
            when, daily, hour, minute, half, what = (found.groups()[i] for i in order)
            when = when or "day"
            if hour and (int(hour) > 23 or int(minute or 0) > 59):
                return None
            usual = {"morning": (8, "am"), "afternoon": (2, "pm"), "evening": (6, "pm"), "night": (9, "pm")}.get(when, (9, "am"))
            half = half if half in ("am", "pm") else ""
            if not hour:
                hour, half = usual
            elif not half and int(hour) <= 12 and when in ("morning", "afternoon", "evening", "night"):
                half = usual[1]
            return ("repeat", f"{when}|{clock24(int(hour), int(minute or 0), half)}|{what}")
    return None


def clock24(hour, minute, half):
    """Without am or pm: 6 to 11 is morning, 12 to 5 is afternoon."""
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif 1 <= hour <= 5:
        hour += 12
    return f"{hour:02}:{minute:02}"


def parse(raw, low):
    """(action, argument) for one of these, else None. `raw` keeps your capitals; `low` is plain."""
    def is_(pattern, subject=low):
        return re.fullmatch(pattern, subject, re.I)

    # --- follow-ups ---
    if is_(r"(?:do (?:it|that) )?again|repeat that|same again|one more time|do the same(?: thing)?"):
        return ("again", "")
    more = is_(r"(?:make (?:it|this|that) |a (?:bit|little) |much )?(louder|quieter|softer)|turn (?:it|that|this) (up|down)")
    if more:
        return ("louder", "+" if (more[1] or more[2]) in ("louder", "up") else "-")

    # --- to-do list ---
    added = is_(rf"(?:add|put|write) (.+?) (?:to|on|in|into) {_LIST}", raw) or is_(r"(?:remember|don't forget|do not forget) to (.+)", raw)
    if added:
        return ("todo_add", added[1])
    done = (is_(rf"(?:remove|delete|take|tick|cross|strike) (?:off )?(.+?) (?:off |from |off from |on |in )(?:of )?{_LIST}", raw)
            or is_(rf"(?:tick|cross|check) off (.+)", raw) or is_(rf"(?:i(?:'m| am) )?done with (.+)", raw))
    if done:
        return ("todo_done", done[1])
    if is_(rf"(?:(?:what(?:'s| is)|read|show|tell me)(?: me)?(?: on| in)? )?{_LIST}|what do i have to do(?: today)?"):
        return ("todos", "")
    if is_(rf"(?:clear|empty|delete) {_LIST}"):
        return ("todo_clear", "")

    # --- songs ---
    song = is_(r"(?:add|save|remember) (?:the song )?(.+?) (?:to|in|as one of) my (?:favou?rite )?songs(?: list)?", raw)
    if song:
        return ("song_add", song[1])
    if is_(r"(?:(?:what are|show|read|list|open|edit)(?: me)? )?my (?:favou?rite )?songs(?: list)?"):
        return ("songs", "")

    # --- facts ---
    fact = is_(r"(?:please )?remember (?:that )?((?:my|i|i'm|we|our|the|mum|mom|dad)\b .+)", raw)
    if fact and re.search(r"\b(?:is|are|was|am|i'm|like|love|hate|have|has|live|work|parked|kept|left|put|need|will)\b", low):
        return ("fact", fact[1])
    if is_(r"what do you (?:know|remember)(?: about me)?|what did i (?:tell you|ask you)(?: to remember)?"):
        return ("facts", "")
    if is_(r"forget (?:everything|all)(?: (?:about me|you know|i told you))*"):
        return ("forget_all", "")
    gone = is_(r"forget (?:about |that )?(my .+)")
    if gone:
        return ("forget", gone[1])
    if re.match(r"(?:when|what|where|who|which|how)\b.*\b(?:my|i|our)\b", low) and store.recall(low):
        return ("recall", low)          # only when you did tell Glide something like it

    # --- repeating reminders ---
    if is_(r"(?:(?:what are|show|read|list)(?: me)? )?my (?:repeating |daily )?reminders"):
        return ("repeats", "")

    # --- the computer ---
    if is_(r"lock (?:the |my |this )?(?:computer|laptop|pc|screen|system)"):
        return ("lock", "")
    if is_(r"(?:cancel|stop|don't) (?:the )?(?:shut ?down|restart|shutting down)"):
        return ("off_cancel", "")
    off = is_(r"(shut ?down|turn off|switch off|power off|restart|reboot|sleep|hibernate)(?: (?:the |my |this )?(?:computer|laptop|pc|system))?"
              r"(?: (?:in|after) (\d+|half an?|an?) (minute|min|hour|hr)s?)?") or is_(
              r"put (?:the |my |this )?(?:computer|laptop|pc) to (sleep)()()")
    if off and not (off[1] in ("turn off", "switch off", "sleep") and not re.search(r"computer|laptop|pc|system|sleep", low)):
        verb = {"re": "restart", "sl": "sleep", "hi": "sleep"}.get(off[1][:2], "shut down")
        wait = 0
        if off[2]:
            wait = int((0.5 if off[2].startswith("half") else 1 if off[2] in ("a", "an") else int(off[2]))
                       * (3600 if off[3][0] == "h" else 60))
        return ("off", f"{verb}|{wait}")
    radio = (is_(r"(?:turn|switch) (on|off) (?:the |my )?(wi ?-?fi|bluetooth)") or
             is_(r"(?:turn |switch )?(?:the |my )?(wi ?-?fi|bluetooth) (on|off)"))
    if radio:
        which = next(g for g in radio.groups() if g not in ("on", "off"))
        return ("radio", f"{'bluetooth' if which.startswith('b') else 'wifi'}|{'on' if 'on' in radio.groups() else 'off'}")

    # --- windows side by side ---
    place = r"(?:to |on |at )?(?:the )?(left|right)(?: side)?(?: half)?"
    two = (is_(rf"(?:put |place |show |snap |keep )?(.+?) {place} (?:and|,) ?(?:put )?(.+?) {place}")
           or is_(rf"(?:put |place |show |snap |keep )(.+?) (?:and|next to|beside) (.+?) side by side()()"))
    if two:
        g = two.groups()
        pairs = [(g[0], "left"), (g[1], "right")] if g[3] is not None and not g[3] else [(g[0], g[1]), (g[2], g[3])]
        if pairs[0][1] != pairs[1][1]:
            return ("arrange", "|".join(f"{_name(n)}={side}" for n, side in pairs))
    one = is_(rf"(?:put|place|snap|move) (.+?) (?:to |on |at )(?:the )?(left|right)(?: side)?(?: half)?")
    if one:
        return ("arrange", f"{_name(one[1])}={one[2]}")

    # --- words you have selected, and translation ---
    if is_(rf"read (?:out )?(?:(?:the |my )?(?:selection|selected text)|what i(?:'ve| have)? selected)(?: aloud| out)?"):
        return ("read_selection", "")
    if is_(r"(?:read|what(?:'s| is) on) (?:the |my )?screen"):
        return ("read_screen", "")
    if is_(rf"translate {_SELECTED}(?: (?:to|into|in) ({_LANGUAGE}))?"):
        return ("translate_selection", (is_(rf"translate {_SELECTED}(?: (?:to|into|in) ({_LANGUAGE}))?")[1]) or "english")
    how = (is_(rf"how (?:do|can|would|should) (?:you|i|we) say (.+?) in ({_LANGUAGE})", raw)
           or is_(rf"translate (.+?) (?:to|into|in) ({_LANGUAGE})", raw)
           or is_(rf"(?:say|what is|what's|whats) (.+?) in ({_LANGUAGE})", raw))
    if how:
        return ("say_in", f"{how[2].lower()}|{how[1]}")
    unclear = is_(r"how (?:do|can|would|should) (?:you|i|we) say (.+) in (\w+)", raw)
    if unclear:                         # "in Valero": the language was misheard
        return ("which_language", f"{unclear[2]}|{unclear[1]}")
    wanted = (is_(r"(?:please )?(?:show me|point (?:to|at)|circle|highlight) (?:where )?(?:(?:is|are) )?(?:the |my )?(.+?) (?:is|are)", raw)
              or is_(r"(?:(?:show me |tell me )where (?:do|can|should|to) ?(?:i )?(?:find|see|go)|(?:show me |tell me )?where (?:do|can|should|to) ?(?:i )?"
                     r"(?:click|press|tap|change|turn on|turn off|set))(?: on)?"
                     r"(?: to| for)? (?:change |turn on |turn off |set |find |open )?(?:the |my )?(.+)", raw)
              or is_(r"show me how to (?:change|turn on|turn off|set|find|open|use|adjust) (?:the |my )?(.+)", raw)
              or is_(r"(?:show me |tell me )?where(?:'s| is| are) (?:the |my )?(.+? (?:button|icon|menu|link|box|settings?|tab))(?: here| on (?:the|this) (?:page|screen))?", raw)
              or is_(r"(?:point (?:to|at)|circle|highlight) (?:the |my )?(.+)", raw))
    if wanted:
        return ("point", re.sub(r" (?:button|icon|link|here|on (?:the|this) (?:page|screen))$", "", wanted[1], flags=re.I))
    for pattern, wish in REWRITES.items():
        if is_(pattern.replace("THIS", _SELECTED)):
            return ("rewrite", wish)

    if is_(r"good morning(?: glide)?|(?:my )?(?:morning|daily) (?:summary|briefing|update)|(?:what(?:'s| is) )?my day(?: like)?(?: today)?"
           r"|what do i have today|start my day"):
        return ("morning", "")
    page = is_(r"(?:save|note down|put) (?:this |the )?(page|article|summary|the best (?:one|result|recipe|option))(?: (?:in|to|into) (?:my )?notes)?", raw)
    if page:
        return ("save_page", "" if page[1].lower() in ("page", "article", "summary") else page[1])
    task = is_(r"(?:do this(?: task| for me)?|task|your task is(?: to)?|plan this)[:,]? (.{8,})", raw)
    if task:
        return ("task", task[1])
    return None


REWRITES = {
    r"(?:make|write) THIS (?:shorter|short|brief)|shorten THIS": "Make it shorter. Keep the meaning.",
    r"(?:fix|correct|check) (?:the )?(?:grammar|spelling|mistakes)(?: (?:in|of) THIS)?|(?:fix|correct) THIS":
        "Correct the spelling and grammar. Change nothing else.",
    r"(?:make|write) THIS (?:more )?(?:formal|professional|polite)": "Make it polite and professional.",
    r"(?:make|write) THIS (?:more )?(?:friendly|casual|simple|simpler|easier)|simplify THIS": "Use simple, friendly words.",
    r"(?:rewrite|rephrase|improve) THIS": "Say the same thing in better words.",
}


def _name(words):
    return re.sub(r"^(?:the |my )|(?: window| app)$", "", words.strip())


# Where Windows keeps things: words you may say, the page, and what is on it.
PAGES = (("brightness|night light|resolution|display|text size", "ms-settings:display", "brightness"),
         ("wi ?-?fi|wireless", "ms-settings:network-wifi", "wi-fi"), ("bluetooth", "ms-settings:bluetooth", "bluetooth"),
         ("volume|sound|speakers?|microphone|audio", "ms-settings:sound", "volume"),
         ("wallpaper|background", "ms-settings:personalization-background", "personalize your background"),
         ("theme|dark mode|colou?rs?", "ms-settings:colors", "choose your mode"),
         ("notifications?", "ms-settings:notifications", "notifications"), ("battery|power", "ms-settings:powersleep", "screen"),
         ("password|pin|fingerprint", "ms-settings:signinoptions", "pin"), ("updates?", "ms-settings:windowsupdate", "check for updates"),
         ("keyboard|language", "ms-settings:regionlanguage", "add a language"), ("printers?", "ms-settings:printers", "add device"),
         ("date|time|clock", "ms-settings:dateandtime", "set time automatically"), ("mouse", "ms-settings:mousetouchpad", "mouse pointer speed"))


def settings_page(what):
    """(address, name on that page) for a Windows setting, or None."""
    for words, page, name in PAGES:
        if re.search(rf"\b(?:{words})\b", what, re.I):
            return page, name
    return None


def about_you(text):
    """"my exam is on Monday" -> "your exam is on Monday"."""
    swap = {"my": "your", "i": "you", "i'm": "you are", "am": "are", "mine": "yours", "me": "you", "our": "your", "we": "you"}
    return re.sub(r"[A-Za-z']+", lambda m: swap.get(m[0].lower(), m[0]), text)


def fixed_day(text, today=None):
    """"tomorrow" would be wrong tomorrow: keep the date instead."""
    today = today or datetime.date.today()

    def day(ahead):
        return (today + datetime.timedelta(days=ahead)).strftime("on %A %d %B").replace(" 0", " ")
    text = re.sub(r"\b(?:on )?tomorrow\b", day(1), text, flags=re.I)
    return re.sub(r"\b(?:on )?today\b", day(0), text, flags=re.I)


def switch(kind, on):
    """Wi-Fi or Bluetooth on or off. True if Windows did it."""
    import asyncio

    from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

    async def go():
        wanted = RadioKind.BLUETOOTH if kind == "bluetooth" else RadioKind.WI_FI
        done = [await r.set_state_async(RadioState.ON if on else RadioState.OFF)
                for r in await Radio.get_radios_async() if r.kind == wanted]
        return bool(done) and all(d == RadioAccessStatus.ALLOWED for d in done)
    return asyncio.run(go())


def switch_off(verb, wait):
    import subprocess
    if verb == "sleep":
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
    else:
        subprocess.run(["shutdown", "/r" if verb == "restart" else "/s", "/t", str(max(wait, 10))], check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)


def cancel_off():
    """False if nothing was planned."""
    import subprocess
    return subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0


def morning(weather):
    now = datetime.datetime.now()
    part = "morning" if now.hour < 12 else "afternoon" if now.hour < 17 else "evening"
    lines = [f"Good {part}. It is {now.strftime('%A, %d %B, %I:%M %p').replace(' 0', ' ')}."]
    city = store.get("city")
    if city:
        try:
            lines.append(weather(city))
        except (requests.RequestException, KeyError, ValueError):
            pass                        # no internet: the rest is still useful
    end = now.replace(hour=23, minute=59).timestamp()
    due = sorted([(t["due"], t["message"] or "timer") for t in store.timers() if t["due"] <= end]
                 + [(r["next"], r["message"]) for r in store.repeats() if r["next"] <= end])
    if due:
        lines.append("Today: " + ", ".join(f"{what} at {time.strftime('%I:%M %p', time.localtime(at)).lstrip('0')}"
                                           for at, what in due) + ".")
    todo = store.todos()
    lines.append(f"On your list: {', '.join(todo[:6])}." if todo else "Your to-do list is empty.")
    return " ".join(lines)


def run(engine, action, argument, weather):
    """Do one of these for the engine. True to carry on with the next step."""
    say, desktop, ui = engine.ui.say, engine.desktop, engine.ui
    if action == "again":
        if not engine.last_steps:
            say("There is nothing to repeat yet.")
            return False
        engine.queue[:0] = engine.last_steps
    elif action == "louder":
        before = desktop.volume()
        if before is None:
            say("I can't change the volume on this computer.")
            return False
        wanted = max(0, min(100, before + (15 if argument == "+" else -15)))
        desktop.set_volume(wanted)
        engine.undo = lambda: desktop.set_volume(before)
        say(f"Volume {wanted}.")
    elif action == "todo_add":
        items = [i.strip() for i in re.split(r",\s*(?:and )?| and ", argument) if i.strip()] if len(argument.split()) < 8 else [argument]
        before = store.todos()
        store.save_todos([*before, *items])
        engine.undo = lambda: store.save_todos(before)
        say(f"Added {', '.join(items)}.")
    elif action == "todos":
        found = store.todos()
        if found:
            ui.show("My list", "\n".join(f"{n}. {item}" for n, item in enumerate(found, 1)))
        say(f"You have {len(found)}: {', '.join(found[:8])}." if found else "Your list is empty.")
    elif action == "todo_done":
        before = store.todos()
        item = store.closest(argument, before)
        if not item:
            say(f"I don't see {argument} on your list.")
            return False
        store.save_todos([t for t in before if t != item])
        engine.undo = lambda: store.save_todos(before)
        say(f"Done: {item}. {len(before) - 1} left.")
    elif action == "todo_clear":
        return engine._confirm("Clear your whole list? Say yes or no.", lambda: store.save_todos([]))
    elif action == "song_add":
        before = store.songs()
        store.add_song(argument)
        engine.undo = lambda: store.save_songs(before)
        say(f"Added {argument} to your songs.")
    elif action == "songs":
        ui.show("My songs", "\n".join(store.songs()) + "\n\nAdd more: say or type \"add <song> to my songs\".")
        say(f"You have {len(store.songs())} songs saved.")
    elif action == "fact":
        kept = fixed_day(argument)
        before = store.facts()
        store.save_facts([*before, kept])
        engine.undo = lambda: store.save_facts(before)
        say(f"I will remember that {about_you(kept)}.")
    elif action == "recall":
        found = about_you(store.recall(argument))
        say(found[:1].upper() + found[1:] + ".")
    elif action == "facts":
        found = store.facts()
        if found:
            ui.show("What I remember", "\n".join(found))
        say(". ".join(about_you(f)[:1].upper() + about_you(f)[1:] for f in found[-6:]) + "." if found else "You have not told me anything to remember yet.")
    elif action == "forget":
        before, fact = store.facts(), store.recall(argument)
        if not fact:
            say("I don't remember anything like that.")
            return False
        store.save_facts([f for f in before if f != fact])
        engine.undo = lambda: store.save_facts(before)
        say(f"Forgotten: {about_you(fact)}.")
    elif action == "forget_all":
        return engine._confirm("Forget everything you told me to remember? Say yes or no.", lambda: store.save_facts([]))
    elif action == "repeat":
        when, clock, message = argument.split("|", 2)
        item = store.add_repeat(when, clock, message)
        engine.undo = lambda: store.save_repeats([r for r in store.repeats() if r != item])
        say(f"I will remind you every {when} at {datetime.datetime.strptime(clock, '%H:%M').strftime('%I:%M %p').lstrip('0')}: {message}.")
    elif action == "repeats":
        lines = [f"Every {r['when']} at {r['clock']}: {r['message']}" for r in store.repeats()]
        lines += [f"{time.strftime('%a %H:%M', time.localtime(t['due']))}: {t['message'] or 'timer'}" for t in store.timers()]
        if lines:
            ui.show("My reminders", "\n".join(lines))
        say(". ".join(lines[:5]) if lines else "You have no reminders.")
    elif action == "lock":
        ctypes.windll.user32.LockWorkStation()
    elif action == "off":
        verb, wait = argument.split("|")
        wait = int(wait)
        if verb == "sleep" and wait:
            say("I can sleep the computer now, but not later. Say: shut down in 30 minutes.")
            return False
        later = f" in {round(wait / 60)} minutes" if wait else " now"

        def go():
            switch_off(verb, wait)
            if verb != "sleep":
                say(f"It will {verb}{later if wait else ' in 10 seconds'}. Say 'cancel shutdown' to stop it.")
        return engine._confirm(f"{verb.capitalize()} the computer{later}? Save your work first. Say yes or no.", go)
    elif action == "off_cancel":
        say("Cancelled. The computer stays on." if cancel_off() else "No shutdown was planned.")
    elif action == "radio":
        kind, state = argument.split("|")
        name = "Wi-Fi" if kind == "wifi" else "Bluetooth"

        def flip():
            say(f"{name} is {state}." if switch(kind, state == "on") else f"Windows did not let me switch {name}.")
        if state == "off":
            cost = "The internet stops" if kind == "wifi" else "Bluetooth headphones and speakers disconnect"
            return engine._confirm(f"Turn {name} off? {cost}. Say yes or no.", flip)
        flip()
    elif action == "arrange":
        for part in argument.split("|"):
            name, side = part.rsplit("=", 1)
            problem = desktop.arrange(name, side)
            if problem:
                say(problem)
                return False
        say("Done.")
    elif action == "read_screen":
        text = desktop.screen_text()
        say(text[:600] if text else "I can't read any words in this window.")
    elif action in ("read_selection", "rewrite", "translate_selection"):
        return _selection(engine, action, argument)
    elif action == "point":
        return engine.point(argument)
    elif action == "which_language":
        heard, words = argument.split("|", 1)
        from .commands import similar
        guess = similar(heard, list(LANGUAGES)) or "malayalam"
        return engine._confirm(f"I heard {heard}. Did you mean {guess.capitalize()}?",
                               lambda: engine.queue.insert(0, ("say_in", f"{guess}|{words}")))
    elif action == "say_in":
        language, words = argument.split("|", 1)
        try:
            ui.say_in(translate(words, "auto", LANGUAGES[language]), LANGUAGES[language])
        except (requests.RequestException, ValueError, IndexError, TypeError):
            say("I could not translate. That needs the internet.")
            return False
    elif action == "morning":
        say(morning(weather))
    elif action == "save_page":
        for _ in range(8):              # a page that was just opened takes a moment
            text = desktop.page_text()
            if len(text) >= 400 or engine.stopped.wait(0.7):
                break
        if len(text) < 80:
            say("I can't read the text in this window.")
            return False
        note = engine.pick(text, argument) if argument else engine.summarise(text)
        if not note:
            say("I could not get a note out of this page.")
            return False
        store.add_note(note)
        engine.undo = lambda: store.save_notes(store.notes()[:-1])
        say(f"Saved in your notes: {note[:200]}")
    elif action == "task":
        return engine.plan_task(argument) or bool(say("I could not make a plan for that. Try smaller steps."))
    return True


def _selection(engine, action, argument):
    say, desktop, ui = engine.ui.say, engine.desktop, engine.ui
    text = desktop.selection()
    if not text:
        say("Select some text first, then ask me again.")
        return False
    if action == "read_selection":
        say(text[:900])
        return True
    if action == "translate_selection":
        try:
            ui.say_in(translate(text[:3000], "auto", LANGUAGES[argument]), LANGUAGES[argument])
        except (requests.RequestException, ValueError, IndexError, TypeError):
            say("I could not translate. That needs the internet.")
            return False
        return True
    if len(text) > 3000:
        say("That is too long for me. Select a shorter part.")
        return False
    say("One moment.")
    new = engine.rewrite(text, argument)
    if not new or new.strip() == text.strip():
        say("I would not change anything." if new else "I could not rewrite it.")
        return False
    ui.show("New text", new)

    def replace():
        if not desktop.paste(new):
            say("I could not put it in. The new text is on your screen, so you can copy it.")
            return False
        engine.undo = lambda: desktop.key("ctrl+z")
        say("Replaced. Say 'undo that' to go back.")
    return engine._confirm("The new text is on your screen. Replace the old one? Say yes or no.", replace)
