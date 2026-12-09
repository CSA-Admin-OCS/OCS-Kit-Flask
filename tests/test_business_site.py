from datetime import datetime, timedelta, timezone
from uuid import uuid4

from conftest import ADMIN, MEMBER, STAFF, login


def test_business_site_publication_lifecycle(app, monkeypatch):
    from api import business_site

    now = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)

    class EventClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(business_site, "datetime", EventClock)
    admin = login(app, ADMIN)
    member = login(app, MEMBER)
    public = login(app, None)
    url = "/api/business-site"
    editor = url + "/admin"

    assert public.get(url).status_code == 404
    assert admin.put("/api/kit/admin/kit", json={"kit": "business"}).status_code == 200
    assert public.get(editor).status_code == 401
    assert member.get(editor).status_code == 403
    assert member.put(editor, json={}).status_code == 403

    publish_at = now + timedelta(hours=1)
    starts_at = publish_at + timedelta(hours=1)
    ends_at = starts_at + timedelta(hours=1)
    photos = [{"url": "https://example.org/event.jpg", "alt": "Event participants"}]
    event = {
        "id": str(uuid4()),
        "title": "Open house",
        "starts": starts_at.isoformat(),
        "ends": ends_at.isoformat(),
        "publish": publish_at.isoformat(),
        "published": True,
        "photos": photos,
    }
    site = admin.get(editor).get_json()
    site.update(name="Community Hall", events=[
        event,
        {**event, "id": str(uuid4()), "title": "Draft", "published": False},
    ])
    saved = admin.put(editor, json=site)
    assert saved.status_code == 200
    assert admin.put(editor, json=site).status_code == 409

    result = public.get(url)
    assert result.headers["Cache-Control"] == "no-store"
    assert result.json["name"] == "Community Hall"
    assert result.json["events"] == result.json["gallery"] == []

    now = publish_at
    result = public.get(url).json
    assert [entry["title"] for entry in result["events"]] == ["Open house"]
    assert "photos" not in result["events"][0]
    assert result["gallery"] == []

    now = ends_at
    result = public.get(url).json
    assert result["events"] == []
    assert [(entry["title"], entry["photos"]) for entry in result["gallery"]] == [("Open house", photos)]

    now += timedelta(days=91)
    assert public.get(url).json["gallery"] == []


def test_calendar_roles_visibility_and_atomic_scheduling(app):
    admin, manager, member, public = (login(app, uid) for uid in (ADMIN, STAFF, MEMBER, None))
    assert admin.put("/api/kit/admin/kit", json={"kit": "business"}).status_code == 200
    base = "/api/business-site/calendar"
    manage = base + "/manage"
    assert public.get(base + "/shared").status_code == 401
    assert member.post(manage, json={}).status_code == 403
    assert admin.get(manage).status_code == manager.get(manage).status_code == 200
    assert manager.get("/api/business-site/admin").status_code == 403

    template = {
        "id": str(uuid4()), "title": "Team meeting",
        "starts": "2099-12-01T09:00:00-08:00", "ends": "2099-12-01T10:00:00-08:00",
        "shared": True, "published": False, "photos": [],
    }
    later = {**template, "id": str(uuid4()), "starts": "2099-12-08T09:00:00-08:00",
             "ends": "2099-12-08T10:00:00-08:00"}
    scheduled_public = {**template, "id": str(uuid4()), "title": "Open house",
                        "shared": False, "published": True, "publish": "2099-11-30T09:00:00-08:00"}
    baseline = member.get(base + "/shared").json
    assert manager.post(manage, json={"events": [template, {**later, "ends": later["starts"]}]}).status_code == 400
    assert member.get(base + "/shared").json == baseline

    batch = {"events": [template, later, scheduled_public]}
    assert manager.post(manage, json=batch).json == {"scheduled": 3}
    assert manager.post(manage, json=batch).json == {"scheduled": 3}
    result = member.get(base + "/shared")
    assert result.headers["Cache-Control"] == "no-store"
    assert {entry["id"] for entry in result.json} == {
        *(entry["id"] for entry in baseline), template["id"], later["id"],
    }
    assert not [entry for entry in public.get(base + "/public").json
                if entry["id"] in {event["id"] for event in batch["events"]}]

    assert member.put(f"{manage}/{template['id']}", json={"title": "Nope"}).status_code == 403
    assert member.delete(f"{manage}/{template['id']}").status_code == 403
    assert manager.put(f"{manage}/{template['id']}", json={"title": "Updated team meeting"}).json == {"updated": template["id"]}
    updated_entries = {entry["id"]: entry for entry in member.get(base + "/shared").json}
    assert updated_entries[template["id"]]["title"] == "Updated team meeting"
    assert manager.delete(f"{manage}/{template['id']}").json == {"deleted": template["id"]}
    assert template["id"] not in {entry["id"] for entry in member.get(base + "/shared").json}
