"""Windows, pages, facts and the computer: switching, zooming, finding, looking things up, converting."""
import re
import shutil

import requests

from . import facts

ACTIONS = {"switch", "opened", "ends", "zoom", "find_here", "computer", "about", "convert", "focus"}
HARMLESS = {"switch", "opened", "ends", "zoom", "computer", "convert"}
# "go back to the previous page", "switch to dark mode": not the names of windows.
NOT_WINDOWS = re.compile(r"\b(?:previous|next|last|first|second|other|home|main|page|songs?|videos?|mode|theme|english|malayalam|hindi|sleep|work|normal)\b", re.I)

_session = requests.Session()
_session.headers["User-Agent"] = "voice-assistant/1.0"
# Things an encyclopedia cannot know, or that are about you or the screen.
NOT_FACTS = re.compile(r"\b(?:you|your|my|me|i|we|our|this|that|it|here|there|he|she|they|time|date|day|today|tonight|tomorrow|yesterday|"
                       r"now|latest|recent|current|currently|price|cost|score|weather|news|near|battery|volume|open|screen|page|"
                       r"playing|wrong|happening|going|matter|up|new|next|list|timers?|reminders?)\b", re.I)
UNITS = {"km": ("length", 1000), "kilometre": ("length", 1000), "metre": ("length", 1), "m": ("length", 1), "cm": ("length", .01),
         "centimetre": ("length", .01), "mm": ("length", .001), "millimetre": ("length", .001), "mile": ("length", 1609.344),
         "foot": ("length", .3048), "feet": ("length", .3048), "inch": ("length", .0254), "yard": ("length", .9144),
         "kg": ("weight", 1), "kilo": ("weight", 1), "kilogram": ("weight", 1), "gram": ("weight", .001), "g": ("weight", .001),
         "pound": ("weight", .45359237), "ounce": ("weight", .028349523), "litre": ("volume", 1), "ml": ("volume", .001),
         "millilitre": ("volume", .001), "gallon": ("volume", 3.785411784), "cup": ("volume", .24),
         "hour": ("time", 3600), "minute": ("time", 60), "second": ("time", 1), "day": ("time", 86400), "week": ("time", 604800),
         "gb": ("data", 1024), "mb": ("data", 1), "tb": ("data", 1048576),
         "celsius": ("heat", 0), "fahrenheit": ("heat", 0), "centigrade": ("heat", 0)}


def _unit(word):
    word = re.sub(r"^degrees? ", "", word.lower()).replace("meter", "metre").replace("liter", "litre").replace("inches", "inch")
    return word if word in UNITS else word[:-1] if word[:-1] in UNITS else None


def parse(raw, low, digits):
    def is_(pattern, subject=low):
        return re.fullmatch(pattern, subject, re.I)
    if is_(r"(?:what(?:'s| is| apps are| windows are)|show me what(?:'s| is)|list) (?:my )?(?:open|running)(?: (?:apps|windows|now|right now))?|what do i have open"):
        return ("opened", "")
    there = is_(r"(?:switch|change|go back|bring me) (?:over )?to (?:the |my )?(.+?)(?: window| app)?|bring (?:up |back )?(?:the |my )?(.+?)(?: window)? (?:to the front|forward)")
    if there and not re.search(r"\btab\b|^(?:beginning|start|top|bottom)|full ?screen", there[1] or there[2]) and not NOT_WINDOWS.search(there[1] or there[2]):
        return ("switch", (there[1] or there[2]).lower())
    if is_(r"(?:go )?back to (?:the )?(?:previous|last) page|(?:go to )?(?:the )?previous page"):
        return ("key", "alt+left")
    end = is_(r"(?:scroll |go |jump |take me )?(?:all the way |right )?(?:to )?(?:the )?(?:very )?(top|bottom|end)(?: of (?:the |this )?(?:page|document))?")
    if end and re.search(r"\bto\b|all the way|page|document", low):
        return ("ends", "top" if end[1] == "top" else "bottom")
    zoom = is_(r"zoom (in|out)(?: (?:a )?(?:bit|little|more))?|(?:reset (?:the )?zoom|normal (?:zoom|size))|make (?:the )?(?:text|letters|words|page) (bigger|larger|smaller)")
    if zoom:
        return ("zoom", "+" if (zoom[1] == "in" or zoom[2] in ("bigger", "larger")) else "-" if zoom[1] or zoom[2] else "0")
    here = is_(r"(?:find|search(?: for)?|look for) (.+?) (?:on|in) (?:this|the) (?:page|document|file)", raw) or is_(
        r"search (?:this|the) (?:page|document) for (.+)", raw)
    if here:
        return ("find_here", here[1])
    if is_(r"(?:how much |what(?:'s| is) (?:the |my )?)?(?:free )?(?:storage|disk space|space)(?: (?:is |do i have )?(?:left|free))?(?: on (?:this|my) (?:laptop|computer|pc))?"):
        return ("computer", "space")
    if is_(r"(?:how is (?:the |my )?(?:computer|laptop|pc)(?: doing)?|(?:computer|laptop|pc|system) (?:status|health)|why is (?:the |my |this )?(?:computer|laptop|pc) (?:so )?slow"
           r"|what(?:'s| is) (?:using|slowing down) (?:the |my )?(?:memory|ram|computer|laptop|pc))"):
        return ("computer", "status")
    turn = is_(r"(?:convert |what(?:'s| is) |how much is )?(-?\d+(?:\.\d+)?) ?([a-z]+(?: [a-z]+)?) (?:in|to|into) (?:degrees? )?([a-z]+)", digits(low))
    many = is_(r"how many ([a-z]+) (?:are |is )?(?:in|are in) (-?\d+(?:\.\d+)?|an?) ?([a-z]+)", digits(low))
    if turn and _unit(turn[2]) and _unit(turn[3]):
        return ("convert", f"{turn[1]}|{_unit(turn[2])}|{_unit(turn[3])}")
    if many and _unit(many[1]) and _unit(many[3]):
        return ("convert", f"{1 if many[2] in ('a', 'an') else many[2]}|{_unit(many[3])}|{_unit(many[1])}")
    focus = is_(r"(?:start (?:a )?)?focus(?: mode| time| session)?(?: for)?(?: (\d+) (minute|min|hour)s?)?|help me focus(?: for (\d+) (minute|min|hour)s?)?", digits(low))
    if focus and low != "focus":
        n, unit = focus[1] or focus[3], focus[2] or focus[4] or "minute"
        return ("focus", str(int(n or 25) * (60 if unit == "hour" else 1)))
    fact = is_(r"(?:tell me about|who (?:is|was|were)|who(?:'s)|what (?:is|was|are|were)|what(?:'s)) (?:an? |the )?(.+)", raw)
    if fact and len(fact[1].split()) <= 5 and not NOT_FACTS.search(fact[1]) and not re.search(r"\d", fact[1]):
        return ("about", raw)
    asked = re.sub(r"\b(?:the )(?:current|present) ", "the ", facts.tidy(raw), flags=re.I)
    if is_(r"(?:who|which|what|when (?:is|was|were|did|does)|how (?:many|old|tall|high|long|far|big|large|deep|fast|heavy)) .+", asked) \
            and 4 <= len(asked.split()) <= 14 and not NOT_FACTS.search(asked):
        return ("about", asked)
    return None


def convert(number, start, end):
    """The answer in words, or None when the two do not belong together."""
    number, (kind, size), (other, into) = float(number), UNITS[start], UNITS[end]
    if kind != other:
        return None
    if kind == "heat":
        hot = start == "fahrenheit"
        value = number if hot == (end == "fahrenheit") else (number - 32) * 5 / 9 if hot else number * 9 / 5 + 32
    else:
        value = number * size / into

    def named(amount, unit):
        if kind == "heat":
            return f"degrees {unit}"
        if unit in ("km", "m", "cm", "mm", "kg", "g", "ml", "gb", "mb", "tb"):
            return unit
        unit = "foot" if unit == "feet" else unit
        return unit if amount == 1 else {"foot": "feet", "inch": "inches"}.get(unit, unit + "s")
    shown = float(f"{value:.4g}") if abs(value) < 1000 else round(value, 1)
    return f"{number:g} {named(number, start)} is {shown:g} {named(shown, end)}." if abs(shown) < 1e5 else f"{number:g} {named(number, start)} is {shown:,.0f} {named(shown, end)}."


def look_up(words):
    """(title, first sentences) from Wikipedia, or None. Only these words are sent."""
    pages = _session.get("https://en.wikipedia.org/w/api.php", timeout=4, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": words, "gsrlimit": 1, "prop": "extracts",
        "exintro": 1, "explaintext": 1, "exsentences": 2, "redirects": 1}).json().get("query", {}).get("pages", {})
    for page in pages.values():
        text = re.sub(r"\s*\([^()]*(?:\([^()]*\)[^()]*)*\)", "", " ".join(page.get("extract", "").split()))     # dates, pronunciations
        if len(text) > 30 and not text.endswith("refer to:"):
            return page["title"], text[:420]
    return None


def computer(what):
    import psutil
    free = shutil.disk_usage("C:\\")
    space = f"{free.free / 1e9:.0f} of {free.total / 1e9:.0f} gigabytes are free on your main drive."
    if what == "space":
        return space
    memory, use = psutil.virtual_memory(), psutil.cpu_percent(0.4)
    sizes = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        if p.info["memory_info"] and p.info["name"]:
            name = p.info["name"].removesuffix(".exe")
            sizes[name] = sizes.get(name, 0) + p.info["memory_info"].rss
    most = sorted(sizes, key=sizes.get, reverse=True)[:2]
    state = "is nearly full" if memory.percent > 88 else "is fine"
    return (f"The processor is {use:.0f} percent busy. Memory {state}, {memory.percent:.0f} percent used, "
            f"mostly by {' and '.join(most)}. {space}")


def run(engine, action, argument):
    """True to carry on with the next step."""
    say, desktop = engine.ui.say, engine.desktop
    if action == "switch":
        if not desktop.bring(argument):
            from .commands import EVERYDAY, similar
            name = argument if argument in desktop.apps() else similar(argument, sorted(EVERYDAY))
            if name:
                return engine._confirm(f"{name.capitalize()} is not open. Open it?", lambda: engine.queue.insert(0, ("open", name)))
            say(f"I don't see {argument} open.")
            return False
    elif action == "opened":
        names = desktop.open_names()
        if names:
            engine.ui.show("Open now", "\n".join(names))
        say(f"{len(names)} open: {', '.join(n.split(' - ')[-1][:30] for n in names[:6])}." if names else "Nothing is open.")
    elif action == "ends":
        if getattr(desktop, "writing", lambda: False)():
            say("You are in a text box, so I left the page where it is.")
            return False
        return desktop.key("ctrl+home" if argument == "top" else "ctrl+end") is not False
    elif action == "zoom":
        done = desktop.key({"+": "ctrl+plus", "-": "ctrl+-", "0": "ctrl+0"}[argument]) is not False
        if done:
            engine.undo = lambda: desktop.key({"+": "ctrl+-", "-": "ctrl+plus", "0": "ctrl+0"}[argument])
        return done
    elif action == "find_here":
        if desktop.key("ctrl+f") is False or desktop.type(argument) is False:
            return False
        return desktop.key("enter") is not False
    elif action == "computer":
        say(computer(argument))
    elif action == "convert":
        say(convert(*argument.split("|")) or "Those two can't be converted into each other.")
    elif action == "focus":
        from . import store
        minutes = int(argument)
        item = store.add_timer(minutes * 60, "focus time is over. Take a short break")
        engine.undo = lambda: store.remove_timer(item)
        say(f"Focus for {minutes} minutes. I will tell you when it is time for a break.")
    elif action == "about":
        from .commands import mentions
        topic = re.sub(r"^(?:tell me about|who(?:'s| is| was| were)|what(?:'s| is| was| are| were)) (?:an? |the )?", "", argument, flags=re.I)
        from . import store
        allowed = store.get("wikipedia", None)
        if allowed is None and not getattr(engine, "asked_wikipedia", False):       # a new place online: only with your yes
            engine.asked_wikipedia = True

            def yes():
                store.put("wikipedia", True)
                engine.queue.insert(0, ("about", argument))
            return engine._confirm("May I look things up on Wikipedia and its fact list, Wikidata? Only the words you ask about are sent.", yes)
        found = None
        try:
            known = facts.role(*office.groups()) if allowed and (office := facts.ROLE_OF.match(facts.tidy(argument))) else None
            if known:
                engine.topic = topic
                say(known)
                return True
            plain = re.match(r"(?:tell me about|who|what)(?:'s| is| was| are| were)? ", argument, re.I)
            found = look_up(topic) if allowed and plain and " of " not in topic else None
        except (requests.RequestException, ValueError, KeyError, IndexError):
            pass
        if found and (mentions(topic, found[0]) >= 0.6 or mentions(topic, found[1]) >= 0.99):
            engine.topic = topic
            say(found[1])
            return True
        try:
            known = facts.answer(argument, engine.read_fact) if allowed else None
        except (requests.RequestException, ValueError, KeyError, IndexError):
            known = None
        if known:
            engine.topic = topic
            say(known)
            return True
        if re.match(r"(?:who|when|which|how (?:many|old|tall|high|long|far|big|large|deep|fast|heavy))\b", argument, re.I):
            say("I could not find that, so I am searching Google.")     # the small model would only guess
            engine.queue.insert(0, ("search", f"google:{argument}"))
            return True
        engine.current = ("ask", argument)          # not in there: the model answers, or searches
        return engine._ask("I don't know that one.")
    return True
