"""Channel phase-out mixin: /phaseout command and the deadline loop that removes the channel."""

import asyncio
import logging
import re
import time
from datetime import datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

from data import phaseout as po

logger = logging.getLogger(__name__)

PHASEOUT_DEFAULT_DAYS = 1
PHASEOUT_MAX_DAYS = 30
PHASEOUT_POLL_SEC = 60
_DAYS_RE = re.compile(r"(\d{1,3})d", re.IGNORECASE)


def phaseout_end(now: float, days: int, tz_name: str = "") -> float:
    """UTC epoch of local midnight at the end of day N, counting today as day 1."""
    try:
        tz = ZoneInfo(tz_name) if tz_name else timezone.utc
    except Exception:
        logger.warning("Invalid timezone %r, falling back to UTC", tz_name)
        tz = timezone.utc
    today = datetime.fromtimestamp(now, tz).date()
    return datetime.combine(today + timedelta(days=days), dtime(0, 0), tzinfo=tz).timestamp()


class PhaseoutMixin:
    """/phaseout <channel> [Nd]: a falling share of a channel's videos, then removal at midnight."""

    def _phaseout_when(self, ts: float) -> str:
        """Local date and time of a phase-out end, e.g. 'Dec 29 00:00'."""
        tz = self._get_tz()
        try:
            zone = ZoneInfo(tz) if tz else timezone.utc
        except Exception:
            zone = timezone.utc
        dt = datetime.fromtimestamp(ts, zone)
        return f"{self.format_month_day(dt.strftime('%Y-%m-%d'))} {self.fmt_time(dt.strftime('%H:%M'))}"

    def _phaseout_usage(self) -> str:
        return self.tr("Usage: /phaseout <channel> [Nd] (1-30 days, default 1d), /phaseout cancel <channel>, /phaseout")

    async def _cmd_phaseout(self, update, context) -> None:
        if not self._check_admin(update):
            return

        async def _inner(update, context, cs, profile):
            reply = update.effective_message.reply_text
            args = context.args or []
            if not args:
                await self._phaseout_status(reply, cs)
            elif args[0].lower() == "cancel":
                await self._phaseout_cancel(reply, " ".join(args[1:]).strip(), cs)
            else:
                await self._phaseout_start(reply, args, cs)

        await self._with_child_context(update, context, _inner)

    async def _phaseout_status(self, reply, cs) -> None:
        rows = cs.get_phaseouts()
        if not rows:
            await reply(self.tr("No channels are being phased out. Start one: /phaseout <channel> [Nd]"))
            return
        now = time.time()
        lines = [self.tr("Phasing out:")]
        for r in rows:
            lines.append(self.tr("  {channel}: ends {when}, {pct}% visible now", channel=r["channel_name"],
                                 when=self._phaseout_when(r["ends_at"]),
                                 pct=po.visible_pct(now, r["started_at"], r["ends_at"])))
        await reply("\n".join(lines))

    async def _phaseout_cancel(self, reply, channel: str, cs) -> None:
        if not channel:
            await reply(self._phaseout_usage())
            return
        if cs.cancel_phaseout(channel):
            if self.on_channel_change:
                self.on_channel_change(cs.profile_id)
            await reply(self.tr("Phase-out cancelled: {channel}. All its videos are visible again.", channel=channel))
        else:
            await reply(self.tr("{channel} is not being phased out.", channel=channel))

    async def _phaseout_start(self, reply, args: list[str], cs) -> None:
        days = PHASEOUT_DEFAULT_DAYS
        if len(args) > 1 and _DAYS_RE.fullmatch(args[-1]):
            days = int(args[-1][:-1])
            args = args[:-1]
            if not 1 <= days <= PHASEOUT_MAX_DAYS:
                await reply(self._phaseout_usage())
                return
        channel = " ".join(args).strip()
        key = channel.casefold()
        found = next(((n, cid) for n, cid, handle, _c in cs.get_channels_with_ids("allowed")
                      if n.casefold() == key or (handle or "").casefold() == key), None)
        if not found:
            await reply(self.tr("Channel not allowed: {channel}. Use /channel to see all channels.", channel=channel))
            return
        name, channel_id = found
        existing = po.match(cs.get_phaseouts(), name, channel_id)
        if existing:
            await reply(self.tr("{channel} is already being phased out. It ends {when}. Cancel first to change it: /phaseout cancel {channel}",
                                channel=name, when=self._phaseout_when(existing["ends_at"])))
            return
        now = time.time()
        ends_at = phaseout_end(now, days, self._get_tz())
        if not cs.start_phaseout(name, channel_id, now, ends_at):
            await reply(self.tr("{channel} is already being phased out.", channel=name))
            return
        if self.on_channel_change:
            self.on_channel_change(cs.profile_id)
        await reply(self.tr("Phasing out {channel}. The child sees fewer of its videos until {when}, then the channel is removed. Cancel: /phaseout cancel {channel}",
                            channel=name, when=self._phaseout_when(ends_at)))

    # --- Deadline loop ---

    async def _phaseout_loop(self) -> None:
        """Remove channels whose phase-out has ended. Runs at once (offline catch-up), then every minute."""
        while True:
            try:
                await self._phaseout_pass()
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning("Phase-out check failed: %s", type(e).__name__)
            await asyncio.sleep(PHASEOUT_POLL_SEC)

    async def _phaseout_pass(self) -> None:
        now = time.time()
        for row in self.video_store.get_all_phaseouts():
            if row["ends_at"] <= now:
                try:
                    await self._finish_phaseout(row)
                except Exception as e:     # the next pass retries
                    logger.warning("Phase-out removal failed: %s", type(e).__name__)

    async def _finish_phaseout(self, row: dict) -> None:
        """Remove the channel as /channel unallow does, clear the phase-out and tell the admin."""
        pid, name = row["profile_id"], row["channel_name"]
        cs = self._child_store(pid)
        removed, deleted = self._remove_allowed_channel(cs, name)
        if not removed:
            cs.cancel_phaseout(name)     # the channel is gone already: drop the stale row
        if self.on_channel_change:
            self.on_channel_change(pid)
        logger.info("Phase-out finished, channel removed (%d videos deleted)", deleted)
        if not removed or not self._app:
            return
        profile = self.video_store.get_profile(pid)
        label = self._ctx_label(profile) if profile else ""
        text = self.tr("Phase-out finished: {channel} is removed from the allowlist.{extra}{label}",
                       channel=name, label=label,
                       extra=self.tr(" Deleted {count} {word} from catalog.", count=deleted,
                                     word=self.tr("video") if deleted == 1 else self.tr("videos")) if deleted else "")
        try:
            await self._app.bot.send_message(chat_id=self.admin_chat_target, text=text)
        except Exception as e:
            logger.error("Failed to send phase-out message: %s", type(e).__name__)
