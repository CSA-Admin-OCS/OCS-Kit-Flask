from datetime import datetime, timedelta, timezone
from uuid import uuid4

from conftest import ADMIN, MEMBER, login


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
