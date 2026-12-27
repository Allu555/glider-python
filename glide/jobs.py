"""Several things asked in one sentence: "open YouTube, find a cooking video and play it, then make it full screen".

Split by rules, not guessed by the model. If any part is not understood the whole sentence is left to the ordinary way."""
import re

SITES = r"(?:you ?tube|google|wikipedia|amazon|google maps|maps|spotify)"
FIND = (r"(?:search(?: for)?|find(?: me)?|look(?: up| for)|google)")
VERBS = (r"(?:open|launch|start|close|click|double click|right click|press|type|write|scroll|play|go|search|find|look|google|make|turn|set|put on|pause|resume|"
         r"stop|mute|unmute|maximi[sz]e|minimi[sz]e|zoom|wait|skip|show|switch|take|read|save|increase|decrease|raise|lower|volume|"
         r"full screen|exit|copy|paste|select|summari[sz]e|fast forward|rewind)")
JOINT = re.compile(rf"(?:[,.;]?\s+(?:and\s+)?(?:then|after that|afterwards|next)[, ]+(?:and\s+)?(?:please\s+)?|[,.;]?\s+and\s+(?:please\s+)?|[,.;]\s+(?:please\s+)?|\s+)(?={VERBS}\b)", re.I)
# With nothing but a space in between, only these are certain to begin something new.
BARE = re.compile(r"^(?:find|search|then|and then|make it|turn (?:up|down|on|off|the)|scroll|wait|maximi[sz]e|minimi[sz]e)\b", re.I)
# Something to be made up, not your own words: "write a short poem about rain".
COMPOSE = re.compile(r"^(?:write|make up|compose)(?: me)? ((?:a|an|some|the|two|three)(?: (?!email |letter )\w+){0,2}? (?:poem|letter|story|paragraph|essay|e-?mail|message|application|"
                     r"joke|speech|list|notes?|lines?|sentences?|caption|wish|description)s? (?:about|on|for|to|of|asking|saying|describing) .+)$", re.I | re.S)
# What may be one step among several. Notes, messages, locking and switching off keep their own way, which asks first.
STEPS = {"open", "play", "spotify", "search", "key", "scroll", "window", "type", "compose", "volume", "louder", "brightness", "radio",
         "fullscreen", "video", "ends", "zoom", "find_here", "numbers", "click", "double", "right", "tab", "close", "close_tab", "switch",
         "screenshot", "read_page", "summarise", "time", "date", "battery", "weather", "wait"}
PAGE = {"search", "play", "scroll", "fullscreen", "video", "ends", "zoom", "find_here", "numbers", "click", "tab"}


def _clauses(text):
    """[clause, ...]. Typed words are kept whole up to "then" or "and save it"."""
    parts, begun = [], 0
    for joint in JOINT.finditer(text):
        if joint.start() < begun:
            continue
        now, after, link = text[begun:joint.start()], text[joint.end():], joint.group().strip().lower()
        if re.match(r"\s*(?:please )?(?:type|write)\b", now, re.I) and not COMPOSE.match(now.strip()) and not re.search(r"then|after", link) and not (
                link and re.match(r"(?:save (?:it|the file)|press enter)\b[ .]*(?:$|and|then|,)", after, re.I)):
            continue
        if not link and not BARE.match(after):
            continue
        parts.append(now)
        begun = joint.end()
    parts.append(text[begun:])
    return [p.strip(" ,.;") for p in parts if p.strip(" ,.;")]


def _site(word):
    word = word.lower().replace("you tube", "youtube")
    return "google maps" if word == "maps" else word


def _plain(what):
    return re.sub(r"^(?:me )?(?:a|an|some|the|any) ", "", what.strip(), flags=re.I).lower()


def _clause(text, where, before, step):
    """(steps, site). `where` is the site in front, `before` the steps so far. None if it is not understood."""
    said = text.strip().lower()
    waited = re.fullmatch(r"wait(?: for)? (?:(\d+|\w+) (second|minute)s?|a (?:bit|moment|second|minute|little))", said)
    if waited:
        from .skills import digits
        n = digits(waited[1] or "3")
        return ([("wait", str(min(120, int(n) * (60 if waited[2] == "minute" else 1))))], where) if n.isdigit() else None
    if re.fullmatch(r"save (?:it|this|the file)", said):
        return ([("key", "ctrl+s")], where) if before and before[-1][0] in ("type", "compose") else None
    found = re.fullmatch(rf"{FIND} (.+?)(?: (?:on|in) ({SITES}))?", text.strip(), re.I)
    if found and not re.search(r"\b(?:on|in) (?:this|the) page\b", said):
        site = _site(found[2]) if found[2] else where or ("youtube" if re.search(r"\b(?:videos?|songs?|music)$", said) else "google")
        what = _plain(found[1])
        if what in ("it", "this", "that") or site == "spotify":
            return None
        return [("search", f"{site}:{what}")], site
    last = before[-1] if before else ("", "")
    if last[0] == "search":
        site, query = last[1].split(":", 1)
        pick = re.fullmatch(r"(?:play|open|click|click on|start|watch) (?:it|that|one|(?:the )?(?:first|top)(?: (?:one|video|song|result|link))?)", said)
        if site == "youtube" and pick:
            before.pop()                    # the first result is what "play" finds, and quicker
            return [("play", query)], site
        if site != "youtube" and re.match(r"(?:open|click|click on) (?:the )?(?:\w+)(?: (?:one|result|link))?$", said):
            return [("numbers", "")], site  # adverts come first there: you choose
    opened = re.fullmatch(rf"(?:open|go to|launch|start) (?:up )?({SITES})(?: website| app)?", said)
    if opened:
        return [("open", _site(opened[1]))], _site(opened[1])
    play = re.fullmatch(r"play (?:a|an|some) (.+)", said)
    if play and not re.fullmatch(r"(?:music|songs?|videos?)", play[1]):
        return [("spotify" if where == "spotify" else "play", play[1])], where or "youtube"
    done = step(text)
    if not done or done[0] not in STEPS or (done[0] == "open" and len(done[1].split()) > 4):
        return None
    if done[0] == "play" and where == "spotify" and not done[1].startswith("#"):
        done = ("spotify", done[1])
    if done[0] in ("play", "spotify"):
        where = "spotify" if done[0] == "spotify" else "youtube"
    elif done[0] == "open":
        where = None
    return [done], where


def read(text, step):
    """[(action, argument), ...] when every part is clear, else None. `step` understands one plain command."""
    parts = _clauses(re.sub(r"^(?:(?:hey |ok |okay )?glide[, ]+)?(?:(?:can|could|would) you )?(?:please )?", "", text.strip(), flags=re.I))
    if not 1 < len(parts) <= 8:
        alone = parts and re.fullmatch(rf"(?:find|look for)(?: me)? (.+?\b(?:videos?|songs?|music))(?: (?:on|in) (?:my )?you ?tube)?", parts[0], re.I)
        return [("search", f"youtube:{_plain(alone[1])}")] if alone and not re.search(r"\bpage\b", parts[0], re.I) else None
    steps, where = [], None
    for part in parts:
        found = _clause(part, where, steps, step)
        if not found:
            return None
        new, where = found
        if new[0][0] in ("search", "play", "spotify") and steps and steps[-1][0] == "open" and steps[-1][1] == where:
            steps.pop()                     # searching there opens it already
        steps += new
    return steps


def begun(text):
    """Does this sound like the start of a longer job? Then it is worth listening longer than for one command."""
    parts = _clauses(text)
    return len(parts) > 1 and re.match(rf"\s*{VERBS}\b", parts[0], re.I) is not None
