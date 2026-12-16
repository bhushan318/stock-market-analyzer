import json

from trader import phonebot as P


def test_parse():
    assert P.parse("/ask@StockBot how is paper doing?") == ("ask", "how is paper doing?")
    assert P.parse("  /STATUS ") == ("status", "")
    assert P.parse("what did FIIs do today") == ("ask", "what did FIIs do today")
    assert P.parse("") == (None, "")


def test_find_link_takes_newest():
    pane = ("old https://claude.ai/code/session_AAA111\n...restarting in 10s\n"
            "  https://claude.ai/code/session_012ZfC3NmuhgFsK2xkrgiSM1\n")
    assert P.find_link(pane) == "https://claude.ai/code/session_012ZfC3NmuhgFsK2xkrgiSM1"
    assert P.find_link("no link here") is None


def test_parse_result():
    assert P.parse_result(json.dumps({"result": " fine \n", "session_id": "s1"})) == ("fine", "s1")
    assert P.parse_result("not json")[1] is None


def test_claude_cmd_is_read_only_and_resumes():
    cmd = P.claude_cmd("q", "s1")
    allowed = cmd[cmd.index("--allowedTools") + 1: cmd.index("--disallowedTools")]
    assert "Edit" not in allowed and "Write" not in allowed
    assert not any(a.startswith("Bash(git") for a in allowed)
    assert "Read(./.env)" in cmd and "Bash(.venv/bin/python -m trader exec:*)" in cmd
    assert cmd[-2:] == ["--resume", "s1"] and "--resume" not in P.claude_cmd("q")


def test_handle_routes_without_claude(monkeypatch):
    monkeypatch.setattr(P, "cmd_status", lambda: "STATUS")
    class A:
        def ask(self, q): return f"ASK {q}"
    assert P.handle("/status", A()) == "STATUS"
    assert P.handle("hello there", A()) == "ASK hello there"
    assert P.handle("/help", A()).startswith("Stock bot commands")
    assert P.handle("/bogus", A()).startswith("Unknown command")
