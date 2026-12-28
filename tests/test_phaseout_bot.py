"""/phaseout command, deadline loop, channel list marker, and an end-to-end run with a fake clock."""

import asyncio
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from bot.core import BrainRotGuardBot
from bot.phaseout import phaseout_end
from config import AppConfig, Config, WatchLimitsConfig
from data.video_store import VideoStore
from tests.test_playback_stop import ADMIN, _run
from tests.test_web_cache import _count
from web.cache import build_catalog

TZ = "Europe/London"
# Sunday 2026-12-27 12:00 UTC (GMT in London)
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def store(tmp_path):
    s = VideoStore(db_path=str(tmp_path / "t.db"))
    s.create_profile("default", "Default")
    s.add_channel("Slurry", "allowed", channel_id="UCslurry", handle="@Slurry")
    s.add_channel("Other", "allowed", channel_id="UCother")
    yield s
    s.close()


@pytest.fixture
def bot(store):
    cfg = Config(app=AppConfig(locale="en"), watch_limits=WatchLimitsConfig(timezone=TZ))
    b = BrainRotGuardBot(admin_chat_id=ADMIN, video_store=store, config=cfg)
    b.sent = []

    async def send_message(chat_id, text="", **_kw):
        b.sent.append(text)
    b._app = SimpleNamespace(bot=SimpleNamespace(send_message=send_message))
    b.changes = []
    b.on_channel_change = b.changes.append
    return b


@pytest.fixture
def clock(monkeypatch):
    t = [NOW]
    monkeypatch.setattr(time, "time", lambda: t[0])
    return t


# --- end time ---

def test_end_time_default_and_days(clock):
    assert phaseout_end(NOW, 1, TZ) == datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc).timestamp()
    assert phaseout_end(NOW, 2, TZ) == datetime(2026, 12, 29, 0, 0, tzinfo=timezone.utc).timestamp()


def test_end_time_local_midnight_not_utc(clock):
    # 23:30 UTC in New York is 18:30 the same day: 1d ends 05:00 UTC the next day.
    now = datetime(2026, 12, 27, 23, 30, tzinfo=timezone.utc).timestamp()
    assert phaseout_end(now, 1, "America/New_York") == datetime(2026, 12, 28, 5, 0, tzinfo=timezone.utc).timestamp()


def test_end_time_across_spring_forward():
    start = datetime(2026, 3, 28, 12, 0, tzinfo=timezone.utc).timestamp()     # Sat, GMT
    # 2d ends at 00:00 BST on Mon 30 March = 23:00 UTC on Sun: 35 hours later, not 36.
    assert phaseout_end(start, 2, TZ) == datetime(2026, 3, 29, 23, 0, tzinfo=timezone.utc).timestamp()
    assert phaseout_end(start, 1, TZ) == datetime(2026, 3, 29, 0, 0, tzinfo=timezone.utc).timestamp()


def test_end_time_across_fall_back():
    start = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc).timestamp()     # Sat, BST
    # 2d ends at 00:00 GMT on Mon 26 October = 00:00 UTC: 37 hours after the start, not 36.
    assert phaseout_end(start, 2, TZ) == datetime(2026, 10, 26, 0, 0, tzinfo=timezone.utc).timestamp()
    assert phaseout_end(start, 1, TZ) == datetime(2026, 10, 24, 23, 0, tzinfo=timezone.utc).timestamp()


# --- command ---

def test_start_default_one_day(bot, store, clock):
    r = _run(bot, "phaseout", "@slurry")[0]
    assert "Phasing out Slurry" in r and "/phaseout cancel Slurry" in r and "Dec 28 12 AM" in r
    row = store.get_phaseouts("default")[0]
    assert row["channel_name"] == "Slurry" and row["channel_id"] == "UCslurry"
    assert row["started_at"] == NOW and row["ends_at"] == phaseout_end(NOW, 1, TZ)
    assert bot.changes == ["default"]


def test_start_with_days_and_name_with_spaces(bot, store, clock):
    store.add_channel("Big Fish", "allowed")
    _run(bot, "phaseout", "big", "fish", "2d")
    row = [r for r in store.get_phaseouts("default") if r["channel_name"] == "Big Fish"][0]
    assert row["ends_at"] == phaseout_end(NOW, 2, TZ)
    _run(bot, "phaseout", "Slurry", "30d")
    assert store.get_phaseouts("default")[-1]["ends_at"] == phaseout_end(NOW, 30, TZ)


@pytest.mark.parametrize("arg", ["31d", "0d", "100d"])
def test_bad_length_gives_usage_and_changes_nothing(bot, store, clock, arg):
    assert "Usage: /phaseout" in _run(bot, "phaseout", "Slurry", arg)[0]
    assert store.get_phaseouts("default") == []


def test_cancel_without_channel_gives_usage(bot, clock):
    assert "Usage: /phaseout" in _run(bot, "phaseout", "cancel")[0]


def test_not_allowed_changes_nothing(bot, store, clock):
    store.add_channel("Bad", "blocked")
    assert "Channel not allowed: Nope" in _run(bot, "phaseout", "Nope")[0]
    assert "Channel not allowed: Bad" in _run(bot, "phaseout", "Bad")[0]
    assert store.get_phaseouts("default") == [] and bot.changes == []


def test_already_phasing_out_replies_with_end_and_keeps_state(bot, store, clock):
    _run(bot, "phaseout", "Slurry")
    before = store.get_phaseouts("default")
    clock[0] += 3600
    r = _run(bot, "phaseout", "Slurry", "5d")[0]
    assert "already being phased out" in r and "Dec 28 12 AM" in r
    assert store.get_phaseouts("default") == before


def test_cancel_restores_and_keeps_channel(bot, store, clock):
    _run(bot, "phaseout", "Slurry")
    assert "cancelled" in _run(bot, "phaseout", "cancel", "slurry")[0]
    assert store.get_phaseouts("default") == [] and store.is_channel_allowed("Slurry")
    assert "not being phased out" in _run(bot, "phaseout", "cancel", "Slurry")[0]


def test_status_lists_percent_visible(bot, store, clock):
    assert "No channels are being phased out" in _run(bot, "phaseout")[0]
    _run(bot, "phaseout", "Slurry")
    clock[0] = NOW + 3 * 3600          # 12:00 -> 15:00, of 12 hours: 75% left
    r = _run(bot, "phaseout")[0]
    assert "Slurry" in r and "75% visible" in r


def test_admin_only(bot, store, clock):
    _run(bot, "phaseout", "Slurry", user="999")
    assert store.get_phaseouts("default") == []


def test_channel_list_marks_phasing_out_channel(bot, store, clock):
    _run(bot, "phaseout", "Slurry")
    clock[0] = NOW + 3 * 3600
    text, _kb = bot._render_channel_page("allowed", store=bot._child_store("default"))
    assert "⏳ ends" in text and "75% left" in text
    assert text.count("⏳") == 1


def test_unallow_and_block_clear_phaseout(bot, store, clock, monkeypatch):
    async def fake_resolve(raw):
        return {"channel_name": "Other", "channel_id": "UCother", "handle": raw}
    monkeypatch.setattr("youtube.extractor.resolve_channel_handle", fake_resolve)
    _run(bot, "phaseout", "Slurry")
    _run(bot, "channel", "unallow", "Slurry")
    assert store.get_phaseouts("default") == []
    _run(bot, "phaseout", "Other")
    _run(bot, "channel", "block", "@Other")
    assert store.get_phaseouts("default") == []


# --- deadline loop ---

def _add_videos(store, n=3):
    for i in range(n):
        store.add_video(f"slur{i:07d}", f"s{i}", "Slurry", channel_id="UCslurry")
        store.update_status(f"slur{i:07d}", "approved")
    store.add_video("othr0000001", "o", "Other", channel_id="UCother")
    store.update_status("othr0000001", "approved")


def test_pass_before_deadline_does_nothing(bot, store, clock):
    _add_videos(store)
    _run(bot, "phaseout", "Slurry")
    asyncio.run(bot._phaseout_pass())
    assert store.is_channel_allowed("Slurry") and bot.sent == []


def test_removal_at_deadline(bot, store, clock):
    _add_videos(store)
    _run(bot, "phaseout", "Slurry")
    bot.changes.clear()
    clock[0] = phaseout_end(NOW, 1, TZ)
    asyncio.run(bot._phaseout_pass())
    assert not store.is_channel_allowed("Slurry") and store.is_channel_allowed("Other")
    assert store.get_phaseouts("default") == []
    assert store.get_video("slur0000000") is None and store.get_video("othr0000001")
    assert bot.changes == ["default"]
    assert len(bot.sent) == 1 and "Slurry" in bot.sent[0] and "Deleted 3 videos" in bot.sent[0]


def test_offline_catch_up_on_first_pass(bot, store, clock):
    _add_videos(store)
    _run(bot, "phaseout", "Slurry", "2d")
    clock[0] = NOW + 10 * 86400       # the bot was off for days
    asyncio.run(bot._phaseout_pass())
    assert not store.is_channel_allowed("Slurry") and len(bot.sent) == 1


def test_retry_after_failure(bot, store, clock, monkeypatch):
    _add_videos(store)
    _run(bot, "phaseout", "Slurry")
    clock[0] = phaseout_end(NOW, 1, TZ)
    real = bot._remove_allowed_channel
    calls = []

    def flaky(s, ch):
        calls.append(ch)
        if len(calls) == 1:
            raise RuntimeError("db busy")
        return real(s, ch)
    monkeypatch.setattr(bot, "_remove_allowed_channel", flaky)
    asyncio.run(bot._phaseout_pass())
    assert store.is_channel_allowed("Slurry") and len(store.get_phaseouts("default")) == 1
    asyncio.run(bot._phaseout_pass())
    assert not store.is_channel_allowed("Slurry") and len(calls) == 2


def test_message_failure_does_not_undo_removal(bot, store, clock):
    _add_videos(store)
    _run(bot, "phaseout", "Slurry")
    clock[0] = phaseout_end(NOW, 1, TZ)

    async def boom(**_kw):
        raise RuntimeError("offline")
    bot._app.bot.send_message = boom
    asyncio.run(bot._phaseout_pass())
    assert not store.is_channel_allowed("Slurry") and store.get_phaseouts("default") == []


def test_stale_row_without_channel_is_dropped(bot, store, clock):
    store.start_phaseout("Ghost", None, NOW - 100, NOW - 1, profile_id="default")
    asyncio.run(bot._phaseout_pass())
    assert store.get_phaseouts("default") == [] and bot.sent == []


def test_loop_task_runs_and_cancels(bot, store, clock):
    _run(bot, "phaseout", "Slurry")
    clock[0] = phaseout_end(NOW, 1, TZ)

    async def go():
        task = asyncio.create_task(bot._phaseout_loop())
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(go())
    assert not store.is_channel_allowed("Slurry")


# --- end to end ---

def test_end_to_end_cancel_and_deadline(bot, store, clock):
    from web.cache import init_app_state, invalidate_channel_cache
    state = SimpleNamespace(video_store=store)
    init_app_state(state)
    state.channel_caches["default"] = {
        "channels": {cid: [{"video_id": f"{n[:1]}{i:03d}", "title": f"v{i}", "channel_name": n,
                            "channel_id": cid, "timestamp": i} for i in range(40)]
                     for n, cid in (("Slurry", "UCslurry"), ("Other", "UCother"))},
        "shorts": {}, "id_to_name": {"UCslurry": "Slurry", "UCother": "Other"}, "updated_at": 1.0,
    }
    bot.on_channel_change = lambda pid: invalidate_channel_cache(state, pid)

    def shown():
        cat = build_catalog(state)
        return _count(cat, "Slurry"), _count(cat, "Other")

    assert shown() == (40, 40)
    _run(bot, "phaseout", "Slurry", "2d")
    end = phaseout_end(NOW, 2, TZ)
    seen = []
    for frac in (0.0, 0.25, 0.5, 0.75):
        clock[0] = NOW + frac * (end - NOW)
        slurry, other = shown()
        seen.append(slurry)
        assert other == 40
    assert seen == sorted(seen, reverse=True) and seen[0] == 40 and seen[-1] < 20

    # Run 1: cancel half way. Everything is back and the channel stays allowed.
    _run(bot, "phaseout", "cancel", "Slurry")
    assert shown() == (40, 40) and store.is_channel_allowed("Slurry")

    # Run 2: start again and run to the deadline.
    clock[0] = NOW
    _run(bot, "phaseout", "Slurry", "2d")
    _add_videos(store)
    clock[0] = end
    assert shown() == (0, 41)                   # share is 0 before the loop has removed it
    asyncio.run(bot._phaseout_pass())
    assert not store.is_channel_allowed("Slurry")
    assert store.get_by_status("approved", channel_name="Slurry") == []
    assert store.get_phaseouts("default") == []
    assert shown() == (0, 41)                   # the channel does not come back when its phase-out row is gone


def test_new_bot_text_is_translated_to_norwegian():
    import re
    from i18n.locales import nb
    table = next(v for k, v in vars(nb).items() if isinstance(v, dict) and "Phasing out:" in v)
    src = open("bot/phaseout.py").read() + open("bot/channels.py").read()
    keys = re.findall(r'self\.tr\(\s*"((?:Usage: /phaseout|No channels are being|Phasing out|  \{channel\}: ends|Phase-out|\{channel\} is|Channel not allowed| ⏳)[^"]*)"', src)
    assert len(keys) >= 10
    for k in keys:
        assert k in table, k
