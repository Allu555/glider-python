"""Songs in the list, and songs not in it, in accented test voices: how often is the wrong one chosen?"""
exec(open("spike/wake_test.py", encoding="utf-8").read().split("ears = voice.Ears()")[0])
from glide import store
LIST = ["Shape of You", "Tragedy", "Believer", "Perfect", "Kesariya", "Arabic Kuthu", "Blinding Lights", "Senorita", "Faded", "Counting Stars"]
OTHER = ["Hotel California", "Thriller", "Let It Go", "Bohemian Rhapsody", "Yellow", "Hello by Adele", "relaxing music", "old Tamil songs", "Despacito", "Numb"]
store.songs = lambda: LIST
ears = voice.Ears(); ears.level = 0.6
right = wrong = 0; bad, missed = [], []
for i, name in enumerate(LIST + OTHER):
    for s in accents[i % 2::2]:
        a = say(f"Play {name}.", s); first = ears.transcribe(a); got = ears._song(first, a); picked = got[5:] if got.startswith("play ") and got[5:] in LIST else None
        if name in LIST:
            right += picked == name
            if picked != name: missed.append(f"{name}: {first}")
        if picked and picked != name: wrong += 1; bad.append(f"{name}: {first} -> {picked}")
print(f"listed songs right {right}/30; other songs turned into a listed one {wrong}/60", bad); print("missed:", missed)
