"""Rules for an open conversation, where the microphone also hears things not meant for Glide."""
import re

from .commands import EVERYDAY, almost, parse
from .extras import PERSONAL
from . import store

END = re.compile(r"^(?:stop listening|good ?bye|bye(?: bye)?(?: glide)?|that(?:'s| is) all)$", re.I)
# What the recogniser tends to write when it only hears noise.
NOISE = {"", "you", "thank you", "thanks", "thanks for watching", "thank you for watching", "hello, thank you",
         "let's go", "bye", "so", "uh", "um", "okay", "the"}

THANKS = re.compile(r"^(?:(?:(?:ok|okay|all right|alright)\W+)?let's go|(?:(?:ok|okay|oh|hello|and|so|well)\W+)?(?:(?:thank you|thanks)(?: (?:very|so) much| again| all)?\W*)+)$", re.I)
QUIET = 0.2         # peaks below this are mostly the room, though a soft voice can be there too


# The words given to the recogniser as a hint: on faint audio it sometimes just repeats them.
HINT_WORDS = {"youtube", "gmail", "whatsapp", "google", "calculator", "notepad", "settings", "search", "open",
              "click", "scroll", "weather", "battery", "time", "date", "pause", "play", "screenshot", "volume",
              "spotify", "chrome", "next", "previous", "song", "a", "typing", "page", "close", "one", "two", "three", "four", "five", "hey", "glide"}
# A real request can be made of hint words alone when it starts like one: "close notepad".
STARTS = ("open", "search", "click", "scroll", "close", "play", "pause", "volume", "hey", "glide", "next", "previous")


# A request in the person's own words still has one of these; talk from a video usually does not.
ASKING = re.compile(r"\b(open|close|play|click|press|hit|tap|type|write|search|find|scroll|show|go|watch|see|hear|listen|"
                    r"want|wanna|need|put|start|stop|pause|resume|turn|make|switch|select|choose|send|save|follow|"
                    r"subscribe|like|read|get|take|give|bring|volume|mute)\b")


SAID_IN_VIDEOS = {"faster", "slower", "slow down", "speed up", "start over", "play it again", "forward", "rewind"}
# Talking to Glide rather than about something.
QUESTION = re.compile(r"^(?:who|what|why|how|when|where|which|are you|do you|can you|could you|tell me|is it|is there)\b", re.I)


def _echo(words):
    found = re.findall(r"[a-z]+", words)
    if len(found) < 2 or not set(found) <= HINT_WORDS:
        return False
    return found[0] not in STARTS or len(found) > 4 or len(set(found)) == 1 or parse(words)[0][0] == "ask"


def _bare(text):
    return text.strip().strip(".,!? ").lower()


def is_noise(text, level=1.0):
    """What the recogniser writes for room noise: thank-yous, echoes of its hint, a name on its own when quiet."""
    words = _bare(text)
    if not words:
        return False            # nothing at all: the caller decides
    songs = [s.lower() for s in store.songs()]          # these are in the hint too
    if songs and (sum(f"play {s}" in words for s in songs) > 1 or (level < QUIET and words.removeprefix("play ") in songs)):
        return True
    if re.search(r"\bclose,? open$", words):       # two words of the hint, one after the other
        return True
    if words in NOISE or THANKS.match(words) or _echo(words):
        return True
    if level < QUIET and (words in ("next one", "previous one") or says_wrong(words)):
        return True             # they are in the hint too
    return level < QUIET and words in HINT_WORDS and parse(words)[0][0] in ("ask", "number")


WRONG = {"that was wrong", "that's wrong", "that is wrong", "wrong", "you heard wrong", "you heard me wrong",
         "you got it wrong", "not that", "that's not what i said", "that was not what i said"}


def says_wrong(text):
    return _bare(text).replace("\u2019", "'") in WRONG


def ends_talk(text, level=1.0):
    return level >= 0.3 and bool(END.match(_bare(text)))        # quiet noise often comes out as "bye bye"


def worth_acting_on(text, unsure, playing=False, level=1.0):
    words = _bare(text)
    if not words or is_noise(text, level):
        return False
    steps = parse(text)
    if steps and steps[0][0] == "about":        # a question like any other: a video asks "what is love?" too
        steps = [("ask", words)]
    if not (playing or unsure) and level >= 0.3 and steps and steps[0][0] == "ask" and almost(text):
        return True         # "Minimars": Glide asks whether you meant minimize
    if playing and steps and (steps[0] == ("video", "like") or words in SAID_IN_VIDEOS or steps[0][0] == "close_tab"):
        return False        # "like this video": the video itself says so. Hold the talk key to ask for it
    if playing and steps and steps[0][0] in PERSONAL | {"focus", "opened", "computer", "convert"}:
        return False        # a video must not write in your lists or switch the computer off
    if steps and steps[0][0] == "greet":
        return True
    if steps and steps[0][0] == "ask" and len(set(re.findall(r"\w+", words))) < 2 and words not in HINT_WORDS | EVERYDAY:
        return False        # "boom", "zoom zoom zoom": noise, not a request
    asked = QUESTION.match(words) and len(words.split()) > 2 and level >= QUIET
    if steps and steps[0][0] == "ask" and not asked and not ASKING.search(words) and words not in HINT_WORDS | EVERYDAY:
        return False        # nothing in it asks for anything
    if playing and steps and steps[0][0] == "play" and "play" not in words and not steps[0][1].startswith("#"):
        return False        # "... song" out of a video: only a request when you say "play"
    # Free speech is only guessed at when it can't be a video talking or unclear chatter.
    return bool(steps) and not ((unsure or playing) and steps[0][0] == "ask")
