from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError

from __init__ import db
from api.authorize import auth_required
from model.business_site import BusinessSite
from roles import admin_role, member_role, staff_role

business_site = Blueprint("business_site", __name__, url_prefix="/api/business-site")


def text_field(data, key, limit, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        raise ValueError(f"{key} must be {'non-empty ' if required else ''}text up to {limit} characters.")
    return value.strip()


def timestamp(data, key, required=False):
    value = text_field(data, key, 40, required)
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds")
    except (ValueError, OverflowError):
        raise ValueError(f"{key} must be a date and time with a time zone.") from None


def objects(data, key, limit):
    values = data.get(key)
    if not isinstance(values, list) or len(values) > limit or any(not isinstance(value, dict) for value in values):
        raise ValueError(f"{key} must be a list of at most {limit} entries.")
    return values


def image_url(photo):
    value = text_field(photo, "url", 2048, required=True)
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or "\\" in value:
        raise ValueError("Use a public HTTPS image URL without credentials.")
    return value


def normalize(data):
    ticker = data.get("ticker")
    if type(ticker) is not bool:
        raise ValueError("ticker must be true or false.")
    accent = text_field(data, "accent", 7, required=True)
    if len(accent) != 7 or accent[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in accent[1:]):
        raise ValueError("Choose a six-digit accent color.")
    events = []
    seen = set()
    for event in objects(data, "events", 150):
        event_id = str(UUID(text_field(event, "id", 36, required=True)))
        if event_id in seen:
            raise ValueError("Event IDs must be unique.")
        seen.add(event_id)
        starts = timestamp(event, "starts", required=True)
        ends = timestamp(event, "ends", required=True)
        publish = timestamp(event, "publish")
        if ends <= starts or (publish and publish >= ends):
            raise ValueError("Events must end after they start and after their scheduled publication.")
        if type(event.get("published")) is not bool:
            raise ValueError("published must be true or false.")
        if type(event.get("shared", False)) is not bool:
            raise ValueError("shared must be true or false.")
        events.append({
            "id": event_id,
            "title": text_field(event, "title", 120, required=True),
            "description": text_field(event, "description", 1600),
            "location": text_field(event, "location", 160),
            "starts": starts,
            "ends": ends,
            "publish": publish,
            "published": event["published"],
            "shared": event.get("shared", False),
            "photos": [
                {"url": image_url(photo), "alt": text_field(photo, "alt", 180, required=True)}
                for photo in objects(event, "photos", 12)
            ],
        })
    return {
        "name": text_field(data, "name", 100, required=True),
        "intro": text_field(data, "intro", 1200),
        "accent": accent,
        "ticker": ticker,
        "events": events,
    }


def load():
    saved = db.session.get(BusinessSite, 1)
    if saved:
        return saved.revision, saved.content
    return 0, {
        "name": current_app.config.get("ORG_NAME") or "Our community",
        "intro": "",
        "accent": "#eb855d",
        "ticker": True,
        "events": [],
    }


def response(data):
    result = jsonify(data)
    result.headers["Cache-Control"] = "no-store"
    return result


@business_site.get("")
def public_site():
    _, content = load()
    now = datetime.now(timezone.utc)
    now_string = now.isoformat(timespec="milliseconds")
    cutoff = (now - timedelta(days=90)).isoformat(timespec="milliseconds")
    events = sorted(
        (event for event in content["events"]
         if event["published"] and event["publish"] <= now_string),
        key=lambda event: event["starts"],
    )
    return response({
        **content,
        "events": [
            {key: value for key, value in event.items() if key not in ("photos", "shared")}
            for event in events if event["ends"] > now_string
        ],
        "gallery": sorted(
            (event for event in events if cutoff <= event["ends"] <= now_string and event["photos"]),
            key=lambda event: event["ends"], reverse=True,
        ),
    })


@business_site.get("/admin")
@auth_required(admin_role())
def admin_site():
    revision, content = load()
    return response({"revision": revision, **content})


@business_site.put("/admin")
@auth_required(admin_role())
def save_site():
    # Require JSON so cross-origin browser writes must pass the app's CORS preflight.
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("revision")) is not int or data["revision"] < 0:
        return {"message": "Send the site document with its current revision."}, 400
    try:
        content = normalize(data)
    except ValueError as error:
        return {"message": str(error)}, 400

    return save_content(data["revision"], content)


@business_site.get("/calendar/public")
def public_calendar():
    _, content = load()
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    return response(calendar_entries(
        event for event in content["events"] if event["published"] and event["publish"] <= now
    ))


@business_site.get("/calendar/shared")
@auth_required(member_role())
def shared_calendar():
    _, content = load()
    return response(calendar_entries(event for event in content["events"] if event.get("shared")))


def calendar_entries(events):
    return [
        {key: event[key] for key in ("id", "title", "description", "location", "starts", "ends")}
        for event in events
    ]


@business_site.get("/calendar/manage")
@auth_required(staff_role())
def calendar_access():
    return response({"canSchedule": True})


@business_site.post("/calendar/manage")
@auth_required(staff_role())
def schedule_events():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"message": "Send the events to schedule as JSON."}, 400
    revision, content = load()
    try:
        entries = objects(data, "events", 52)
        if not entries or any(not (entry.get("shared") is True or entry.get("published") is True)
                              for entry in entries):
            raise ValueError("Choose a calendar for each event.")
        additions = normalize({**content, "events": entries})["events"]
        existing = {entry["id"]: entry for entry in content["events"]}
        if any(entry["id"] in existing and existing[entry["id"]] != entry for entry in additions):
            return {"message": "An event with this ID was already saved."}, 409
        additions = [entry for entry in additions if entry["id"] not in existing]
        if additions:
            updated = normalize({**content, "events": content["events"] + additions})
            saved = save_content(revision, updated)
            if isinstance(saved, tuple):
                return saved
    except ValueError as error:
        return {"message": str(error)}, 400
    return response({"scheduled": len(entries)})


@business_site.put("/calendar/manage/<event_id>")
@auth_required(staff_role())
def update_calendar_event(event_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"message": "Send the updated event as JSON."}, 400
    revision, content = load()
    index = next((i for i, entry in enumerate(content["events"]) if entry["id"] == event_id), None)
    if index is None:
        return {"message": "Event not found."}, 404
    existing = content["events"][index]
    merged = {
        **existing,
        **{k: data[k] for k in ("title", "description", "location", "starts", "ends", "publish", "published", "shared")
           if k in data},
        "id": event_id,
        "photos": existing.get("photos", []),
    }
    if not (merged.get("shared") is True or merged.get("published") is True):
        return {"message": "Choose a calendar for this event."}, 400
    try:
        events = list(content["events"])
        events[index] = merged
        updated = normalize({**content, "events": events})
        saved = save_content(revision, updated)
        if isinstance(saved, tuple):
            return saved
    except ValueError as error:
        return {"message": str(error)}, 400
    return response({"updated": event_id})


@business_site.delete("/calendar/manage/<event_id>")
@auth_required(staff_role())
def delete_calendar_event(event_id):
    revision, content = load()
    events = [entry for entry in content["events"] if entry["id"] != event_id]
    if len(events) == len(content["events"]):
        return {"message": "Event not found."}, 404
    updated = normalize({**content, "events": events})
    saved = save_content(revision, updated)
    if isinstance(saved, tuple):
        return saved
    return response({"deleted": event_id})


def save_content(revision, content):
    conflict = {"message": "Another edit was saved first. Reload the editor before saving again."}
    if revision == 0:
        db.session.add(BusinessSite(id=1, revision=1, content=content))
    else:
        updated = BusinessSite.query.filter_by(id=1, revision=revision).update({
            "revision": revision + 1, "content": content,
        })
        if not updated:
            return conflict, 409
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if revision == 0 and db.session.get(BusinessSite, 1):
            return conflict, 409
        raise
    return response({"revision": revision + 1, **content})
