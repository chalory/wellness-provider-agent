import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.config import GOOGLE_CREDENTIALS_PATH, GOOGLE_CALENDAR_ID

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def get_calendar_service():
    """Build an authenticated Google Calendar API client."""
    try:
        creds = Credentials.from_service_account_file(GOOGLE_CREDENTIALS_PATH, scopes=SCOPES)
        return build("calendar", "v3", credentials=creds)
    except FileNotFoundError:
        raise RuntimeError(f"Google credentials file not found at {GOOGLE_CREDENTIALS_PATH}")
    except Exception as e:
        raise RuntimeError(f"Failed to initialize Google Calendar client: {e}")


def get_availability(
    calendar_id: str = GOOGLE_CALENDAR_ID,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    timezone_str: str = "America/Los_Angeles",
) -> list[dict]:
    """
    Fetch busy times from Google Calendar and compute available slots.

    Args:
        calendar_id: The calendar to check
        start: Start of the window (defaults to now)
        end: End of the window (defaults to 7 days from now)
        timezone_str: IANA timezone for the provider

    Returns:
        List of busy periods: [{"start": iso_str, "end": iso_str}, ...]
    """
    service = get_calendar_service()

    if start is None:
        start = datetime.now(timezone.utc)
    if end is None:
        end = start + timedelta(days=7)

    try:
        events_result = service.events().list(
            calendarId=calendar_id,
            timeMin=start.isoformat(),
            timeMax=end.isoformat(),
            singleEvents=True,
            orderBy="startTime",
            timeZone=timezone_str,
        ).execute()
    except HttpError as e:
        if e.resp.status == 404:
            raise ValueError(f"Calendar not found: {calendar_id}")
        if e.resp.status == 401:
            raise PermissionError("Google Calendar credentials expired or invalid")
        raise RuntimeError(f"Google Calendar API error: {e}")

    events = events_result.get("items", [])
    busy = []
    for event in events:
        event_start = event["start"].get("dateTime", event["start"].get("date"))
        event_end = event["end"].get("dateTime", event["end"].get("date"))
        busy.append({"start": event_start, "end": event_end, "summary": event.get("summary", "")})

    return busy


def create_booking(
    summary: str,
    start_time: str,
    end_time: str,
    attendees: list[str],
    calendar_id: str = GOOGLE_CALENDAR_ID,
    timezone_str: str = "America/Los_Angeles",
) -> dict:
    """
    Create a calendar event after verifying no double-booking.

    Args:
        summary: Event title
        start_time: ISO 8601 start time
        end_time: ISO 8601 end time
        attendees: List of email addresses
        calendar_id: Target calendar
        timezone_str: IANA timezone

    Returns:
        Created event data from Google Calendar API

    Raises:
        ValueError: if the slot is already booked (double-booking prevention)
    """
    service = get_calendar_service()

    # Double-booking check: query for overlapping events
    try:
        conflicts = service.events().list(
            calendarId=calendar_id,
            timeMin=start_time,
            timeMax=end_time,
            singleEvents=True,
        ).execute()
    except HttpError as e:
        raise RuntimeError(f"Failed to check availability: {e}")

    if conflicts.get("items"):
        raise ValueError(
            f"Time slot conflict: {len(conflicts['items'])} existing event(s) "
            f"overlap with {start_time} - {end_time}"
        )

    event_body = {
        "summary": summary,
        "start": {"dateTime": start_time, "timeZone": timezone_str},
        "end": {"dateTime": end_time, "timeZone": timezone_str},
        "attendees": [{"email": email} for email in attendees],
    }

    try:
        event = service.events().insert(calendarId=calendar_id, body=event_body).execute()
    except HttpError as e:
        if e.resp.status == 409:
            raise ValueError("Calendar conflict detected by Google")
        raise RuntimeError(f"Failed to create event: {e}")

    logger.info(f"Created booking: {event.get('htmlLink')}")
    return {"event_id": event["id"], "link": event.get("htmlLink", ""), "status": "confirmed"}


def cancel_booking(
    event_id: str,
    calendar_id: str = GOOGLE_CALENDAR_ID,
) -> dict:
    """Cancel an existing calendar event."""
    service = get_calendar_service()

    try:
        service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
    except HttpError as e:
        if e.resp.status == 404:
            raise ValueError(f"Event not found: {event_id}")
        if e.resp.status == 410:
            return {"status": "already_cancelled", "event_id": event_id}
        raise RuntimeError(f"Failed to cancel event: {e}")

    logger.info(f"Cancelled booking: {event_id}")
    return {"status": "cancelled", "event_id": event_id}


def reschedule_booking(
    event_id: str,
    new_start: str,
    new_end: str,
    calendar_id: str = GOOGLE_CALENDAR_ID,
    timezone_str: str = "America/Los_Angeles",
) -> dict:
    """Reschedule an event after checking the new slot is open."""
    service = get_calendar_service()

    # Check if new slot is free
    try:
        conflicts = service.events().list(
            calendarId=calendar_id,
            timeMin=new_start,
            timeMax=new_end,
            singleEvents=True,
        ).execute()
    except HttpError as e:
        raise RuntimeError(f"Failed to check new slot: {e}")

    # Filter out the event being rescheduled from conflicts
    real_conflicts = [e for e in conflicts.get("items", []) if e["id"] != event_id]
    if real_conflicts:
        raise ValueError(f"New time slot has {len(real_conflicts)} conflict(s)")

    try:
        updated = service.events().patch(
            calendarId=calendar_id,
            eventId=event_id,
            body={
                "start": {"dateTime": new_start, "timeZone": timezone_str},
                "end": {"dateTime": new_end, "timeZone": timezone_str},
            },
        ).execute()
    except HttpError as e:
        if e.resp.status == 404:
            raise ValueError(f"Event not found: {event_id}")
        raise RuntimeError(f"Failed to reschedule: {e}")

    logger.info(f"Rescheduled booking {event_id} to {new_start}")
    return {"status": "rescheduled", "event_id": event_id, "new_start": new_start, "new_end": new_end}
