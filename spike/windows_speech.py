"""Can Windows' own speech recognition be used without its pop-up? Nothing is recorded: the microphone is never started."""
import asyncio, winreg
for name, path, value in (("online speech allowed", r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy", "HasAccepted"),):
    try: print(name, "=", winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, path), value)[0])
    except OSError as e: print(name, "= not set", e.winerror)
from winsdk.windows.media import speechrecognition as sr
from winsdk.windows.globalization import Language
R = sr.SpeechRecognizer
print("Windows speech language:", R.system_speech_language.language_tag if R.system_speech_language else None)
print("dictation (online):", [l.language_tag for l in R.supported_topic_languages])
print("fixed commands (offline):", [l.language_tag for l in R.supported_grammar_languages])
async def main():
    for tag in ("en-IN", "en-US", "ml-IN"):
        for kind in ("dictation", "commands"):
            try:
                r = R(Language(tag))
                r.constraints.append(sr.SpeechRecognitionTopicConstraint(sr.SpeechRecognitionScenario.DICTATION, "d") if kind == "dictation"
                                     else sr.SpeechRecognitionListConstraint(["open YouTube", "open Gmail"]))
                done = await asyncio.wait_for(r.compile_constraints_async(), 15)
                print(tag, kind, "->", done.status.name)
            except Exception as e: print(tag, kind, "-> not possible:", str(e)[:120])
asyncio.run(main())
