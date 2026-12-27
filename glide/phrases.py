"""What the practice asks you to read, and the words the recogniser is told to expect. Nothing heavy is loaded here."""
HINT = ("Hey Glide, YouTube, Gmail, WhatsApp, Spotify, Chrome, Google, calculator, notepad, settings, weather, battery, time, date, "
        "pause, play, click, scroll, search, screenshot, volume, typing, next one, previous one, play a song, that was wrong, page, close, open.")

PHRASES = ["open YouTube", "open calculator", "what time is it", "what is the date", "battery",
           "what is the weather", "scroll down", "pause", "click", "play the second video",
           "search cooking videos", "take a screenshot", "set volume to fifty", "read this page",
           "start typing", "stop typing", "four", "Hey Glide", "open WhatsApp", "close Notepad"]

# The second practice: songs, apps and the commands added later.
MORE = ["open Spotify", "open Chrome", "open Gmail", "open settings", "play Shape of You", "play Malayalam songs",
        "play tragedy song", "next one", "previous one", "minimize the audio", "turn up the volume",
        "minimize this window", "remind me at five pm", "that was wrong"]
# Only checked for "was this Malayalam?", on this computer.
MALAYALAM = ["YouTube thurakku", "paattu vekku", "samayam ethrayaayi", "ithu adakku", "sabdam kurakku",
             "thaazhekku scroll cheyyu"]

# The third practice: what is said most often and was misheard in the log. Only commands you have read aloud get better.
THIRD = ["maximize", "minimize", "make it full screen", "make the video small", "open Gmail", "open settings", "open Google",
         "close YouTube", "go back", "volume up", "volume down", "scroll up", "play the first one", "play the third one", "close tab",
         "next tab", "zoom in", "zoom out", "skip the ad", "what is open", "show numbers", "stop", "yes", "no",
         "open YouTube and play Malayalam songs", "search for cooking videos on YouTube", "open Notepad and type hello",
         "turn the volume down", "tell me about Kerala", "play it again"]
