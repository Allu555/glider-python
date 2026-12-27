"""Recognising "Hey Glide" in what was heard."""
import re

# The recogniser does not know the name, so near spellings count, but only after "hey" and friends.
WAKE = re.compile(r"^\W*(?:(?:hey|hay|hi|hit|ok|okay|hello|a)\W+(?:glide|glyde|glied|glides|clyde|blide)"
                  r"|glide(?=\W*$|[,.!?]))\b[\s,.!?]*(.*)$", re.I | re.S)


def woken(text):
    """What was said after the wake word ("" if nothing), or None if it was not said."""
    found = WAKE.match(text.strip())
    return found.group(1).strip() if found else None
