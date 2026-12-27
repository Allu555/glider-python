"""Turning words into steps, and names into targets. No Windows calls here."""
import difflib
import re

from . import extras, jobs, skills, writer

NUMBER_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
                "seventeen", "eighteen", "nineteen", "twenty"]

SHORTCUTS = {"copy": "ctrl+c", "paste": "ctrl+v", "cut": "ctrl+x", "undo": "ctrl+z", "redo": "ctrl+y",
             "save": "ctrl+s", "select all": "ctrl+a", "new tab": "ctrl+t", "close tab": "ctrl+w",
             "close window": "alt+f4", "go back": "alt+left"}

KEYS = {"enter": "enter", "return": "enter", "escape": "esc", "tab": "tab", "space": "space",
        "backspace": "backspace", "delete": "delete", "home": "home", "end": "end",
        "up": "up", "down": "down", "left": "left", "right": "right",
        "page up": "page up", "page down": "page down", "windows": "windows",
        **{f"f{i}": f"f{i}" for i in range(1, 13)}}

MODIFIERS = {"control": "ctrl", "ctrl": "ctrl", "alt": "alt", "shift": "shift", "windows": "windows"}

FILLER = re.compile(r"^(?:(?:no|yeah|okay|ok|so|um|uh|now|and|also|then)[,.]?\s+(?=\w{3}))?(?:(?:hey |ok |okay )?glide[, ]+)?(?:(?:can|could|would) you )?(?:please )?", re.I)

RISKY = re.compile(r"\b(send|delete|remove|erase|buy|purchase|pay|checkout|place order|uninstall|"
                   r"format|discard|empty recycle bin|shut down|restart|sign out|log out|submit|post|publish)\b",
                   re.I)


# "and" only separates steps when a command word follows it.
THEN = re.compile(r"(?:(?:,?\s+and)?,?\s+then\s+"
                  r"|,?\s+and\s+(?=(?:open|launch|close|click|press|type|scroll|search|play|go to)\b))", re.I)
MEDIA = {"pause": "play/pause media", "resume": "play/pause media", "play": "play/pause media",
         "pause video": "play/pause media", "pause the video": "play/pause media", "play the video": "play/pause media",
         "pause music": "play/pause media", "stop the video": "play/pause media", "next song": "next track",
         "next track": "next track", "previous song": "previous track", "mute": "volume mute", "unmute": "volume mute",
         "volume up": "volume up", "volume down": "volume down", "exit full screen": "esc"}
ANY_MUSIC = re.compile(r"^(?:(?:me |us )?(?:some|any|a|the) )?(?:music|song|songs)$")
ORDINALS = {"first": 1, "1st": 1, "top": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
            "forth": 4, "fifth": 5, "5th": 5, "sixth": 6, "6th": 6, "seventh": 7, "7th": 7, "eighth": 8, "8th": 8,
            "ninth": 9, "9th": 9, "tenth": 10, "10th": 10, "last": -1}
THING = r"(?:song|video|one|music|result|track)"
WHICH = "|".join(ORDINALS)
NUMBERED = "|".join([r"\d+", *NUMBER_WORDS[1:]])
# "the second song", "fourth one", "song number three", "video 5"
NTH = re.compile(rf"^(?:the |that )?(?:(?P<word>{WHICH})(?: {THING})?|{THING} (?:number )?(?P<after>{NUMBERED})|"
                 rf"number (?P<only>{NUMBERED}) {THING})(?: (?:on|in|from|of) .*)?$")


# What the recogniser writes for a number said on its own.
SOUNDS = {"for": 4, "fore": 4, "to": 2, "too": 2, "won": 1, "ate": 8, "tree": 3, "free": 3, "fife": 5, "sex": 6}
AROUND = {"click", "number", "the", "please", "option", "select", "choose", "on", "it", "is"}


def choice_number(text):
    """(number, sure) in answer to "say a number", else None."""
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in AROUND]
    if len(words) > 1 and words[-1] == "one":           # "the fourth one"
        words.pop()

    def value(word):
        if word.isdigit():
            return int(word)
        if word in NUMBER_WORDS:
            return NUMBER_WORDS.index(word)
        return ORDINALS.get(word) if word != "last" else None
    if len(words) == 1 and (value(words[0]) or SOUNDS.get(words[0])):
        return value(words[0]) or SOUNDS[words[0]], True
    if 1 <= len(words) <= 2:                            # "perf, for", "Fortnite": a guess, to be asked about
        last = words[-1]
        guess = value(last) or SOUNDS.get(last) or (4 if last.startswith(("fort", "forth")) else None)
        if guess:
            return guess, False
    return None


def nth(text):
    """Which item on screen is meant: '#2', '#-1' for the last; None if it is not said that way."""
    found = NTH.match(text)
    if not found:
        return None
    if found["word"]:
        return f"#{ORDINALS[found['word']]}"
    return f"#{_number(found['after'] or found['only'])}"


NAMED = re.compile(r"^(?:the |that )?(?:song|video) (?:called |named )?|(?<=.) (?:song|video)$")
VERB = re.compile(r"\b(?:click|play|open|scroll|close|minimi[sz]e|maximi[sz]e)\b", re.I)
COMMANDS_AFTER_TYPING = {"play", "search", "open", "click", "double", "right", "key", "scroll", "numbers"}


def is_weak(query, name):
    """True when a match rests on spelling similarity only."""
    q, n = _normal(query), _normal(name)
    return q != n and not re.search(rf"\b{re.escape(q)}", n) and not (" " in q and set(q.split()) <= set(n.split()))


def is_risky(name):
    return bool(RISKY.search(name))


def _number(text):
    text = re.sub(r"^number ", "", text)
    if text.isdigit():
        return text
    if text in NUMBER_WORDS:
        return str(NUMBER_WORDS.index(text))
    return None


def _keys(text):
    """'control s' -> 'ctrl+s'; None if the words are not all keys."""
    if text in KEYS:
        return KEYS[text]
    words = re.split(r"[ +]+", text)
    *mods, last = words
    if mods and all(m in MODIFIERS for m in mods) and (last in KEYS or len(last) == 1):
        return "+".join([MODIFIERS[m] for m in mods] + [KEYS.get(last, last)])
    return None


# Words that make "... song" a remark about a song, not the name of one.
CHATTER = {"is", "was", "this", "that", "a", "an", "my", "it", "its", "it's", "that's", "like", "love", "nice",
           "good", "best", "great", "new", "our", "what", "which", "bloody", "same",
           "first", "second", "third", "next", "sing", "want", "find", "show", "some", "any"}


def _tab(text):
    """Tabs of the browser, by their place."""
    if re.match(r"^(?:go to |open |switch to |show )?(?:the )?next tab$", text):
        return ("key", "ctrl+tab")
    if re.match(r"^(?:go to |go back to |open |switch to |show )?(?:the )?(?:previous|last used) tab$", text):
        return ("key", "ctrl+shift+tab")
    found = re.match(rf"^(?P<verb>close|go to|open|switch to|show|select|click)(?: on)? (?:the )?(?:tab (?:number )?(?P<a>{NUMBERED})|"
                     rf"(?P<b>{WHICH}) tab|number (?P<c>{NUMBERED}) tab)$", text)
    if not found:                       # "close number two" can only be a tab
        found = re.match(rf"^(?P<verb>close) (?:the )?number (?P<a>{NUMBERED})(?P<b>)(?P<c>)$", text)
    if not found:
        return None
    place = ORDINALS[found["b"]] if found["b"] else int(_number(found["a"] or found["c"]))
    return ("close_tab" if found["verb"] == "close" else "tab", str(place))


def _video(text):
    """Inside a YouTube video: skipping, captions, speed. `text` has its numbers as digits."""
    jump = re.match(r"^(?:(?P<on>skip|skip (?:forward|ahead)|(?:go|jump|move) (?:forward|ahead)|fast forward|forward)|"
                    r"(?P<back>rewind|skip back|(?:go|jump|move) back|back))(?: (?:the |this )?video)?(?: by)?"
                    r"(?: (?P<n>\d+|an?|half a) (?P<unit>second|sec|minute|min)s?)?$", text)
    if jump and (jump["n"] or text in ("rewind", "fast forward", "skip forward", "skip ahead", "skip back", "rewind the video")):
        n = {"a": 1, "an": 1, "half a": 0.5}.get(jump["n"]) or int(jump["n"] or 10)
        return ("video", f"{'+' if jump['on'] else '-'}{int(n * (60 if (jump['unit'] or '').startswith('min') else 1))}")
    for pattern, what in ((r"skip (?:the |this |that )?(?:ads?|advert(?:isement)?s?|add)", "ad"),
                          (r"(?:(?:turn|switch) (?:on|off) |show |hide )?(?:the )?(?:captions?|subtitles?)(?: on| off)?", "captions"),
                          (r"(?:play (?:it |the video )?faster|speed (?:it |the video )?up|speed up the video|faster)", "faster"),
                          (r"(?:play (?:it |the video )?slower|slow (?:it |the video )?down|slow down the video|slower)", "slower"),
                          (r"like (?:this|the) video", "like"),
                          (r"(?:replay|play (?:it|the video) again|start (?:over|the video again|from the (?:beginning|start))|"
                           r"(?:go|back) to the (?:beginning|start))(?: (?:of )?(?:the|this) video)?", "start")):
        if re.match(rf"^{pattern}$", text):
            return ("video", what)
    return None


def _step(raw):
    raw = FILLER.sub("", raw.strip()).strip()
    raw = re.sub(r"^(open|play|close|search|click)[,.]+ +(?!.*,)", r"\1 ", raw, flags=re.I)      # a pause while speaking
    composed = jobs.COMPOSE.match(raw)
    if composed:
        return ("compose", composed[1].rstrip(" ."))
    typed = re.match(r"^(?:type|write)\s+(.+)$", raw, re.I | re.S)
    if typed:
        return ("type", typed.group(1))
    skill = skills.parse(raw)
    if skill:
        return skill
    text = re.sub(r"\s+", " ", raw.lower().replace("-", " ")).strip(" .,!?")
    text = re.sub(r"(?: for me)?(?: please)?$", "", text)
    text = re.sub(r"^(?:fire up|bring up|pull up) ", "open ", text)
    text = re.sub(r"^put on ", "play ", text)
    if not text:
        return None
    if text in ("yes", "yeah", "yep", "confirm", "do it", "go ahead", "correct", "that's right"):
        return ("yes", "")
    if text in ("no", "stop", "stop it", "top", "cancel", "never mind", "nevermind", "no need", "don't"):
        return ("stop", "")
    greeted = re.match(r"^(?:(hello|hi|hey|good (?:morning|afternoon|evening|night))\b.*|(how are you).*|"
                       r"(thanks|thank you).*)$", text)
    more = re.match(r"^(?:hello|hi|hey)[, ]+(?:there[, ]+)?(?=(?:click|open|close|play|scroll|search|show|go|pause|maximi[sz]e|minimi[sz]e|volume)\b)(.+)$", raw, re.I)
    if more:                            # "Hello, click the second one"
        return _step(more[1])
    if greeted:
        return ("greet", "thanks" if greeted.group(3) else "how" if "how are you" in text else "hello")
    if re.match(r"^(?:show(?: me)? )?(?:the |all |all the )?(?:numbers?|buttons)(?: again)?$", text) and text not in ("number", "buttons", "the number", "the buttons"):
        return ("numbers", "")
    if _number(text) is not None:
        return ("number", _number(text))
    if re.match(r"^(?:(?:make|put) (?:it|this|that|(?:the )?(?:video|movie))(?: in| on| into| to)? |(?:go|open|enter|turn on)(?: in| to| into)? )?(?:a |the )?"
                r"full ?screen(?: mode)?$", text):
        return ("fullscreen", "")
    if re.match(r"^(?:exit|leave|close|stop|end|turn off|get out of|come out of) (?:the )?full ?screen(?: mode)?$", text):
        return ("key", "esc")
    if re.match(r"^(?:make|get|put) (?:it|this|(?:the |this |that )?(?:video|screen|movie)s?) (?:back to )?(?:small|smaller|little|normal|tiny)(?: again)?$"
                r"|^(?:small|normal) (?:screen|video)$|^(?:minimi[sz]e|shrink) (?:the |this )?video$", text):
        return ("video", "small")
    if re.match(r"^make (?:it|this|(?:the |this |that )?(?:video|movie)) (?:big|bigger|large|larger)$", text):
        return ("fullscreen", "")
    tabbed = _tab(text) or _video(skills.digits(text))
    if tabbed:
        return tabbed
    spotify = re.match(r"^play (.+?) (?:on|in|using|with|from) (?:my |the )?spotify$", text)
    if spotify:
        return ("spotify", spotify.group(1))
    sound = re.match(r"^(minimi[sz]e|maximi[sz]e|(?:turn |put )?down|(?:turn |put )?up) (?:the |my )?(?:audio|sound|volume|music)$", text)
    if sound and not text.startswith(("turn", "put")):          # not a window: "minimise the audio"
        return ("volume", "+" if sound.group(1).startswith(("max", "up")) else "-")
    louder = re.match(r"^(?:turn up|increase|raise|turn down|decrease|reduce|lower) (?:the |my )?(?:volume|sound|audio|music)$"
                      r"|^turn (?:the |my )?(?:volume|sound|audio|music) (?:up|down)$", text)
    if louder:
        return ("key", "volume up" if re.match(r"turn up|increase|raise|turn .* up$", text) else "volume down")
    if text in ("make it quiet", "be quiet", "silence", "shut up"):
        return ("key", "volume mute")
    if text in MEDIA:
        return ("key", MEDIA[text])
    if re.match(r"^(?:play )?(?:the )?next(?: (?:one|song|video|track))?(?: please)?$", text):
        return ("key", "next track")
    if re.match(r"^(?:play )?(?:the )?previous(?: (?:one|song|video|track))?$", text):
        return ("key", "previous track")
    played = re.match(r"^play (.+?)(?: (?:on|in) (?:that |this |the |my )?youtube)?$", text)
    if played:
        what = played.group(1)
        if nth(what):
            return ("play", nth(what))      # one that is already on the page
        if ANY_MUSIC.match(what):
            return ("play", "popular songs")
        return ("play", NAMED.sub("", what) or what)
    if text in SHORTCUTS:
        return ("key", SHORTCUTS[text])
    text = re.sub(r"^(?:clause|claws|clothes|closed) ", "close ", text)
    text = re.sub(r"^(?:the )?(.+?) is closed$", r"close \1", text)
    closed = re.match(r"^(?:close|quit|exit) (?:all )?(?:the |my )?(.+?)(?: app| window)?$", text)
    if closed:
        what = closed.group(1)
        if what == "tab":
            return ("key", "ctrl+w")
        return ("key", "alt+f4") if what in ("this", "it", "that", "window") else ("close", what)
    text = re.sub(r"\bnot(?:e )?pad(s?)\b", r"notepad\1", text)
    scroll = re.match(r"^(?:(?:scroll|swipe)(?: the page| page| it)?(?: to)?(?: the)?|go|move) (up|down|top|bottom)\b", text)
    if scroll:
        return ("scroll", "up" if scroll.group(1) in ("up", "top") else "down")
    if text in ("scroll", "scroll the page", "scroll page"):
        return ("scroll", "down")
    sized = re.match(r"^(minimi[sz]e|maximi[sz]e|restore)\b(?: (?:the |this |my )?(.*?))?(?: window| screen| app| tab)?$", text)
    if sized:
        verb = {"min": "minimize", "max": "maximize", "res": "restore"}[sized.group(1)[:3]]
        what = sized.group(2) or ""
        what = "" if what in ("this", "it", "window", "screen", "page", "input", "browser", "that") else what
        return ("window", f"{verb}:{what}")
    if text in ("show desktop", "show the desktop", "go to desktop", "minimize all", "minimise all"):
        return ("key", "windows+d")
    text = re.sub(r"\byou tube\b", "youtube", text)
    searched = re.match(r"^(?:search|google)(?: for)? (.+?)(?: (?:on|in) (youtube|google))?$", text)
    if searched:
        where = searched.group(2) or "google"
        return ("search", f"{where}:{searched.group(1)}")
    opened = re.match(r"^(?:open|launch|start|go to) (?:the |my )?(.+?)(?: app| website)?$", text)
    if opened:
        return ("open", opened.group(1))
    click = re.match(r"^(double click|right click|click on|click|press|tap|select|hit)(?: on)? (.+)$", text)
    if click:
        verb, target = click.groups()
        if verb in ("press", "hit") and _keys(target):
            return ("key", _keys(target))
        target = re.sub(r"^the ", "", target)
        if target in ("this", "here", "it", "that", "this one", "that one"):
            return ("click", "#here")               # wherever the mouse is
        if nth(target):
            return ("play", nth(target))
        target = NAMED.sub("", target) or target
        target = re.sub(r" (button|link|tab|icon|checkbox|menu)$", "", target)
        return ({"double click": "double", "right click": "right"}.get(verb, "click"), target)
    if nth(text) and re.search(THING, text):       # just "the third video"
        return ("play", nth(text))
    titled = re.match(r"^(?:the )?song (?:called |named )?(.+)$", text)
    if titled and not set(titled.group(1).split()) & CHATTER:
        return ("play", titled.group(1) + " song")
    named = re.match(r"^(?:the )?((?:\S+ ){1,4})songs?$", text)      # just the name: "tragedy song"
    if named and not set(named.group(1).split()) & CHATTER:
        return ("play", text)
    return ("ask", text)


def spoken(step):
    """A parsed step back into words."""
    action, argument = step
    if action == "ask":
        return argument
    if action == "search":
        where, query = argument.split(":", 1)
        return f"search {query} on {where}"
    if action == "fullscreen":
        return "full screen"
    if action == "play":
        return f"play video number {argument[1:]}" if argument.startswith("#") else f"play {argument}"
    if action == "spotify":
        return f"play {argument} on spotify"
    if action == "window":
        return argument.replace(":", " ")
    if action in ("tab", "close_tab"):
        return f"{'close' if action == 'close_tab' else 'go to'} tab {argument}"
    verb = {"double": "double click", "right": "right click", "key": "press"}.get(action, action)
    return f"{verb} {argument}"


# Short commands that mishearing garbles. All harmless, as a near match runs without asking.
SHORT = ("minimize", "volume up", "volume down", "next one", "previous one", "scroll down", "scroll up", "maximize", "what time is it",
         "minimize this window")


# Misheard often, but asked about before anything is done.
ASKED = ("make the video small", "full screen", "exit full screen", "show numbers", "go back", "close tab", "take a screenshot")


HEARD_AS = {"maxi base": "maximize", "back to mice": "maximize", "maxi mice": "maximize", "optimize": "maximize", "optimise": "maximize"}      # from the log


def almost(text):
    """What was probably meant, to be asked about: "Rolls, YouTube" -> close youtube. None if nothing is near."""
    said = _normal(text)
    if len(said.replace(" ", "")) < 6 or len(said.split()) > 5:
        return None
    if said in HEARD_AS:
        return HEARD_AS[said]
    if len(said.split()) == 1:
        return nearest(text, sure=0.7)
    names = [n for n in sorted(EVERYDAY) if n in said.split()]
    if names and len(said.split()) == 2 and said.split()[1] == names[0] and not said.split()[0].endswith("ing"):     # the name is certain; only the verb is not
        verb = max(("open", "close"), key=lambda v: similarity(said.split()[0], v))
        return f"{verb} {names[0]}" if similarity(said.split()[0], verb) >= 0.3 else None
    best = max((*SHORT, *ASKED), key=lambda c: similarity(text, c))
    return best if similarity(text, best) >= 0.7 else None


def nearest(text, sure=0.8):
    """The short command `text` sounds almost exactly like, or None: "next to one", "volume app"."""
    said = _normal(text).replace(" ", "")
    if len(said) < 6 or len(text.split()) > 5:
        return None

    def score(command):
        meant = _normal(command).replace(" ", "")
        return (difflib.SequenceMatcher(None, said, meant).ratio()
                + difflib.SequenceMatcher(None, _sound(said), _sound(meant)).ratio()) / 2
    best = max(SHORT, key=score)
    return best if score(best) >= sure else None


# The sentence is not over: "remind me every day", "search", "open the".
_OPEN_END = re.compile(r"(?:\b(?:to|at|for|and|then|the|a|an|my|with|of|every|from|about|called|every ?day|"
                       r"every (?:morning|evening|night|week|(?:mon|tues|wednes|thurs|fri|satur|sun)day))"
                       r"|^(?:please )?(?:remind me.*|search(?: youtube| google)?|open|type|write|add|put|note down|take a note|message|"
                       r"set (?:a |the |an )?(?:timer|alarm|reminder|volume|brightness)|translate|weather in|"
                       r"how do (?:you|i) say(?: \S+){0,3}))$")


def unfinished(text):
    """Does this sound cut off, so that it is worth waiting for the rest?"""
    words = re.sub(r"\s+", " ", text.lower()).strip(" .,!?")
    if not words or not _OPEN_END.search(words) or re.match(r"(?:what|who|when|where|why)\b", words):
        return False
    if words.startswith("remind me"):           # "remind me at 5" can stand alone, but usually goes on
        steps = parse(text)
        if re.fullmatch(r"remind me (?:every ?\w+|daily)(?: at [\w: .']+)?", words) and " to " not in words:
            return True
        return steps[0][0] == "ask" or steps[0][1].endswith("|") or words.endswith((" to", " and", " at"))
    if words.startswith("how do"):
        return " in " not in words
    return True


def best_song(heard, songs, sure=0.7):
    """The song from your own list that this sounds like, or None."""
    def plain(name):
        return re.sub(r"\b(?:song|songs|the|play|it)\b", " ", _normal(name)).replace(" ", "")
    said = plain(heard)
    if len(said) < 4 or not songs:
        return None

    def score(name):
        meant = plain(name)
        return (difflib.SequenceMatcher(None, said, meant).ratio()
                + difflib.SequenceMatcher(None, _sound(said), _sound(meant)).ratio()) / 2 if meant else 0
    best = max(songs, key=score)
    return best if score(best) >= sure else None


# Safe to do as a second command after a comma.
QUICK = {"scroll", "window", "louder", "volume", "brightness"}


def _comma(text):
    """"search lofi, make it louder" -> both, when the last part is a whole small command."""
    parts = [_step(p) for p in text.split(",")]
    if len(parts) > 1 and all(p and p[0] in QUICK | {"fullscreen", "numbers", "video"} for p in parts):
        return parts
    first, comma, last = text.rpartition(",")
    if not comma or not re.match(r"^\s*(?:please )?(?:search|play|open|put on)\b", first, re.I):
        return None
    step = _step(last) if last.strip() else None
    if step and (step[0] in QUICK | {"fullscreen", "video"} or (step[0] == "key" and step[1] in set(MEDIA.values()) and last.strip(" .!?").lower() != "play")):
        return [*parse(first), step]
    return None


SEVERAL = {"volume up", "volume down", "next track", "previous track", "ctrl+tab", "ctrl+shift+tab", "alt+left", "alt+right"}
TIMES = re.compile(r"[, ]+(?:(twice)|(?:for )?(\w+) times)[.!?]?$", re.I)


def _repeated(text):
    """"scroll down three times" -> that step, three times over."""
    found = TIMES.search(text)
    if not found:
        return None
    count = 2 if found[1] else _number(skills.digits(found[2].lower()))
    step = _step(text[:found.start()])
    if step and count and 1 <= int(count) <= 10 and (step[0] in QUICK - {"window"} | {"zoom"} or step[0] == "key" and step[1] in SEVERAL):
        return [step] * int(count)
    return None


def _all_clear(text):
    """"Volume up. Volume up." or "Pause. Scroll down.": each is a command, so do each."""
    parts = [p for p in re.split(r"(?<=[a-z]{2})[.?!]\s+", text.strip()) if p.strip()]
    if not 2 <= len(parts) <= 4 or re.match(r"^\s*(?:please )?(?:type|write)\s", text, re.I):
        return None
    steps = [_step(p) for p in parts]
    if not all(s and s[0] not in ("ask", "greet", "yes", "stop", "number", "type") for s in steps):
        return None
    out = []
    for step in steps:          # the recogniser sometimes writes a sentence twice: once is enough, unless twice does more
        if not out or step != out[-1] or step[0] in QUICK - {"window"} or step[1] in ("volume up", "volume down", "next track", "previous track"):
            out.append(step)
    return out


def _sentences(text):
    """"That's all. Volume up." -> the command only, when the rest is just a few words of talk."""
    parts = [p for p in re.split(r"(?<![ .]Mr)(?<![ .]Dr)(?<![ .]Ms)(?<![ .]St)(?<!Mrs)(?<!\.m)[.?!]\s+", text.strip()) if p.strip()]
    if len(parts) < 2 or re.match(r"^\s*(?:please )?(?:type|write)\s", text, re.I):
        return None
    steps = [_step(p) for p in parts]
    talk = [not s or s[0] in ("ask", "greet") for s in steps]
    if not any(talk) or all(talk) or any(s and s[0] in ("yes", "stop", "number") for s in steps):
        return None
    if any(t and len(p.split()) > 3 for t, p in zip(talk, parts)):
        return None
    return ". ".join(p for t, p in zip(talk, parts) if not t)


def _writing(text):
    """"open notepad, write a poem about rain, then maximize it": what is to be written, and what comes after."""
    for joint in reversed(list(re.finditer(r",? (?:and )?(?:then|after that),? (?!(?:write|save (?:it|this|the file))\b)", text, re.I))):
        written, after = writer.read(text[:joint.start()]), parse(text[joint.end():])
        if written and after and all(action in jobs.STEPS for action, _ in after):
            return [written, *after]
    written = writer.read(text)
    return [written] if written else None


def parse(text):
    """A sentence -> list of (action, argument). 'then' separates steps, except inside typed text."""
    whole = skills.parse(text)
    if whole and (whole[0] in ("note", "timer", "alarm", "message") or whole[0] in extras.WHOLE):      # your own words: "and", "then" stay in them
        return [whole]
    listed = [skills.parse(part) for part in text.split(",")]      # "read this page, summarise this page"
    if len(listed) > 1 and all(listed):
        return listed
    written = _writing(text)
    if written:
        return written
    two = _repeated(text) or _all_clear(text) or jobs.read(text, _step) or _comma(text)
    if two:
        return two
    steps, rest = [], (_sentences(text) or text).strip()
    while rest:
        # "and" inside typed text is just a word.
        typing = re.match(r"^\s*(?:please )?(?:type|write)\s", rest, re.I)
        part, tail = rest, ""
        for joint in THEN.finditer(rest):
            if typing and "then" not in joint.group().lower():
                continue
            after = rest[joint.end():]
            # Inside typed text, "then" only splits when a clear command follows it.
            following = _step(THEN.split(after)[0])
            if not typing or (following and following[0] in COMMANDS_AFTER_TYPING):
                part, tail = rest[:joint.start()], after
                break
        rest = tail
        step = _step(part)
        if step and step[0] == "ask":       # "TV, click on the first song": start at the command word
            verb = VERB.search(part)
            if verb and len(part[:verb.start()].split()) <= 4:
                later = _step(part[verb.start():])
                step = later if later and later[0] != "ask" else step
        if step:
            # "open youtube and play X" is one job: playing already opens YouTube.
            if step[0] == "play" and steps and steps[-1] == ("open", "youtube"):
                steps.pop()
            if step[0] == "play" and steps and steps[-1] == ("open", "spotify"):
                steps.pop()
                step = ("spotify", step[1])
            steps.append(step)
    return steps


def _normal(name):
    words = re.sub(r"[^a-z0-9]+", " ", name.lower()).split()
    return " ".join(str(NUMBER_WORDS.index(w)) if w in NUMBER_WORDS else w for w in words)


SMALL_WORDS = {"the", "a", "an", "of", "on", "in", "to", "and", "song", "video", "one", "by", "from", "am", "is", "it"}


def mentions(query, name):
    """How much of what was said appears in a longer name: 1.0 is every word."""
    said = [w for w in _normal(query).split() if w not in SMALL_WORDS and len(w) > 1]
    words = _normal(name).split()
    if not said:
        return 0.0
    found = sum(any(w == n or (len(w) > 3 and difflib.SequenceMatcher(None, w, n).ratio() >= 0.8)
                    for n in words) for w in said)
    return found / len(said)


def _sound(word):
    """Roughly how a word sounds: accents mostly change vowels and a few near-identical consonants."""
    word = word.replace("ph", "f").replace("ck", "k").replace("c", "k").replace("q", "k")
    word = word.translate(str.maketrans("zvdbgj", "swtpkk"))
    return word[:1] + re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh]", "", word[1:]))


def similarity(heard, name):
    """0 to 1: spelling and sound together."""
    a, b = _normal(heard).replace(" ", ""), _normal(name).replace(" ", "")
    return (difflib.SequenceMatcher(None, a, b).ratio() + difflib.SequenceMatcher(None, _sound(a), _sound(b)).ratio()) / 2


def sounds_same(query, name):
    """"yootoob" and "youtube": sure enough to open without asking."""
    said, meant = _sound(_normal(query).replace(" ", "")), _sound(_normal(name).replace(" ", ""))
    return len(said) >= 3 and said == meant


# Asked for so often that a rougher match is worth asking about.
EVERYDAY = {"youtube", "spotify", "whatsapp", "gmail", "calculator", "notepad", "settings", "chrome", "brave", "instagram"}


def similar(query, names):
    """The name that was probably meant, to be asked about and never acted on unasked; None if no good one."""
    said = _normal(query).replace(" ", "")
    best, found = 0.0, None
    for name in names:
        words = _normal(name).split()
        for part in {"".join(words), *(w for w in words if len(w) > 3)}:
            if len(said) < 3 or not part:
                continue
            spelled = difflib.SequenceMatcher(None, said, part).ratio()
            heard = difflib.SequenceMatcher(None, _sound(said), _sound(part)).ratio()
            score = (spelled + heard) / 2 - (0 if part == "".join(words) else 0.05)    # a whole name wins
            score += 0.12 if name in EVERYDAY else 0
            if score > best:
                best, found = score, name
    return found if best >= 0.72 else None


def match(query, names):
    """Indexes of the best matching names. More than one means Glide must ask which."""
    q = _normal(query)
    if not q:
        return []
    normal = [_normal(n) for n in names]
    exact = [i for i, n in enumerate(normal) if n == q]
    if exact:
        return exact
    partial = [i for i, n in enumerate(normal) if re.search(rf"\b{re.escape(q)}", n)]
    if partial:
        return partial
    share = [mentions(query, n) for n in names]
    if max(share, default=0) >= 0.75:
        return [share.index(max(share))]            # the first (topmost) of the best ones
    # "sevn" must be compared with "seven", not only with the digit it was turned into.
    said = query.lower().strip()
    scores = [max(difflib.SequenceMatcher(None, q, n).ratio(),
                  difflib.SequenceMatcher(None, said, raw.lower()).ratio()) for n, raw in zip(normal, names)]
    best = max(scores, default=0)
    return [i for i, s in enumerate(scores) if s == best] if best >= 0.8 else []
