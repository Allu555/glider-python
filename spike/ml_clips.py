"""Make Malayalam and mixed test commands with two synthetic voices."""
import json
import os
import wave

from piper import PiperVoice

SAID = [("യൂട്യൂബ് തുറക്കൂ", "open youtube"), ("സ്പോട്ടിഫൈ തുറക്കൂ", "open spotify"),
        ("കാൽക്കുലേറ്റർ തുറക്കൂ", "open calculator"), ("കാൽക്കുലേറ്റർ അടയ്ക്കൂ", "close calculator"),
        ("ഒരു പാട്ട് പ്ലേ ചെയ്യൂ", "play a song"), ("വീഡിയോ നിർത്തൂ", "pause"),
        ("താഴേക്ക് സ്ക്രോൾ ചെയ്യൂ", "scroll down"), ("ശബ്ദം കൂട്ടൂ", "volume up"),
        ("ഗൂഗിളിൽ ഇന്നത്തെ കാലാവസ്ഥ തിരയൂ", "search today weather on google"),
        ("യൂട്യൂബിൽ മലയാളം പാട്ടുകൾ പ്ലേ ചെയ്യൂ", "play malayalam songs on youtube"),
        ("നോട്ട്പാഡ് ഓപ്പൺ ചെയ്യൂ", "open notepad"), ("വാട്സ്ആപ്പ് തുറക്കാമോ", "open whatsapp")]
clips = []
for name in ("arjun", "meera"):
    voice = PiperVoice.load(os.path.expanduser(f"~/.cache/glide/voices/ml_IN-{name}-medium.onnx"))
    for i, (malayalam, meaning) in enumerate(SAID):
        path = f"spike/results/ml/{name}_{i}.wav"
        with wave.open(path, "wb") as out:
            voice.synthesize_wav(malayalam, out)
        clips.append({"path": path, "said": malayalam, "means": meaning})
json.dump(clips, open("spike/results/ml/clips.json", "w", encoding="utf-8"), ensure_ascii=False)
print(len(clips), "clips")
