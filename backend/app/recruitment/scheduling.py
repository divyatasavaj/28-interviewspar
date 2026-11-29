"""Bounded availability suggestions and private, manually imported calendar events."""
from datetime import datetime, timedelta, timezone
from bisect import bisect_right
from urllib.parse import urlsplit

from app.recruitment.core import key

SLOT_LIMIT = 24
SLOT_STEP = timedelta(minutes=15)
SLOT_HORIZON = timedelta(days=30)
CONFIRMED_STATES = {"scheduled", "in_progress", "evaluated", "reviewed", "correction_requested", "no_show"}


def suggested_slots(candidate_windows, professional_windows, busy, duration_minutes, current):
    """Suggest UTC grid slots; never combine separate windows into a longer window.

    Suggestions are advisory. The transactional assignment operation rechecks
    availability, independence and conflicts when a company saves an offer.
    """
    duration = timedelta(minutes=duration_minutes)
    horizon = current + SLOT_HORIZON
    overlaps = sorted({
        (max(candidate["start"], professional["start"], current),
         min(candidate["end"], professional["end"], horizon))
        for candidate in candidate_windows for professional in professional_windows
        if max(candidate["start"], professional["start"], current) + duration
        <= min(candidate["end"], professional["end"], horizon)
    })
    occupied = []
    for begin, stop in sorted((row["start"], row["end"]) for row in busy):
        if occupied and begin <= occupied[-1][1]:
            occupied[-1] = (occupied[-1][0], max(stop, occupied[-1][1]))
        else:
            occupied.append((begin, stop))
    occupied_ends = [stop for _, stop in occupied]
    suggestions, seen = [], set()
    step_seconds = int(SLOT_STEP.total_seconds())
    for lower, upper in overlaps:
        # Strictly future, aligned quarter hours in UTC for stable deduplication.
        seconds = int(lower.timestamp())
        aligned = (seconds // step_seconds + 1) * step_seconds
        if lower > current and lower.timestamp() % step_seconds == 0:
            aligned = seconds
        start = datetime.fromtimestamp(aligned, timezone.utc)
        while start + duration <= upper:
            end = start + duration
            if start not in seen:
                seen.add(start)
                next_busy = bisect_right(occupied_ends, start)
                if next_busy == len(occupied) or occupied[next_busy][0] >= end:
                    suggestions.append({"start": start, "end": end})
                    if len(suggestions) == SLOT_LIMIT:
                        return suggestions
            start += SLOT_STEP
    return suggestions


def calendar_text(value):
    """RFC 5545 TEXT escaping; user content cannot add calendar properties."""
    value = str(value).replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(character for character in value if ord(character) >= 32 or character == "\n")
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold_line(value):
    """Fold at 75 UTF-8 octets, including the continuation space."""
    lines, current, size = [], "", 0
    for character in value:
        width = len(character.encode("utf-8"))
        if size + width > 75:
            lines.append(current)
            current, size = " ", 1
        current += character
        size += width
    return "\r\n".join([*lines, current])


def calendar_document(booking, current):
    def stamp(value):
        if value.tzinfo is None:
            raise ValueError("Calendar timestamps must be timezone-aware")
        return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    cancelled = booking["status"] == "cancelled"
    description = ("This interview was cancelled. Remove or update your previous calendar event."
                   if cancelled else "Recruitment interview. Check InterviewSpar for the latest schedule and feedback.")
    meeting = booking.get("meeting_url", "")
    parsed = urlsplit(meeting)
    safe_meeting = (not cancelled and parsed.scheme == "https" and parsed.hostname
                    and not parsed.username and not parsed.password
                    and not any(ord(character) < 32 for character in meeting))
    if safe_meeting:
        description += "\nCompany meeting: " + meeting
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//InterviewSpar//Recruitment//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
        "UID:" + key("calendar", booking["_id"]) + "@interviewspar",
        "DTSTAMP:" + stamp(booking.get("updated_at") or current),
        "DTSTART:" + stamp(booking["start"]), "DTEND:" + stamp(booking["end"]),
        "SEQUENCE:" + str(booking.get("version", 0)),
        "STATUS:" + ("CANCELLED" if cancelled else "CONFIRMED"),
        "SUMMARY:" + calendar_text(booking["job_snapshot"]["title"] + " · " + booking["org_name"]),
        "DESCRIPTION:" + calendar_text(description),
    ]
    if safe_meeting:
        lines.append("URL:" + meeting)
    # No ATTENDEE or ORGANIZER: importing a private file must not send invitations.
    return "\r\n".join(fold_line(line) for line in [*lines, "END:VEVENT", "END:VCALENDAR"]) + "\r\n"
