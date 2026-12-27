# Glide

A free voice and text assistant for Windows that runs on your PC. No account, no API key.

![The five themes, and how the orb looks while it listens, works, thinks and speaks](docs/images/themes.png)

## What it can do

- **Open and control:** apps, websites, windows and tabs; click, scroll and type by voice
- **Play:** YouTube and Spotify, by name or "play the second video"
- **Everyday:** time, weather, timers, reminders, notes, lists, sums and screenshots
- **Answer:** questions from Wikipedia, or read and summarise the page you are on
- **Write:** essays, letters and small programs, straight into Notepad or VS Code
- **Several things at once:** "open YouTube, find a cooking video and make it full screen"
- **English and Malayalam**, and it can be trained on your own voice

## How it works

```mermaid
flowchart LR
    A[You speak or type] --> B[Whisper turns speech into words<br>on your PC]
    B --> C{A command it knows?}
    C -- yes --> E[Does it: opens, clicks,<br>plays, types]
    C -- no --> D[A small local model<br>works out what you meant]
    D --> E
    B -. not sure .-> F[Asks: is that right?]
    F -- yes --> E
    E --> G[Answers on screen and aloud]
```

Speech and thinking stay on your PC. Only a few things go online: Malayalam mode, translation, weather, Wikipedia and the websites you open.

![Captions, the pointer, numbers on buttons and the circle](docs/images/in-action.png)

## The windows

| Menu | Settings |
|---|---|
| ![The menu](docs/images/menu.png) | ![Settings](docs/images/settings.png) |

| Everything you can say | History |
|---|---|
| ![The list of commands](docs/images/commands.png) | ![History](docs/images/history.png) |

**Fix my mistakes** plays back what Glide did not understand, so you can tell it what you said:

![Fix my mistakes](docs/images/mistakes.png)

The pictures use sample data.

## Start

1. Ollama must be installed with the `qwen2.5:3b-instruct` model. Glide starts it if it is not running.
2. Double-click **Start Glide.bat** and wait for "Ready."
3. Glide is a floating orb, not a window. **Click the orb** and speak (English). It answers on screen
   and aloud, then listens again, until you say **stop listening**, click the orb again, press the
   stop button, or it hears nothing for two minutes.
4. Under the orb: keyboard icon to type, **...** for settings and **Quit**. Drag the orb to move it.

While it listens it also hears videos and other people, so use headphones when something is playing.
After **play**, only clear commands (pause, stop, open...) are followed, so dialogue is not guessed at.
Say **pause** to talk freely again.

## Talking without background noise

If Glide mishears you a lot, look at Windows Settings, System, Sound, your microphone. At 100% many laptops add so much boost that the
room gets loud and your voice is distorted. About 65% works much better.

Hold **Right Ctrl** (or press and hold the orb), speak, let go. Nothing else is recorded, and your
speakers are muted while you hold it, so a playing video is not heard. Clicking
the orb still opens a hands-free conversation, which also hears videos and other people.

## Pauses, interrupting and pointing
- Pause in the middle of a sentence: after "remind me every day ..." Glide waits for the rest. Two pieces that make no sense alone are listened to again together.
- Your words appear while you talk. Nothing is done until you pause, because half a sentence is often misheard.
- Talk over Glide to stop a long reply. This works with headphones; on loudspeakers it usually finishes first. It cannot be interrupted while it waits for yes or no. Settings has a switch.
- **show me where the volume is**, **where is the search button**: Glide draws a circle. Then say **click it**.
- After a click Glide checks the window, and tells you if nothing changed. It never clicks twice by itself.
- When it is not sure what it heard, it asks before searching.
- During a conversation it keeps a list of the buttons in your window ready. That stays on this computer.

## YouTube, tabs and mistakes
- In a video: **make it full screen**, **exit full screen**, **skip 30 seconds**, **go back 10 seconds**, **skip the ad**, **captions**, **faster**, **slower**, **like this video**.
- While a video plays, "like this video" and short words such as "faster" are ignored, because videos say them too. Hold Right Ctrl to say them.
- Tabs: **go to tab three**, **close tab two**, **next tab**.
- **show my mistakes** (or Fix my mistakes in the menu): plays what Glide did not understand; type what you said. The recordings are in `%LOCALAPPDATA%\Glide\unclear`, never sent anywhere, and deleted after 14 days unless you explained them. Settings turns this off.

## Malayalam

Press **EN** under the orb so it shows the Malayalam letter. Speak Malayalam or English; Malayalam is
answered in Malayalam. In this mode, speech that is not a clear English command is sent to Google's
free web recogniser and translator, so it needs internet. Press it again to keep everything on the PC.

## Your own players

- Glide uses the YouTube or Spotify you already have open (tab or installed web app), in whichever browser.
- After **open Spotify**, a plain **play ...** goes to Spotify until you open or name YouTube.
- **play the first video**, **close calculator**, **close this window**.

## Commands

| Say or type | What happens |
|---|---|
| open calculator / open YouTube | starts an app or a known website |
| search lofi songs on YouTube / search for flights | searches YouTube or Google |
| play lofi music / play Spider-Verse | plays the first YouTube result |
| pause / mute / volume up / full screen / next song | controls what is playing |
| click Save / double click Documents / right click … | clicks a button or item by its name |
| type Hello there | types the text |
| press enter / press control s / copy / paste / undo | sends keys |
| scroll down / scroll up | scrolls |
| show numbers, then a number | numbers the buttons so you can pick one |
| open calculator then click seven | several steps, joined with "then" |
| yes / no | answers Glide's question |
| stop | cancels |

Looser or misheard wording ("I want to watch something on YouTube") goes to the local model, which
works out what you meant. Apps, sites and searches it picks run straight away; clicks, typing and keys wait for a "yes". Glide asks before
acting on what the model picks, on a misspelled match, on buttons named like send, delete or buy,
and on Delete or Ctrl+Enter.

**It does not ask before pressing plain Enter**, which sends messages in many chat apps. Glide
only goes by button names, so an oddly named button can act without asking.

## Shortcuts

- **Ctrl+Alt+G** brings Glide forward
- **Ctrl+Alt+Space** start or end a conversation
- **Esc twice** or **Stop** stops it (a spoken "stop" only works while Glide is listening)
- Moving the mouse while Glide is moving it cancels that click

## Limits

- It finds buttons by the names apps give Windows. Apps that give none (many games, some
  custom apps) won't work.
- It does one command at a time. It can't plan long tasks on its own.
- It cannot control windows run as administrator.
- It can mishear, especially names of places and people.
- Add names and places it often gets wrong to `my_words.txt`, one per line.
- `%LOCALAPPDATA%\\Glide\\glide.log` keeps what Glide heard and did until the next start.

## Everyday helpers, wake word and settings

```
Open and control
  open YouTube / calculator / settings, close Notepad, minimise, maximise
  play <song>, play the second video, pause, scroll down, search <words>
  click <name>, show numbers, type <words>, start typing ... stop typing

Everyday
  what time is it, what is the date, battery
  set a timer for 5 minutes, remind me in 10 minutes to <do something>
  remind me at 5 pm to <do something>, set an alarm for 6 am
  my timers, cancel timers
  note down <words>, read my notes, clear my notes
  what is 45 times 12, 20 percent of 150
  take a screenshot, set volume to 30, set brightness to 50
  open my <file name>, find file <name>
  weather in <city>, my city is <city>

Remembers
  remind me every day at 8 to take medicine, every Monday at 9 to <do something>, my reminders
  add milk to my list, what's on my list, remove milk from my list
  remember my exam is on Monday, when is my exam, what do you remember
  add <song> to my songs, my songs
  good morning   (time, weather, reminders and your list)

Computer
  lock the computer, shut down in 30 minutes, cancel shutdown, restart, sleep
  turn Wi-Fi off, turn Bluetooth on
  put YouTube on the left and Notepad on the right

Words
  read what I selected, make this shorter, fix the grammar, make this formal
  how do you say <words> in Malayalam, translate this to Hindi
  read the screen, save this page in my notes

Follow on
  again, make it louder, play it, search it on YouTube
  do this: <a job with several steps>   (you see the plan first)

Smarter
  read this page, summarise this page
  message <name> on WhatsApp <words>   (typed for you; you press Enter)
  undo that

Glide
  that was wrong   (then say what you meant: Glide remembers it)
  stop, stop listening, open Glide settings, show history, your own commands (see Settings)
```

- **Wake word:** off until you switch it on (orb menu or Settings). The microphone then stays open; only speech that starts with "Hey Glide" is acted on, and the rest is not logged or kept.
- **One command per click:** orb menu or Settings. Glide listens once, does it, and stops.
- **Other sound is turned down** while Glide listens, and back up afterwards (Settings).
- **Teach my voice.bat** has two practices: everyday commands, and songs, apps and Malayalam.
- **Your own commands:** Settings, then "Edit my own commands".
- **Notes, timers, history and your commands** are in `%LOCALAPPDATA%\Glide`.
- **Songs, list, facts and repeating reminders** are kept in the same folder (`songs.txt`, `todo.json`, `facts.json`, `repeats.json`).
- **Sent online:** words you ask to translate (Google), the city name for weather (open-meteo), and WhatsApp messages, once you press Enter yourself.
- **Screenshots** go to Pictures\Glide, or Downloads\Glide if Windows protects Pictures.

## Windows, pages and questions

| Say | What happens |
| --- | --- |
| "switch to Chrome", "what is open" | brings an open window or tab forward, or lists them |
| "zoom in", "zoom out", "normal size" | makes the page bigger or smaller |
| "go to the bottom of the page", "go to the top" | jumps there |
| "find rice on this page" | searches inside the page |
| "make the video small" | leaves full screen |
| "volume up three times", "volume up, volume up" | does it that many times |
| "who is Mohanlal", "tell me about Kerala" | reads the start of the Wikipedia article |
| "who is the chief minister of Kerala", "how old is Mammootty", "how many legs does a spider have" | looks it up on Wikipedia and its fact list, Wikidata; opens a Google search when it is not there |
| "convert 5 km to miles", "how many grams in a pound" | works it out on this computer |
| "why is my laptop slow", "how much space is left" | processor, memory and disk |
| "focus for 25 minutes" | a timer that tells you to take a break |

Glide asks once before using Wikipedia; only the words you ask about are sent. The tick in Settings turns it on or off.

## Several things in one sentence

Say them one after another, with "and", "then" or a short pause. Up to eight steps:

- "Open YouTube, find a cooking video and play it and make it full screen"
- "Search for lofi on YouTube and play the second one"
- "Go to Wikipedia and search for Kerala, then go to the bottom of the page"
- "Open Notepad, write a short poem about rain, then maximize it"

Glide shows which step it is on and waits for each page. If a step fails, it stops and says what it did not do. If it does not
understand every part, it does not guess: it asks, or does only what it understood as one command. Say "stop" at any time.
Locking, switching off, deleting and messages are never done as part of a longer job.
### Writing for you

- "Open Notepad and write an essay about aliens"
- "Open Notepad and write hello world in Python"
- "Open VS Code and write a 300 line program for a library"

Each goes in a new file in Downloads\Glide, so nothing of yours is typed over. VS Code shows it growing. Say "type ..." when you want your
own words typed. Programs are written by a small free model (`ollama pull qwen2.5-coder:3b`) and are never run by Glide: small ones usually
work, long ones are a first draft that needs testing.

"Write a poem / letter / list about ..." is made up by the model on this computer; read it before you use it.

## Teaching Glide your voice

1. Close Glide, open "Teach my voice.bat" and read the practice sentences (3 is the newest: the commands misheard most).
2. Open it again and choose 4. Glide trains on your recordings for about 25 minutes. Leave the laptop plugged in.

It gets better at the commands you have read aloud, not at everything you say, so read the ones you use. The new recogniser is
tested on recordings it has not heard, on ordinary English and on noise, and is only used if it is better. The recordings
and the training stay on this computer. Settings has a tick to go back to the ordinary recogniser.
