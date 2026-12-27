"""Real questions, looked up for real. One at a time: Wikipedia turns away many at once."""
import sys
import time

sys.path.insert(0, ".")
from glide import brain, facts      # noqa: E402

for question in sys.argv[1:] or ("who is the president of India", "who is the chief minister of Kerala", "who is the prime minister of UK",
        "who is the chief minister of Tamil Nadu", "who is the finance minister of India", "who is the president of USA", "who is the governor of Kerala",
        "what is the capital of Japan", "what is the population of Kerala", "who is the CEO of Google", "how old is Mammootty", "when was Mohanlal born",
        "how many legs does a spider have", "which is the largest ocean in the world", "how tall is Mount Everest", "who invented the telephone",
        "who won the 2022 football world cup", "how far is the moon from the earth"):
    began = time.monotonic()
    try:
        found = facts.answer(question, brain.read_fact)
    except Exception as error:
        found = repr(error)
    print(f"{time.monotonic() - began:.1f}s {question} -> {found}")
