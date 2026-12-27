"""Better ways to tell the user's English from Malayalam, on their recordings. All local."""
import sys
src = open("spike/own_voice.py", encoding="utf-8").read().split("t = time.time(); A =")[0]
exec(src)
from glide.commands import parse, nearest
INDIC = ("ml", "ta", "te", "kn", "hi", "si", "bn", "mr", "gu", "pa", "ur", "ne", "sa", "sd")
def look(a):
    d = dict(model.transcribe(a, beam_size=1)[1].all_language_probs)
    s = list(model.transcribe(a, language="en", beam_size=5, initial_prompt=voice.HINT, condition_on_previous_text=False, without_timestamps=True)[0])
    t = " ".join(x.text.strip() for x in s); st = parse(t)
    return {"en": d["en"], "ind": sum(d.get(k, 0) for k in INDIC), "top": max(d, key=d.get), "conf": min((x.avg_logprob for x in s), default=-9), "cmd": bool(st) and st[0][0] != "ask" or bool(nearest(t, .7)), "text": t}
E = [(p, look(load(f.format(k)))) for k in (1, 2) for p, f in names]; M = [(p, look(load(f"ml-{n:02}.wav"))) for n, p in enumerate(MALAYALAM, 1)]
rules = {"now (en>=.5, or clear command)": lambda r: r["cmd"] and r["conf"] >= -.8 or r["en"] >= .5,
 "any command, or en>=.5": lambda r: r["cmd"] or r["en"] >= .5, "any command, or en top": lambda r: r["cmd"] or r["top"] == "en",
 "any command, or en>indic": lambda r: r["cmd"] or r["en"] > r["ind"], "command conf>-1.1, or en>indic": lambda r: r["cmd"] and r["conf"] > -1.1 or r["en"] > r["ind"]}
for n, f in rules.items(): print(f"{n:34} English kept {sum(f(r) for _, r in E)}/68, Malayalam noticed {sum(not f(r) for _, r in M)}/6")
for p, r in M: print("  ", p, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})
print("English not commands:", [(p, r["text"], round(r["en"], 2), round(r["ind"], 2), r["top"]) for p, r in E if not r["cmd"]])
