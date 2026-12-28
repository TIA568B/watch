"""Tests for web/cache.py active-row filtering."""

from types import SimpleNamespace

from web.cache import build_active_row


def test_build_active_row_includes_allowlisted_channel_videos(video_store):
    """Active row shows all approved videos, including those from allowlisted channels."""
    video_store.add_channel("LEGO", "allowed")
    video_store.add_video(
        "lego1234567",
        "LEGO City Adventure",
        "LEGO",
        channel_id="UCP-Ng5SXUEt0VE-TXqRdL6g",
    )
    video_store.update_status("lego1234567", "approved")

    state = SimpleNamespace(video_store=video_store, word_filter_cache=None)

    active = build_active_row(state)
    assert any(v["video_id"] == "lego1234567" for v in active)


# --- channel phase-out ---

START, END = 1_000_000.0, 1_000_000.0 + 86400.0


def _phaseout_state(video_store, n=40):
    """Two allowed channels with n cached videos each; Slurry is phasing out."""
    from web.cache import init_app_state
    for name, cid in (("Slurry", "UC1"), ("Other", "UC2")):
        video_store.add_channel(name, "allowed", channel_id=cid)
    video_store.start_phaseout("Slurry", "UC1", START, END)
    state = SimpleNamespace(video_store=video_store)
    init_app_state(state)
    state.channel_caches["default"] = {
        "channels": {
            name: [{"video_id": f"{name[:1]}{i:03d}", "title": f"v{i}", "channel_name": name,
                    "channel_id": cid, "timestamp": i} for i in range(n)]
            for name, cid in (("Slurry", "UC1"), ("Other", "UC2"))
        },
        "shorts": {}, "id_to_name": {"UC1": "Slurry", "UC2": "Other"}, "updated_at": 1.0,
    }
    return state


def _count(videos, channel):
    return sum(v["channel_name"] == channel for v in videos)


def test_catalog_share_falls_and_other_channel_untouched(video_store, monkeypatch):
    from web.cache import build_catalog
    state = _phaseout_state(video_store)
    seen = []
    for frac in (0.0, 0.5, 0.9, 1.0):
        monkeypatch.setattr("web.cache.time.time", lambda f=frac: START + f * 86400)
        cat = build_catalog(state)
        seen.append(_count(cat, "Slurry"))
        assert _count(cat, "Other") == 40
    assert seen[0] == 40 and seen[-1] == 0
    assert seen == sorted(seen, reverse=True)
    assert 10 <= seen[1] <= 30


def test_channel_page_and_approved_videos_are_filtered(video_store, monkeypatch):
    from web.cache import build_catalog
    state = _phaseout_state(video_store, n=0)
    for i in range(30):
        video_store.add_video(f"app{i:03d}", f"a{i}", "Slurry", channel_id="UC1")
        video_store.update_status(f"app{i:03d}", "approved")
    monkeypatch.setattr("web.cache.time.time", lambda: START)
    assert len(build_catalog(state, channel_filter="Slurry")) == 30
    monkeypatch.setattr("web.cache.time.time", lambda: START + 0.5 * 86400)
    assert 5 <= len(build_catalog(state, channel_filter="Slurry")) <= 25
    monkeypatch.setattr("web.cache.time.time", lambda: END)
    assert build_catalog(state, channel_filter="Slurry") == []
    assert build_catalog(state) == []


def test_other_profile_not_affected(video_store, monkeypatch):
    from web.cache import build_catalog
    state = _phaseout_state(video_store)
    state.channel_caches["kid2"] = state.channel_caches["default"]
    monkeypatch.setattr("web.cache.time.time", lambda: END)
    assert _count(build_catalog(state, profile_id="kid2"), "Slurry") == 40


def test_active_row_and_shorts_are_filtered(video_store, monkeypatch):
    from web.cache import build_shorts_catalog
    state = _phaseout_state(video_store, n=0)
    for i in range(10):
        video_store.add_video(f"app{i:03d}", f"a{i}", "Slurry", channel_id="UC1")
        video_store.update_status(f"app{i:03d}", "approved")
        video_store.add_video(f"sho{i:03d}", f"s{i}", "Slurry", channel_id="UC1", is_short=True)
        video_store.update_status(f"sho{i:03d}", "approved")
    video_store.set_setting("default:shorts_enabled", "true")
    monkeypatch.setattr("web.cache.time.time", lambda: START)
    assert len(build_active_row(state)) == 10
    assert len(build_shorts_catalog(state)) == 10
    monkeypatch.setattr("web.cache.time.time", lambda: END)
    assert build_active_row(state) == []
    assert build_shorts_catalog(state) == []
