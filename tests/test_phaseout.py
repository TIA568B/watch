"""Tests for data/phaseout.py: the pure phase-out rule."""

from data import phaseout as po

START, END = 1000.0, 1000.0 + 86400.0


def _ids(n=200):
    return [f"vid{i:03d}" for i in range(n)]


class TestShare:
    def test_start_middle_end_after(self):
        assert po.share(START, START, END) == 1.0
        assert po.share((START + END) / 2, START, END) == 0.5
        assert po.share(END, START, END) == 0.0
        assert po.share(END + 5000, START, END) == 0.0

    def test_clock_moved_back_is_clamped(self):
        assert po.share(START - 999, START, END) == 1.0

    def test_empty_period_is_zero(self):
        assert po.share(START, START, START) == 0.0

    def test_visible_pct(self):
        assert po.visible_pct(START + 0.25 * 86400, START, END) == 75


class TestHiding:
    def test_hidden_set_only_grows(self):
        prev = set()
        for step in range(0, 101):
            now = START + (END - START) * step / 100
            hidden = {v for v in _ids() if po.is_hidden(v, now, START, END)}
            assert prev <= hidden
            prev = hidden
        assert prev == set(_ids())

    def test_nothing_hidden_at_start_everything_at_end(self):
        assert not any(po.is_hidden(v, START, START, END) for v in _ids())
        assert all(po.is_hidden(v, END, START, END) for v in _ids())

    def test_key_is_stable_and_in_range(self):
        k = po.hide_key("abc", START)
        assert k == po.hide_key("abc", START)
        assert 0.0 <= k < 1.0
        assert k != po.hide_key("abc", START + 1)

    def test_visible_count_close_to_share(self):
        ids = _ids(1000)
        now = START + 0.3 * 86400
        visible = sum(not po.is_hidden(v, now, START, END) for v in ids)
        assert abs(visible - 700) < 60


class TestMatch:
    P = [{"channel_name": "Slurry", "channel_id": "UC1", "started_at": START, "ends_at": END}]

    def test_by_id_then_name_case_insensitive(self):
        assert po.match(self.P, "Other", "UC1") is self.P[0]
        assert po.match(self.P, "slurry", None) is self.P[0]
        assert po.match(self.P, "SLURRY", "UC9") is self.P[0]

    def test_no_match(self):
        assert po.match(self.P, "Other", "UC2") is None
        assert po.match(self.P, None, None) is None


class TestFilter:
    def test_no_phaseouts_returns_same_list(self):
        vids = [{"video_id": "a", "channel_name": "X"}]
        assert po.filter_videos(vids, [], START) is vids

    def test_only_phasing_channel_is_filtered(self):
        p = [{"channel_name": "Slurry", "channel_id": "UC1", "started_at": START, "ends_at": END}]
        vids = [{"video_id": f"s{i}", "channel_name": "Slurry", "channel_id": "UC1"} for i in range(20)]
        vids += [{"video_id": f"o{i}", "channel_name": "Other", "channel_id": "UC2"} for i in range(20)]
        assert len(po.filter_videos(vids, p, START)) == 40
        left = po.filter_videos(vids, p, END)
        assert len(left) == 20 and all(v["channel_name"] == "Other" for v in left)
