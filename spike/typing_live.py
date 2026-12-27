"""Drive the real typing box: shortcut, type, Enter, then Esc. Stops if the box does not have the keyboard."""
import time

import keyboard
import win32gui


def title():
    return win32gui.GetWindowText(win32gui.GetForegroundWindow())


def open_box():
    keyboard.send("ctrl+alt+g")
    time.sleep(1.5)
    return title() == "Glide typing box"


print("Ctrl+Alt+G gives the box the keyboard:", open_box())
if title() == "Glide typing box":
    keyboard.write("open calculator", delay=0.02)
    keyboard.send("enter")
    time.sleep(5)
    print("window in front after Enter:", title())
    print("box opens again:", open_box())
    keyboard.send("esc")
    time.sleep(1)
    box = win32gui.FindWindow(None, "Glide typing box")
    print("Esc closes it:", not win32gui.IsWindowVisible(box))
