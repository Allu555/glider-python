"""Essays and programs made for you, and facts looked up."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import requests

from glide import facts, more, store, writer
from glide.commands import parse
from tests.test_engine import make


class Read(unittest.TestCase):
    def test_what_is_to_be_written(self):
        for text, step in (
                ("open Notepad and write the code for Python in for Hello World", "notepad|python|the code for Python in for Hello World"),
                ("Open Notepad and write an essay for aliens.", "notepad|text|an essay about aliens"),
                ("can you open notepad and write hello world in python", "notepad|python|hello world in python"),
                ("open VS Code and then write a 300 line program for a library", "vs code|python|a 300 line program for a library"),
                ("open visual studio code and create a todo app", "vs code|python|a todo app"),
                ("write a c++ program to add two numbers", "|c++|a c++ program to add two numbers"),
                ("create a website for my shop", "|html|a website for my shop")):
            self.assertEqual(parse(text), [("write", step)], text)

    def test_then_something_else(self):
        self.assertEqual([a for a, _ in parse("open vs code, write a snake game and then maximize it")], ["write", "window"])
        self.assertEqual(len(parse("write a program that reads a number then prints it twice")), 1)

    def test_your_own_words_are_typed_as_they_are(self):
        for text in ("type a program for tonight", "write the code is 1234", "write buy milk and eggs", "type hello world",
                     "open notepad and write see you at five"):
            self.assertIn("type", [a for a, _ in parse(text)], text)
        self.assertNotEqual(parse("make it full screen")[0][0], "write")
        self.assertNotEqual(parse("create a folder")[0][0], "write")

    def test_size(self):
        for what, n in (("a program of 400 to 300 lines", 400), ("a 300-line program", 300), ("an essay of 500 words", 500), ("a program", None)):
            self.assertEqual(writer.size(what), n, what)


class Files(unittest.TestCase):
    def test_never_over_an_old_file(self):
        with tempfile.TemporaryDirectory() as place, mock.patch.object(writer, "folder", return_value=Path(place)):
            first = writer.new_file("the code for Python in for Hello World", "python")
            first.write_text("mine")
            self.assertEqual((first.name, writer.new_file("hello world", "python").name), ("hello_world.py", "hello_world_2.py"))
            self.assertEqual(writer.new_file("../../con", "text").parent, Path(place))
            self.assertNotEqual(writer.new_file("con", "text").stem, "con")

    def test_code_without_the_marks(self):
        self.assertEqual(writer.only_code("Here:\n```python\nprint(1)\n```\nBye"), "print(1)")
        self.assertEqual(writer.only_code("```python\nprint(1"), "print(1")
        self.assertEqual(writer.only_code("```py"), "")
        self.assertEqual(writer.only_code("print(1)"), "print(1)")

    def test_faults(self):
        self.assertEqual(writer.fault("import os\ndef a(x):\n    return [y for y in os.listdir(x)]\nprint(a('.'))"), "")
        self.assertIn("json", writer.fault("print(json.dumps(1))"))
        self.assertIn("line", writer.fault("def a(:"))
        self.assertIn("data", writer.fault("def save():\n    print(data)\ndef main():\n    data = 1\n    save()\nmain()"))
        self.assertEqual(writer.fault("class A:\n    x = 1\n    def b(self):\n        def c():\n            return self.x\n        return c()\n"
                                      "def d():\n    global e\n    e = 1\nprint(e, A)\ntry:\n    pass\nexcept ValueError as f:\n    print(f)"), "")
        self.assertEqual(writer.with_imports("print(json.dumps(clock))"), "import json\nprint(json.dumps(clock))")


class Run(unittest.TestCase):
    def go(self, argument, pieces, stop=False):
        engine, desktop, ui = make()
        shown = []
        engine.stopped = threading.Event()
        desktop.show_file = lambda path, app: shown.append((path.name, app, path.read_text(encoding="utf-8")))

        def write(kind, what):
            for piece in pieces:
                if stop:
                    engine.stopped.set()
                yield piece
        engine.write = write
        with tempfile.TemporaryDirectory() as place, mock.patch.object(writer, "folder", return_value=Path(place)), \
                mock.patch.object(writer, "vscode", return_value=Path("Code.exe")):
            done = writer.run(engine, argument)
            return done, shown, ui.said, {p.name: p.read_text(encoding="utf-8") for p in Path(place).iterdir()}

    def test_notepad_opens_with_the_finished_text(self):
        done, shown, said, files = self.go("notepad|text|an essay about aliens", ["Al", "Aliens are far."])
        self.assertTrue(done)
        self.assertEqual(shown, [("aliens.txt", "notepad", "Aliens are far.\n")])
        self.assertIn("3 words", said[-1])

    def test_vs_code_opens_at_once(self):
        done, shown, said, files = self.go("vs code|python|a hello world program", ["```python\npr", "```python\nprint('hi')\n```"])
        self.assertEqual(shown, [("hello_world.py", "vs code", "")])
        self.assertEqual(files, {"hello_world.py": "print('hi')\n"})
        self.assertIn("not run it", said[-1])

    def test_a_mistake_is_told(self):
        self.assertIn("mistake", self.go("vs code|python|a test", ["print(nothing_here)"])[2][-1])

    def test_nothing_written(self):
        done, _, said, files = self.go("vs code|python|a test game", [])
        self.assertEqual((done, files), (False, {}))

    def test_stopping_keeps_what_there_is(self):
        done, _, _, files = self.go("vs code|python|a test game", ["print(1)", "print(1)\nprint(2)"], stop=True)
        self.assertEqual((done, list(files.values())), (False, ["print(1)\n"]))


def claim(name, rank="normal", ended=False, start=None):
    found = {"mainsnak": {"datavalue": {"value": {"id": name}}}, "rank": rank, "qualifiers": {}}
    if ended:
        found["qualifiers"]["P582"] = [{}]
    if start:
        found["qualifiers"]["P580"] = [{"datavalue": {"value": {"time": start, "precision": 11}}}]
    return found


class Facts(unittest.TestCase):
    def ask(self, question, claims):
        def get(url, **asked):
            if asked["action"] == "wbsearchentities":
                return {"search": [{"id": "Q1", "label": asked["search"]}]}
            if asked["action"] == "wbgetclaims":
                return {"claims": {asked["property"]: claims}}
            return {"entities": {i: {"labels": {"en": {"value": i}}} for i in asked["ids"].split("|")}}
        with mock.patch.object(facts, "_get", side_effect=get):
            return facts.role(*facts.ROLE_OF.match(facts.tidy(question)).groups())

    def test_the_one_in_office_today(self):
        self.assertEqual(self.ask("who is the chief minister of Kerala now?", [claim("Old", ended=True), claim("New", start="+2026-05-18T00:00:00Z")]),
                         "The chief minister of Kerala is New, since May 2026.")
        self.assertEqual(self.ask("who is the president of India", [claim("Old"), claim("New", "preferred")]), "The president of India is New.")

    def test_not_sure_means_no_answer(self):
        self.assertIsNone(self.ask("who is the prime minister of UK", [claim("One"), claim("Two")]))

    def test_no_internet_or_too_many_questions_searches_google(self):
        engine, desktop, ui = make()
        with mock.patch.object(store, "get", return_value=True), mock.patch.object(facts, "_get", side_effect=requests.ConnectionError), \
                mock.patch.object(more, "look_up", side_effect=requests.ConnectionError):
            engine.handle("who is the president of India")
        self.assertEqual(desktop.done, [("search", "google", "who is the president of India")])

    def test_questions_for_other_parts_are_left_alone(self):
        for text in ("how many timers are open", "how much space is left", "what is the time now", "what is the current time", "how old are you",
                     "how long is this video", "how many grams in a pound", "which song is this"):
            self.assertNotEqual(parse(text)[0][0], "about", text)
        self.assertEqual(parse("how many legs does a spider have")[0][0], "about")


if __name__ == "__main__":
    unittest.main()
