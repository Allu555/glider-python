"""Answers looked up, not remembered: who holds an office today, capitals, birthdays, and what Wikipedia says.

Only the words of the question are sent, to Wikipedia and to Wikidata, its list of facts."""
import datetime
import re
import time

import requests

_session = requests.Session()
_session.headers["User-Agent"] = "voice-assistant/1.0"
WIKIDATA, WIKIPEDIA = "https://www.wikidata.org/w/api.php", "https://en.wikipedia.org/w/api.php"
ROLES = {"capital": "P36", "capital city": "P36", "currency": "P38", "official language": "P37", "official languages": "P37",
         "population": "P1082", "prime minister": "P6", "chief minister": "P6", "cm": "P6", "pm": "P6", "mayor": "P6",
         "president": "P35", "king": "P35", "queen": "P35", "ceo": "P169", "chief executive": "P169", "founder": "P112",
         "founders": "P112", "author": "P50", "writer": "P50", "director": "P57", "wife": "P26", "husband": "P26"}
PLACES = {"uk": "United Kingdom", "britain": "United Kingdom", "england": "United Kingdom", "us": "United States", "usa": "United States",
          "america": "United States", "united states of america": "United States", "uae": "United Arab Emirates"}
LONGER = {"cm": "chief minister", "pm": "prime minister", "ceo": "CEO"}
ROLE_OF = re.compile(r"^(?:who|what|which)(?:'s| is| are| was)? (?:the )?(?:current |present )?(.+?) of (?:the )?(.+)$", re.I)
BORN = re.compile(r"^(?:how old is|when (?:was|is) (.+?)(?:'s birthday| born)$|what(?:'s| is) the age of) ?(.*)$", re.I)


def tidy(question):
    question = " ".join(question.split()).strip(" .?!")
    return re.sub(r"(?:,? (?:right now|now|currently|at present|today|please))+$", "", question, flags=re.I)


_known = {}         # what was fetched in the last hour: asking twice should not bother them twice


def _get(url, **asked):
    key = (url, *sorted(asked.items()))
    if key in _known and time.monotonic() - _known[key][0] < 3600:
        return _known[key][1]
    if len(_known) > 200:
        _known.clear()
    answer = _session.get(url, timeout=4, params={"format": "json", **asked})
    answer.raise_for_status()
    _known[key] = time.monotonic(), answer.json()
    return _known[key][1]


def _item(name):
    found = _get(WIKIDATA, action="wbsearchentities", search=name, language="en", limit=1).get("search")
    return (found[0]["id"], found[0].get("label", name)) if found else (None, name)


def now_true(claims):
    """The claims that hold today: the preferred ones, or else those that have not ended."""
    good = [c for c in claims if c["rank"] != "deprecated" and "datavalue" in c["mainsnak"]]
    chosen = [c for c in good if c["rank"] == "preferred"] or good
    return [c for c in chosen if "P582" not in c.get("qualifiers", {})]


def _claims(item, fact):
    return now_true(_get(WIKIDATA, action="wbgetclaims", entity=item, property=fact)["claims"].get(fact, []))


def _names(claims):
    ids = [c["mainsnak"]["datavalue"]["value"]["id"] for c in claims][:4]
    known = _get(WIKIDATA, action="wbgetentities", ids="|".join(ids), props="labels", languages="en")["entities"]
    return [known[i]["labels"]["en"]["value"] for i in ids if "en" in known[i].get("labels", {})]


def _since(claim):
    start = claim.get("qualifiers", {}).get("P580")
    when = start and start[0].get("datavalue", {}).get("value", {})
    if not when or when.get("precision", 0) < 10:
        return ""
    return datetime.date(int(when["time"][1:5]), int(when["time"][6:8]), 1).strftime(", since %B %Y")


def _listed(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def role(what, place):
    """"chief minister", "Kerala" -> a sentence, or None."""
    what, place = what.lower(), PLACES.get(place.lower(), place)
    fact = ROLES.get(what)
    shown = LONGER.get(what, what)
    item, label = _item(place) if fact else (None, place)
    claims = _claims(item, fact) if item else []
    if not claims and fact in (None, "P35", "P6"):       # an office of its own: "finance minister of India"
        office, name = _item(f"{shown} of {place}")
        if not office or name.lower() != f"{shown} of {place}".lower():
            return None
        claims, label = _claims(office, "P1308"), place
        if not claims:
            return None
        fact = "P1308"
    if not claims:
        return None
    if fact == "P1082":
        return f"The population of {label} is about {round(float(claims[-1]['mainsnak']['datavalue']['value']['amount'])):,}."
    names = _names(claims)
    if not names or (fact in ("P6", "P35", "P1308") and len(names) > 1):    # two at once: the list is not up to date
        return None
    joined = _listed(names)
    since = _since(claims[0]) if fact in ("P6", "P35", "P1308", "P169") else ""
    place = label if fact != "P1308" else place
    place = f"the {place}" if place.startswith("United ") else place
    return f"The {shown} of {place} {'are' if len(names) > 1 else 'is'} {joined}{since}."


def born(name):
    item, label = _item(name)
    claims = _claims(item, "P569") if item else []
    if not claims:
        return None
    value = claims[0]["mainsnak"]["datavalue"]["value"]
    if value["precision"] < 11 or value["time"][0] != "+":
        return None
    day = datetime.date.fromisoformat(value["time"][1:11])
    said = f"{label} was born on {day.day} {day.strftime('%B %Y')}"
    if _claims(item, "P570"):
        return said + "."
    today = datetime.date.today()
    return f"{said} and is {today.year - day.year - ((today.month, today.day) < (day.month, day.day))} years old."


def passages(question, count=3):
    """[(title, opening text)] of the Wikipedia pages that fit best."""
    pages = _get(WIKIPEDIA, action="query", generator="search", gsrsearch=question, gsrlimit=count, prop="extracts", exintro=1,
                 explaintext=1, exlimit=count, redirects=1).get("query", {}).get("pages", {}).values()
    return [(p["title"], " ".join(p.get("extract", "").split())[:1500]) for p in sorted(pages, key=lambda p: p["index"]) if p.get("extract")]


def answer(question, read):
    """A sentence, or None. `read(question, text)` finds the answer in a text, "" if it is not there."""
    question = tidy(question)
    asked = ROLE_OF.match(question)
    if asked:
        found = role(asked[1], asked[2])
        if found:
            return found
    age = BORN.match(question)
    if age and (age[1] or age[2]):
        found = born(age[1] or age[2])
        if found:
            return found
    texts = passages(question)
    return read(question, "\n\n".join(f"{title}: {text}" for title, text in texts)) or None if texts else None
