"""Websites Glide can open by name. Fixed addresses: the model can never invent one."""
import re
import time
from urllib.parse import quote_plus

import requests

SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "whatsapp": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com",
    "twitter": "https://x.com", "linkedin": "https://www.linkedin.com",
    "github": "https://github.com", "google maps": "https://maps.google.com",
    "google drive": "https://drive.google.com", "amazon": "https://www.amazon.com",
    "netflix": "https://www.netflix.com", "wikipedia": "https://www.wikipedia.org",
    "chat gpt": "https://chatgpt.com", "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai",
}
VIDEO = re.compile(rb'"videoRenderer":\{"videoId":"([\w-]{11})"')
# The search service youtube.com itself uses: smaller and faster than the results page.
LOOKUP = "https://www.youtube.com/youtubei/v1/search?prettyPrint=false"
CLIENT = {"context": {"client": {"clientName": "WEB", "clientVersion": "2.20250101.00.00", "hl": "en"}}}
SEARCH = {"google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=",
          "wikipedia": "https://en.wikipedia.org/w/index.php?search=", "amazon": "https://www.amazon.in/s?k=",
          "google maps": "https://www.google.com/maps/search/"}


def search_url(where, query):
    return SEARCH[where] + quote_plus(query)


_session = requests.Session()           # kept open: the second search is quicker
_known = {}                             # what was found since Glide started


def first_video(query, patience=4.0):
    """Address of the first YouTube result, or the results page if that takes too long.

    The reply is large, so stop reading as soon as the first video appears.
    """
    results = search_url("youtube", query)
    if query in _known:
        return _known[query]
    deadline, page = time.monotonic() + patience, b""
    try:
        with _session.post(LOOKUP, json={**CLIENT, "query": query}, timeout=patience, stream=True) as reply:
            for piece in reply.iter_content(16384):
                page += piece
                found = VIDEO.search(page)
                if found:
                    _known[query] = f"https://www.youtube.com/watch?v={found.group(1).decode()}"
                    return _known[query]
                if time.monotonic() > deadline:
                    break
    except requests.RequestException:
        pass
    return results
