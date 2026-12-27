"""Let the models write something for real, into spike/results, and check it. Nothing is run or opened."""
import sys
import time

sys.path.insert(0, ".")
from glide import brain, writer      # noqa: E402

kind, what = sys.argv[1], sys.argv[2]
began, first, text = time.monotonic(), None, ""
for text in brain.write(kind, what):
    first = first or (text and time.monotonic() - began)
text = writer.only_code(text) if kind != "text" else text
ending = writer.ENDING.get(kind, "txt")
open(f"spike/results/written_{sys.argv[3] if len(sys.argv) > 3 else 'one'}.{ending}", "w", encoding="utf-8").write(text)
print(f"{time.monotonic() - began:.0f}s, first words after {first or 0:.1f}s, {len(text.splitlines())} lines, {len(text.split())} words;",
      "fault:", writer.fault(text) if kind == "python" else "-")
