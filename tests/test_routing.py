import sys
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import Winc, is_pi_terminal, select_pi_terminal  # noqa: E402


class RoutingTests(unittest.TestCase):
    def test_recognizes_owned_and_manual_pi_terminals(self):
        self.assertTrue(is_pi_terminal({"tab": 1, "title": "shell", "id": 9}))
        self.assertTrue(is_pi_terminal({"tab": 2, "title": "terminal", "process": "pi.exe"}))
        self.assertTrue(is_pi_terminal({"tab": 3, "title": "Pi · project", "process": "ssh"}))
        self.assertTrue(is_pi_terminal({"tab": 4, "title": "π - project"}))
        self.assertFalse(is_pi_terminal({"tab": 5, "title": "pipeline", "process": "zsh"}))

    def test_active_pi_wins_when_multiple_are_open(self):
        terminals = [
            {"tab": 1, "title": "Pi · old", "id": 10, "active": False},
            {"tab": 2, "title": "Pi · current", "id": 11, "active": True},
            {"tab": 3, "title": "shell", "process": "zsh", "active": False},
        ]
        self.assertEqual(select_pi_terminal(terminals, [10, 11])["tab"], 2)

    def test_single_pi_is_used_even_if_another_terminal_is_active(self):
        terminals = [
            {"tab": 1, "title": "Pi · project", "id": 10, "active": False},
            {"tab": 2, "title": "shell", "process": "zsh", "active": True},
        ]
        self.assertEqual(select_pi_terminal(terminals, [10])["tab"], 1)

    def test_owned_terminal_is_preferred_when_no_pi_is_active(self):
        terminals = [
            {"tab": 1, "title": "Pi · manual", "active": False},
            {"tab": 2, "title": "Pi · workspace", "id": 10, "active": False},
            {"tab": 3, "title": "Pi · other workspace", "id": 11, "active": False},
        ]
        self.assertEqual(select_pi_terminal(terminals, [10, 11])["tab"], 2)

    def test_no_pi_returns_none(self):
        terminals = [{"tab": 1, "title": "zsh", "process": "zsh", "active": True}]
        self.assertIsNone(select_pi_terminal(terminals, []))

    def test_existing_pi_is_pasted_into_without_creating_a_terminal(self):
        winc = Winc()
        self.addCleanup(winc.endpoints.cleanup)
        calls = []
        terminals = [{"tab": 8, "title": "Pi · manual", "active": True}]

        def request(method, params):
            calls.append((method, params))
            if method == "winc/listTerminals":
                return {"terminals": terminals}
            return {}

        winc.request = request
        point = {"line": 7, "column": 1}
        with patch.object(winc, "reference", return_value=(("host", "/repo"), "a.go:7", {"start": point, "end": point})):
            with patch.object(winc, "open_terminal") as opened, patch.object(winc, "send_reference") as sent:
                winc.send_selection({"target": "editor"})
        opened.assert_not_called()
        sent.assert_not_called()
        self.assertEqual(calls[-1], ("winc/pasteTerminalText", {"tab": 8, "text": "a.go:7", "show": True}))

    def test_no_pi_opens_dedicated_terminal(self):
        winc = Winc()
        self.addCleanup(winc.endpoints.cleanup)
        calls = []

        def request(method, params):
            calls.append((method, params))
            if method == "winc/listTerminals":
                return {"terminals": []}
            return {}

        winc.request = request
        point = {"line": 7, "column": 1}
        with patch.object(winc, "reference", return_value=(("host", "/repo"), "a.go:7", {"start": point, "end": point})):
            with patch.object(winc, "open_terminal", return_value=(3, "token")) as opened, patch.object(winc, "send_reference") as sent:
                winc.send_selection({"target": "editor"})
        opened.assert_called_once_with(("host", "/repo"))
        sent.assert_called_once_with("host", "token", "a.go:7")
        self.assertNotIn("winc/pasteTerminalText", [method for method, _ in calls])


if __name__ == "__main__":
    unittest.main()
