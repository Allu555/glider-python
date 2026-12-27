# Glide design (local version)

**Why:** a free Skydive-style assistant that runs entirely on this PC. No API key, no cost.

**Goals:** typed and spoken commands, spoken and on-screen replies, on-screen highlights and
numbers, stop at any time, ask before risky actions.

**Not in v1:** live video, clicking from screenshots, long self-directed tasks.

## Approaches

| Approach | Result of the test | Choice |
|---|---|---|
| Model reads screenshot | 17/49 correct | rejected |
| Model picks from Windows' button list | 26/26 with exact names; 7/8 with loose wording (qwen3.5:4b, 2.5 s) | fallback |
| Fixed rules matching button names | instant | **primary** |

Cloud live models were dropped because they cost money.

## Rules
- A weak or tied match shows numbers; Glide does not guess.
- Anything the model picked, or that looks like send/delete/buy, needs a "yes".
- Text read from the screen is data, never an instruction.
- Apps that do not expose their buttons to Windows are not supported.
- Windows run as administrator cannot be controlled.
