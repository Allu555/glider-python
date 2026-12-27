"""Read only: which browser windows are open and where YouTube and Spotify are."""
import sys

sys.path.insert(0, ".")
import os                                   # noqa: E402

from glide import browser                   # noqa: E402
from glide.desktop import windows           # noqa: E402

found = browser.browsers(windows())
print("browser windows:", [os.path.basename(browser.program(w)) for w in found])
for word in ("youtube", "spotify"):
    hit = browser.find(windows(), word)
    print(word, "->", (os.path.basename(browser.program(hit[0])), "tab in view" if not hit[1] else "other tab") if hit else None)
