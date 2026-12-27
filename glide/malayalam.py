"""Malayalam, through Google's free web recogniser and translator. Only used when you switch it on:
what you say (and Glide's reply) is then sent to Google."""
import functools
import re

import requests

SCRIPT = re.compile("[\u0d00-\u0d7f]")
_session = requests.Session()


@functools.lru_cache(maxsize=300)          # Glide says many things again and again
def translate(text, source, target):
    reply = _session.get("https://translate.googleapis.com/translate_a/single", timeout=6,
                         params={"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text})
    reply.raise_for_status()
    return "".join(part[0] for part in reply.json()[0])


def recognise(pcm, rate):
    """(what was heard, the same in English) from 16-bit mono sound; ('', '') if nothing was made out."""
    import speech_recognition as sr
    try:
        heard = sr.Recognizer().recognize_google(sr.AudioData(pcm, rate, 2), language="ml-IN")
    except sr.UnknownValueError:
        return "", ""
    return heard, translate(heard, "ml", "en") if SCRIPT.search(heard) else heard
