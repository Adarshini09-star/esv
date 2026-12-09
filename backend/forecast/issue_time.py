"""The issue-time contract: every forecast is issued at exactly 08:00 IST (config.ISSUE_TIME_OF_DAY_IST). One implementation, used by the API,
the feature pipeline and the label rules, so all of them work from the same validated timestamp."""
from __future__ import annotations

from datetime import date, datetime, timezone

from .config import IST, ISSUE_TIME_OF_DAY_IST

_HM = ISSUE_TIME_OF_DAY_IST.strftime("%H:%M")
_UTC = (datetime.combine(date(2000, 1, 1), ISSUE_TIME_OF_DAY_IST, tzinfo=IST).astimezone(timezone.utc)).strftime("%H:%M")
RULE = (f"Issue times must be exactly {_HM} IST with a UTC offset, e.g. 2019-08-01T{_HM}:00+05:30 "
        f"(or 2019-08-01T{_UTC}:00Z).")


class IssueTimeError(ValueError):
    pass


def validate(issue) -> datetime:
    """Return the issue time in IST, or raise IssueTimeError. Accepts an ISO 8601 string or a datetime; the instant
    must equal the configured issue time (08:00:00 IST = 02:30:00 UTC). Dates without a time, and times without an offset, are refused."""
    if isinstance(issue, str):
        try:
            issue = datetime.fromisoformat(issue.strip().replace("Z", "+00:00"))
        except ValueError:
            raise IssueTimeError(f"issue_time is not an ISO 8601 timestamp. {RULE}")
    elif hasattr(issue, "to_pydatetime"):
        issue = issue.to_pydatetime()
    if not isinstance(issue, datetime):
        raise IssueTimeError(f"issue_time must be a timestamp, not a date. {RULE}")
    if issue.tzinfo is None or issue.utcoffset() is None:
        raise IssueTimeError(f"issue_time has no UTC offset. {RULE}")
    local = issue.astimezone(IST)
    if (local.hour, local.minute, local.second, local.microsecond) != (ISSUE_TIME_OF_DAY_IST.hour, ISSUE_TIME_OF_DAY_IST.minute, 0, 0):
        raise IssueTimeError(f"issue_time {issue.isoformat()} is {local.strftime('%H:%M:%S')} IST. {RULE}")
    return local


def for_date(d: date) -> datetime:
    return datetime.combine(d, ISSUE_TIME_OF_DAY_IST, tzinfo=IST)
