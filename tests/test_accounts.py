import os
import stat
import threading

import pytest

from claimcheck import accounts as mod
from claimcheck.accounts import ABSOLUTE, IDLE, LIMITS, LINK_LIFE, WINDOW, AccountError, Accounts, Throttled, main

PASSWORD = "correct horse battery"


@pytest.fixture
def acc(tmp_path):
    a = Accounts(tmp_path / "x" / "a.db")
    a.use_link(a.make_link("boss@firm.in", True), PASSWORD)
    return a


@pytest.fixture
def clock(monkeypatch):
    now = [mod.time.time()]
    monkeypatch.setattr(mod.time, "time", lambda: now[0])
    return now


def test_file_is_private_and_holds_no_secrets(acc):
    assert stat.S_IMODE(os.stat(acc.path).st_mode) == 0o600
    token, link = acc.sign_in("boss@firm.in", PASSWORD, "1")[1], acc.make_link("new@firm.in")
    raw = acc.path.read_bytes()
    assert not any(x.encode() in raw for x in (PASSWORD, token, link))


def test_sessions_expire(acc, clock):
    token = acc.sign_in("boss@firm.in", PASSWORD, "1")[1]
    for _ in range(int(ABSOLUTE / (IDLE - 60)) - 1):  # use keeps it alive, up to the absolute limit
        clock[0] += IDLE - 60
        assert acc.session_user(token)
    clock[0] += ABSOLUTE - IDLE
    assert acc.session_user(token) is None
    token = acc.sign_in("boss@firm.in", PASSWORD, "1")[1]
    clock[0] += IDLE + 1
    assert acc.session_user(token) is None


def test_links_expire_and_newer_replaces_older(acc, clock):
    old, new = acc.make_link("new@firm.in"), acc.make_link("new@firm.in")
    with pytest.raises(AccountError):
        acc.use_link(old, PASSWORD)
    clock[0] += LINK_LIFE + 1
    with pytest.raises(AccountError):
        acc.use_link(new, PASSWORD)
    assert acc.pending() == []


def test_a_link_works_once_even_in_parallel(acc):
    link, done = acc.make_link("new@firm.in"), []

    def use():
        try:
            done.append(acc.use_link(link, PASSWORD))
        except AccountError:
            pass

    threads = [threading.Thread(target=use) for _ in range(4)]
    [t.start() for t in threads], [t.join() for t in threads]
    assert len(done) == 1


def test_guessing_is_throttled_then_recovers(acc, clock):
    for _ in range(LIMITS["pair"]):
        assert acc.sign_in("boss@firm.in", "wrong wrong wrong", "6.6.6.6") is None
    with pytest.raises(Throttled):
        acc.sign_in("boss@firm.in", PASSWORD, "6.6.6.6")
    assert acc.sign_in("boss@firm.in", PASSWORD, "7.7.7.7")  # the real user elsewhere is not locked out
    clock[0] += WINDOW + 1
    assert acc.sign_in("boss@firm.in", PASSWORD, "6.6.6.6")


def test_many_addresses_from_one_place_are_throttled(acc, monkeypatch):
    monkeypatch.setattr(mod, "password_matches", lambda *a: False)
    for i in range(LIMITS["ip"]):
        acc.sign_in(f"u{i}@firm.in", "x", "6.6.6.6")
    with pytest.raises(Throttled):
        acc.sign_in("another@firm.in", "x", "6.6.6.6")


def test_successes_do_not_use_up_the_office_address(acc, monkeypatch):
    monkeypatch.setattr(mod, "password_matches", lambda *a: True)
    for _ in range(LIMITS["ip"] + 5):
        assert acc.sign_in("boss@firm.in", PASSWORD, "9.9.9.9")


def test_a_reset_during_sign_in_wins(acc, monkeypatch):
    link = acc.make_link("boss@firm.in")
    real = mod.password_matches

    def slow(*a):
        ok = real(*a)
        acc.use_link(link, "another good phrase")
        return ok

    monkeypatch.setattr(mod, "password_matches", slow)
    assert acc.sign_in("boss@firm.in", PASSWORD, "1") is None


@pytest.mark.parametrize("bad", ["short", "x" * 201, "aaaaaaaaaaaaaaa", "my boss password"])
def test_weak_passwords(acc, bad):
    with pytest.raises(AccountError):
        acc.use_link(acc.make_link("boss@firm.in"), bad)


@pytest.mark.parametrize("bad", ["", "a", "a@b", "a b@c.in", "<x>@c.in", "a@c.in\n", "a@" + "x" * 300 + ".in"])
def test_bad_addresses(acc, bad):
    if bad.strip() != bad:
        assert acc.make_link(bad)  # surrounding space is trimmed
    else:
        with pytest.raises(AccountError):
            acc.make_link(bad)


def test_command_line(tmp_path, capsys):
    db = str(tmp_path / "a.db")
    assert main(["--db", db, "link", "a@b.in", "--admin", "--url", "https://x/"]) == 0
    url = capsys.readouterr().out.strip()
    assert url.startswith("https://x/set-password?token=")
    assert Accounts(db).use_link(url.split("=")[1], PASSWORD).admin
    assert main(["--db", db, "list"]) == 0 and "a@b.in admin active" in capsys.readouterr().out
    assert main(["--db", db, "link", "nope"]) == 2
