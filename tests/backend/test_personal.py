from pathlib import Path
from uuid import uuid4

from .test_jobs import MANUAL, finished, instance


def test_manual_decisions_detached_after_expiry():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path) as c:
        name = c.post("search", json=MANUAL).json()["id"]
        finished(c)
        first, second, _ = c.get("results/" + name).json()[0]["items"]
        clip = first["clip"]
        review = {
            "editing": "Отсутствует",
            "filming": "Среднее",
            "observations": ["Длинные паузы"],
            "note": "Свой комментарий",
            "decision": "Подходит",
        }
        assert c.put("review/no", json=review).status_code == 409
        assert c.put("review/" + clip, json=dict(review, score=80)).status_code == 422
        assert c.put("review/" + clip, json=review).is_success
        c.put("viewed/" + clip)
        c.put("collection/" + clip, json={"saved": True, "favorite": True})
        data = finished(c)
        assert data["viewed"] == [clip]
        assert second["clip"] not in data["reviews"]
        assert data["collections"][first["author"]]["item"]["video"] == first["video"]
        assert first["video"] not in str(data["reviews"])
        assert data["reviews"][clip]["source"] == "manual"
        assert data["reviews"][clip]["values"]["format"] is None
        with c.app.state.live.transaction() as db:
            db.execute("UPDATE records SET expires=1 WHERE expires IS NOT NULL")
    with instance(path) as c:
        data = finished(c)
        assert not data["collections"] and not data["cached"]
        assert data["reviews"][clip]["values"]["note"] == review["note"]
        assert first["video"] not in str(data)
        c.delete("review/" + clip)
        assert not finished(c)["reviews"]


def test_personal_presets_and_explicit_clear():
    path = Path(".runtime/tests") / f"{uuid4()}.sqlite"
    with instance(path) as c:
        preset = {
            "name": "Набор",
            "spec": {"mode": "topic", "queries": ["фраза"], "topics": ["IT"]},
        }
        c.put("presets", json=preset)
        assert finished(c)["presets"][0]["name"] == "Набор"
        c.request("DELETE", "presets", json=preset)
        assert not finished(c)["presets"]
        c.post("search", json=MANUAL)
        finished(c)
        c.delete("data")
        data = finished(c)
        assert (
            not data["history"] and data["quota"]["total"] == 1 and data["connection"]["available"]
        )
