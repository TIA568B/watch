"""/channel shows channel names; /channel list pages; name and @handle work in every channel command."""

import pytest

from bot.core import BrainRotGuardBot
from bot.signal_bot import MAX_TEXT_OUT
from bot.textfmt import render
from config import AppConfig, Config
from data.video_store import VideoStore
from tests.test_playback_stop import ADMIN, _run


@pytest.fixture
def store(tmp_path):
    s = VideoStore(db_path=str(tmp_path / "t.db"))
    s.create_profile("default", "Default")
    s.add_channel("Slurry", "allowed", channel_id="UCslurry", handle="@Slurry", category="fun")
    s.add_channel("Big Fish", "allowed", handle="@bigfish", category="edu")
    s.add_channel("Plain", "allowed")
    s.add_channel("Bad One", "blocked", handle="@badone")
    yield s
    s.close()


@pytest.fixture
def bot(store):
    b = BrainRotGuardBot(admin_chat_id=ADMIN, video_store=store, config=Config(app=AppConfig(locale="en")))
    b.changes = []
    b.on_channel_change = b.changes.append
    return b


def test_menu_lists_names_handles_and_categories(bot):
    text = render(_run(bot, "channel")[0])[0]
    for want in ("Slurry `@Slurry`".replace("`", ""), "Big Fish @bigfish", "Plain", "Bad One @badone"):
        assert want in text
    assert "[Fun]" in text or "[fun]" in text.lower()
    assert "Allowed (3)" in text and "Blocked (1)" in text
    assert "/phaseout" in text


def test_menu_pages_and_fits_a_signal_message(bot, store):
    for i in range(45):
        store.add_channel(f"Channel number {i:02d} " + "x" * 40, "allowed", handle=f"@c{i}" + "y" * 20)
    for i in range(45):
        store.add_channel(f"Blocked number {i:02d} " + "x" * 40, "blocked", handle=f"@b{i}" + "y" * 20)
    text = render(_run(bot, "channel")[0])[0]
    assert len(text) < MAX_TEXT_OUT
    assert "More: /channel list 2" in text and "More: /channel list blocked 2" in text
    p2 = render(_run(bot, "channel", "list", "2")[0])[0]
    assert "pg 2/3" in p2 and "More: /channel list 3" in p2 and "Channel number 20" in p2
    last = render(_run(bot, "channel", "list", "3")[0])[0]
    assert "Plain" in last and "More:" not in last
    assert "Blocked number 20" in render(_run(bot, "channel", "list", "blocked", "2")[0])[0]


def test_list_errors(bot):
    assert "Usage: /channel list" in _run(bot, "channel", "list", "nope")[0]
    assert "No page 9" in _run(bot, "channel", "list", "9")[0]
    assert "Usage: /channel list" in _run(bot, "channel", "list", "0")[0]


def test_unallow_accepts_name_or_handle(bot, store):
    assert "Removed from allowlist" in _run(bot, "channel", "unallow", "@BIGFISH")[0]
    assert not store.is_channel_allowed("Big Fish")
    assert "Removed from allowlist" in _run(bot, "channel", "unallow", "slurry")[0]
    assert bot.changes == ["default", "default"]


def test_unallow_does_not_touch_blocked(bot, store):
    assert "not in list" in _run(bot, "channel", "unallow", "Bad One")[0]
    assert "not in list" in _run(bot, "channel", "unallow", "@badone")[0]
    assert store.get_channels_with_ids("blocked")


def test_unblock_accepts_name_or_handle_and_only_blocked(bot, store):
    assert "not in list" in _run(bot, "channel", "unblock", "Slurry")[0]
    assert store.is_channel_allowed("Slurry")
    assert "Unblocked" in _run(bot, "channel", "unblock", "@badone")[0]
    assert store.get_channels_with_ids("blocked") == []


def test_cat_accepts_name_or_handle(bot, store):
    assert "Big Fish" in _run(bot, "channel", "cat", "@bigfish", "fun")[0]
    assert ("Big Fish", None, "@bigfish", "fun") in store.get_channels_with_ids("allowed")
    assert "is blocked" in _run(bot, "channel", "cat", "@badone", "edu")[0]
    assert "not in allowlist" in _run(bot, "channel", "cat", "@nobody", "edu")[0]


def test_empty_period_messages_read_right(bot):
    assert _run(bot, "logs", "today")[0] == "No activity today."
    assert _run(bot, "logs", "3")[0] == "No activity in the last 3 days."
    assert _run(bot, "search", "today")[0] == "No searches today."
    assert _run(bot, "search")[0] == "No searches in the last 7 days."


def test_watch_stays_under_the_signal_cap(bot, store):
    for i in range(80):
        vid = f"vid{i:08d}_"
        store.add_video(vid, "T" * 60, "Slurry", channel_id="UCslurry")
        store.update_status(vid, "approved")
        store.record_watch_seconds(vid, 600)
    day = render(_run(bot, "watch")[0])[0]
    assert len(day) < MAX_TEXT_OUT and "… and 68 more" in day
    assert "last 90 days" in _run(bot, "watch", "365")[0]


def test_new_text_is_translated_to_norwegian(store):
    b = BrainRotGuardBot(admin_chat_id=ADMIN, video_store=store, config=Config(app=AppConfig(locale="nb")))
    text = render(_run(b, "channel")[0])[0]
    assert "Tillatte (3)" in text and "Bruk navnet eller @handle" in text
    assert "Bruk: /channel list" in _run(b, "channel", "list", "x")[0]
    assert _run(b, "logs", "today")[0] == "Ingen aktivitet i dag."
    assert "Kommandoer" in _run(b, "help")[0] and "/phaseout" in _run(b, "help")[0]
