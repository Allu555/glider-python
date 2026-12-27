"""Speed and correctness of the installed models on requests the fixed rules cannot handle."""
import sys
import time

sys.path.insert(0, ".")
from glide import brain                                  # noqa: E402

BUTTONS = ["Like", "Subscribe", "Share", "Download", "Search", "Home", "History", "Next", "Mute", "Full screen"]
APPS = ["calculator", "notepad", "paint", "spotify", "settings"]
CASES = [("i wanna see some clips on u tube", [("open", "youtube")]),
         ("find me biryani recipe on you tube", [("search", "youtube:biryani recipe")]),
         ("hit that like thing", [("click", "Like")]), ("make it quiet", [("key", "volume mute")]),
         ("i need to do some sums", [("open", "calculator")]), ("whats the cricket score", "google"),
         ("can you write something down for me", [("open", "notepad")]), ("banana purple", []),
         ("let me hear some relaxing tunes", "play"), ("i want to follow this channel", [("click", "Subscribe")]),
         ("where i am sitting", []), ("that's too soon", [])]
for model in sys.argv[1:]:
    brain.MODEL = model
    start = time.time()
    brain.warm_up()
    print(f"{model}: loaded in {time.time() - start:.0f}s")
    right, times, wrong = 0, [], []
    for said, want in CASES:
        start = time.time()
        got = brain.understand(said, APPS, BUTTONS)
        times.append(time.time() - start)
        ok = got == want if isinstance(want, list) else bool(got) and (got[0][0] == want or want in got[0][1])
        right += ok
        if not ok:
            wrong.append(f"{said!r} -> {got}")
    print(f"   right {right}/{len(CASES)}, median {sorted(times)[len(times) // 2]:.1f}s, slowest {max(times):.1f}s")
    for line in wrong:
        print("     ", line)
