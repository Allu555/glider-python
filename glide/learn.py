"""Teach the speech recogniser your voice, on this computer. Nothing is sent anywhere.

A small addition (LoRA) to Whisper is trained on your recordings and on accented test voices, so that it does not
forget ordinary English. The result is a separate model; the original stays as it is."""
import gc
import json
import math
import random
import sys
import time
import wave
from pathlib import Path

import numpy as np

from . import store
from .phrases import HINT, MORE, PHRASES, THIRD

BASE = "openai/whisper-small"
RATE = 16000
OTHER = ["Hey guys, welcome back to my channel.", "He was sitting over by the water.", "Glad you could join us today.",
         "The guide will show you around.", "Please like and subscribe.", "Hey, come and have a look at this.",
         "Okay, let us get started.", "I will slide the door open.", "Search for a cheap flight to Delhi.",
         "Turn the volume down a little.", "Open the calendar.", "Play some quiet music.", "Close this tab.",
         "Go back to the home page.", "What is the capital of France?", "Remind me to call the bank tomorrow.",
         "Find a recipe with rice and beans.", "Make the text bigger.", "How much space is left?", "Read the next message.",
         "I don't think that is right.", "She bought three new books.", "The train leaves at half past seven.", "Thank you very much."]


def load(file):
    with wave.open(str(file)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768


def written(text):
    text = text[:1].upper() + text[1:]
    return text + ("?" if text.lower().startswith(("what", "how", "who", "where", "when")) else ".")


def recordings():
    """[(take, what you said, sound)]: the practice readings, and the unclear ones you explained."""
    found = []
    for take in range(1, 10):
        for mark, phrases in (("", PHRASES), ("more-", MORE), ("third-", THIRD)):
            for n, phrase in enumerate(phrases, 1):
                file = store.path("voice") / f"{mark}{take}-{n:02}.wav"
                if file.exists():
                    found.append((take, phrase, load(file)))
    for item in store.unclear():
        file = store.path("unclear") / item["file"]
        if item["meant"] and file.exists():
            found.append((0, item["meant"], load(file)))
    return found


def other_voices():
    from piper import PiperVoice, SynthesisConfig
    model = Path.home() / ".cache/glide/voices/en_US-l2arctic-medium.onnx"
    if not model.exists():
        return []
    piper = PiperVoice.load(str(model))
    speakers = list(json.loads(Path(f"{model}.json").read_text(encoding="utf-8"))["speaker_id_map"].values())
    out = []
    for i, text in enumerate(OTHER):
        chunks = list(piper.synthesize(text, SynthesisConfig(speaker_id=speakers[i % len(speakers)])))
        audio = np.frombuffer(b"".join(c.audio_int16_bytes for c in chunks), np.int16).astype(np.float32) / 32768
        at = np.linspace(0, len(audio) - 1, int(len(audio) * RATE / chunks[0].sample_rate))
        out.append((-1, text, np.interp(at, np.arange(len(audio)), audio).astype(np.float32)))
    return out


def room(rng, voices):
    """A fan, a hum, hiss, or people talking so that no word can be made out: nothing was said to Glide."""
    n = int(rng.uniform(1, 6) * RATE)
    kind = rng.integers(4)
    sound = np.cumsum(rng.normal(0, 1, n)) if kind < 2 else rng.normal(0, 1, n)
    if kind < 2:
        sound = sound - np.convolve(sound, np.ones(400) / 400, "same")
    sound = sound / (sound.std() + 1e-6)
    if kind == 1:
        sound += 1.5 * np.sin(2 * np.pi * rng.uniform(50, 240) * np.arange(n) / RATE)
    if voices and rng.random() < 0.6:
        for _ in range(rng.integers(1, 4)):
            other = voices[rng.integers(len(voices))][::-1][:n]
            at = rng.integers(0, n - len(other) + 1)
            sound[at:at + len(other)] += np.convolve(other / (np.abs(other).max() + 1e-6), np.ones(8) / 8, "same") * rng.uniform(1, 6)
    return (sound / np.abs(sound).max() * 0.7).astype(np.float32)


def varied(audio, rng):
    """The same words a little faster, slower, noisier or later, so it learns the voice and not the recording."""
    speed = rng.uniform(0.9, 1.1)
    audio = np.interp(np.arange(0, len(audio) - 1, speed), np.arange(len(audio)), audio)
    audio = np.concatenate([np.zeros(int(rng.uniform(0, 0.4) * RATE)), audio, np.zeros(int(rng.uniform(0, 0.4) * RATE))])
    noise = np.cumsum(rng.normal(0, 1, len(audio)))
    width = 400
    noise = noise - np.convolve(noise, np.ones(width) / width, "same")
    noise = noise / (noise.std() + 1e-6) + rng.normal(0, 0.5, len(audio))
    peak = max(float(np.percentile(np.abs(audio), 99.5)), 0.003)
    audio = audio / peak * 0.7 + noise * 0.7 * 10 ** (-rng.uniform(15, 40) / 20) * 0.3
    return np.clip(audio, -1, 1).astype(np.float32)


def train(mine, others, out, steps=140, batch=4, rank=16, rate=5e-4, tell=print):
    """Train on (said, sound) pairs and write a model for faster-whisper to `out`."""
    import torch
    from torch import nn
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    class Added(nn.Module):
        """A layer that stays as it is, plus a small correction that is learnt."""
        def __init__(self, layer):
            super().__init__()
            self.layer = layer
            self.down = nn.Parameter(torch.randn(rank, layer.in_features, device=layer.weight.device) / math.sqrt(layer.in_features))
            self.up = nn.Parameter(torch.zeros(layer.out_features, rank, device=layer.weight.device))

        def forward(self, x):
            return self.layer(x) + nn.functional.dropout(x, 0.05, self.training) @ self.down.T @ self.up.T

    torch.manual_seed(1)
    rng, order = np.random.default_rng(1), random.Random(1)
    model = WhisperForConditionalGeneration.from_pretrained(BASE, dtype=torch.float32, low_cpu_mem_usage=True).to("cuda")
    processor = WhisperProcessor.from_pretrained(BASE, language="en", task="transcribe")
    model.config.apply_spec_augment, model.config.use_cache = True, False
    model.config.mask_time_prob = 0.03
    for p in model.parameters():
        p.requires_grad_(False)
    added = []
    for name, module in list(model.named_modules()):
        if isinstance(module, nn.Linear) and name.rsplit(".", 1)[-1] in ("q_proj", "v_proj", "k_proj", "out_proj", "fc1", "fc2"):
            parent = model.get_submodule(name.rsplit(".", 1)[0])
            new = Added(module)
            setattr(parent, name.rsplit(".", 1)[-1], new)
            added.append((parent, name.rsplit(".", 1)[-1], new))
    weights = [p for p in model.parameters() if p.requires_grad]
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.train()
    best = torch.optim.AdamW(weights, lr=rate, weight_decay=0.01)
    pace = torch.optim.lr_scheduler.LambdaLR(best, lambda s: min((s + 1) / 15, max(0.05, 1 - s / steps)))
    token = processor.tokenizer
    hint = [token.convert_tokens_to_ids("<|startofprev|>"), *token.encode(" " + HINT, add_special_tokens=False)]
    head = token.convert_tokens_to_ids(["<|startoftranscript|>", "<|en|>", "<|transcribe|>", "<|notimestamps|>"])
    bag, begun, losses = [], time.time(), []
    sounds = [a for _, a in others] + [a for _, a in mine]
    for step in range(steps):
        while len(bag) < batch:
            bag += order.sample(mine, len(mine)) + order.sample(others, min(len(others), len(mine) // 3)) + [("", None)] * (len(mine) // 4)
            order.shuffle(bag)
        some, bag = bag[:batch], bag[batch:]
        for text, audio in some:                        # one at a time: the card has only 4 GB
            features = processor.feature_extractor(room(rng, sounds) if audio is None else varied(audio, rng), sampling_rate=RATE, return_tensors="pt").input_features.to("cuda")
            before = [*(hint if rng.random() < 0.7 else []), *head]
            words = [*(token.encode(" " + text, add_special_tokens=False) if text else []), token.eos_token_id]
            ids = torch.tensor([[*before, *words]], device="cuda")
            logits = model(input_features=features, decoder_input_ids=ids[:, :-1]).logits[0, len(before) - 1:]
            loss = nn.functional.cross_entropy(logits.float(), ids[0, len(before):], label_smoothing=0.05)
            (loss / batch).backward()
            losses.append(loss.item())
        if not math.isfinite(losses[-1]):
            raise RuntimeError("training went wrong: the numbers overflowed")
        nn.utils.clip_grad_norm_(weights, 1.0)
        best.step(), pace.step(), best.zero_grad(set_to_none=True)
        if step % 10 == 9:
            tell(f"{step + 1}/{steps}  loss {np.mean(losses[-10 * batch:]):.3f}  {time.time() - begun:.0f}s  "
                 f"card {torch.cuda.max_memory_allocated() / 1e9:.1f} GB", flush=True)
    with torch.no_grad():
        for parent, name, new in added:
            new.layer.weight += new.up @ new.down
            setattr(parent, name, new.layer)
    out = Path(out)
    whole = out.with_name(out.name + "-whole")
    model.config.use_cache = True
    model.half().to("cpu").save_pretrained(whole)
    processor.save_pretrained(whole)
    del model, best, weights, added
    gc.collect(), torch.cuda.empty_cache()
    convert(whole, out)


def convert(whole, out):
    import shutil
    from ctranslate2.converters import TransformersConverter
    base = next((Path.home() / ".cache/huggingface/hub/models--openai--whisper-small/snapshots").iterdir())
    for name in ("tokenizer.json", "preprocessor_config.json", "vocab.json", "merges.txt", "normalizer.json", "added_tokens.json",
                 "special_tokens_map.json", "tokenizer_config.json", "generation_config.json"):
        if (base / name).exists():
            shutil.copy(base / name, whole / name)
    TransformersConverter(str(whole), copy_files=["tokenizer.json", "preprocessor_config.json"], load_as_float16=True,
                          low_cpu_mem_usage=True).convert(str(out), quantization="int8_float16", force=True)
    shutil.rmtree(whole)


def ready_to_train():
    """Free the graphics card: Glide's language model stays in its memory for hours."""
    import requests
    try:
        requests.post("http://127.0.0.1:11434/api/generate", json={"model": "qwen2.5:3b-instruct", "keep_alive": 0}, timeout=5)
    except requests.RequestException:
        pass                                    # not running


def _run(*what):
    """In a process of its own: PyTorch and the recogniser cannot share one."""
    import subprocess
    done = subprocess.Popen([sys.executable, "-W", "ignore", "-m", *what], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", cwd=Path(__file__).parent.parent)
    lines = []
    for line in done.stdout:
        lines.append(line.strip())
        if "loss" in line:
            print("  " + line.split("  loss")[0].strip(), end="\r", flush=True)
    if done.wait():
        raise RuntimeError("\n".join(lines[-6:]))
    return lines


def score(model, test):
    return json.loads(_run("glide.score", str(model), test)[-1])


def good_enough(old, new):
    """Better at your commands, and no worse in ways you would notice."""
    return new["right"] > old["right"] and new["noise"] <= old["noise"] + 1 and new["english"] >= old["english"] - 3 \
        and new["malayalam"] >= old["malayalam"]


def everything():
    """Train on all but the last reading, check on that one, and only if it is better train on all and use that."""
    found = recordings()
    last = max(t for t, _, _ in found) if found else 0
    if len(found) < 30 or last < 2:
        print("There are not enough recordings yet. Do the first practice.")
        return False
    ready_to_train()
    trial, whole, mine = store.path("trial-voice"), store.path("new-voice"), store.path("my-voice")
    print(f"Using {len(found)} recordings. This takes about 25 minutes; the computer will be slow and warm. You can close this window to give up.")
    try:
        print("1 of 4: how well are you understood now?")
        old = score("small", "last")
        print(f"        {old['right']} of {old['of']} test recordings right\n2 of 4: learning, on part of your recordings")
        _run("glide.learn", "part", str(trial))
        new = score(trial, "last")
        print(f"        {new['right']} of {new['of']} right on recordings it had not heard")
        if not good_enough(old, new):
            print("That is not better, so nothing was changed. More recordings may help.")
            return False
        print("3 of 4: learning again, on all of them")
        _run("glide.learn", "all", str(whole))
        print("4 of 4: checking it once more")
        final = score(whole, "last")
        if not good_enough(old, final):
            print("The final check was not good, so nothing was changed.")
            return False
        remove(mine)
        whole.rename(mine)
        (mine / "result.json").write_text(json.dumps({"before": old, "after": new, "recordings": len(found)}), encoding="utf-8")
        print(f"Done. Glide uses it from the next start: {old['right']} -> {new['right']} of {old['of']}.")
        return True
    finally:
        remove(trial)
        remove(whole)


def remove(folder):
    """Only the model folders made here."""
    import shutil
    if folder.name in ("trial-voice", "new-voice", "my-voice") and folder.exists():
        shutil.rmtree(folder)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        everything()
    else:
        part, out = sys.argv[1], sys.argv[2]
        found = recordings()
        last = max(t for t, _, _ in found)
        mine = [(written(said), audio) for take, said, audio in found if part == "all" or take != last]
        train(mine, [(t, a) for _, t, a in other_voices()], out, 120)
