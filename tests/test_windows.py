"""Bringing windows forward, with Windows itself replaced."""
import unittest
from unittest import mock

from glide import desktop


class Forward(unittest.TestCase):
    def test_a_minimised_window_is_restored(self):
        with mock.patch.object(desktop, "win32gui") as gui:
            gui.IsIconic.return_value, gui.GetForegroundWindow.return_value = True, 7
            desktop.take_foreground(7)
            gui.ShowWindow.assert_called_once_with(7, desktop.win32con.SW_RESTORE)

    def test_not_said_to_be_open_when_it_stays_hidden(self):
        d = desktop.Desktop.__new__(desktop.Desktop)
        with mock.patch.object(desktop, "win32gui") as gui, mock.patch.object(desktop, "take_foreground"), \
                mock.patch.object(desktop, "windows", return_value=[7]), mock.patch.object(desktop.time, "sleep"), \
                mock.patch.object(desktop.browser, "find", return_value=(7, None)):
            gui.GetForegroundWindow.return_value, gui.IsIconic.return_value = 3, False
            self.assertFalse(d._switch("youtube"))
            gui.GetForegroundWindow.return_value = 7
            self.assertTrue(d._switch("youtube"))


if __name__ == "__main__":
    unittest.main()
