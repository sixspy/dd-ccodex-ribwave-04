from pathlib import Path

from ribwave.domain.group_codec import GroupCodec
from ribwave.security.session_store import SessionStore


def test_login_boards_and_scrap_reasons(client, auth):
    me = client.get("/api/studio/me", headers=auth)
    assert me.status_code == 200
    assert me.json()["badge"] == "rib01"
    assert me.json()["desk"] == "主值"

    denied = client.post("/api/studio/login", json={"badge": "rib01", "pin": "nope"})
    assert denied.status_code == 401
    assert client.get("/api/studio/reels").status_code == 401

    reels = client.get("/api/studio/reels", headers=auth).json()
    assert any(row["reel_no"] == "JW-0801" and row["verdict"] == "aired" for row in reels)
    on_air = client.get("/api/studio/on-air", headers=auth).json()
    jiang = next(row for row in on_air if row["pi_hex"] == "C201" and row["group_type"] == 0)
    assert jiang["ps_assembled"] == "JIANGAN"
    assert jiang["af_plan"] == [88.0, 91.3, 94.6]
    assert any(row["pi_hex"] == "B812" and row["version"] == "B" for row in on_air)

    scrap = client.get("/api/studio/scrap", headers=auth).json()
    texts = " ".join(row["reason_text"] for row in scrap)
    assert "高过执照" in texts
    assert "还没进目录" in texts
    assert "校验字对不上" in texts

    power = client.get("/api/studio/power", headers=auth).json()
    alarms = {row["site_code"]: row["alarm"] for row in power}
    assert alarms["DOCK"] == "超执照"
    assert alarms["HILL"] == "平稳"
    assert alarms["MILL"] == "驻波偏高"


def test_decode_does_not_write_and_push_splits_air_from_scrap(client, auth):
    before = client.get("/api/studio/reels", headers=auth).json()
    codec = GroupCodec()
    group = codec.build_type0(0xB812, "B", 0, 9, 0, 1, 0, 1, None, "YT")
    rendered = codec.render(group)
    decoded = client.post("/api/studio/decode", headers=auth, json={"hex_body": rendered})
    assert decoded.status_code == 200
    assert decoded.json()["airable"] is True
    assert len(client.get("/api/studio/reels", headers=auth).json()) == len(before)

    pushed = client.post(
        "/api/studio/push",
        headers=auth,
        json={"reel_no": "JW-PUSH-1", "hex_body": rendered, "note": "县台补段"},
    )
    assert pushed.status_code == 200
    assert pushed.json()["on_air"]["pi_hex"] == "B812"
    assert pushed.json()["scrap"] is None

    bad = client.post(
        "/api/studio/push",
        headers=auth,
        json={"reel_no": "JW-PUSH-BAD", "hex_body": codec.corrupt_check(rendered), "note": "坏校验"},
    )
    assert bad.status_code == 200
    assert bad.json()["on_air"] is None
    assert bad.json()["scrap"]["reason_code"] == "CRC_FAIL"
    assert len(client.get("/api/studio/reels", headers=auth).json()) == len(before) + 2


def test_session_lives_in_sqlite(client, auth):
    token = auth["Authorization"].split(" ", 1)[1]
    found = SessionStore().resolve(client.app.state.settings.db_path, token)
    assert found is not None
    assert found["badge"] == "rib01"
    assert SessionStore().resolve(client.app.state.settings.db_path, "missing-token") is None


def test_architecture_is_not_the_old_feed_pair():
    root = Path(__file__).resolve().parents[1]
    assert not (root / "backend" / "ribwave" / "services" / "ingest.py").exists()
    assert not (root / "backend" / "ribwave" / "services" / "air.py").exists()
    assert not (root / "backend" / "ribwave" / "auth.py").exists()
    assert (root / "backend" / "ribwave" / "repos" / "reel_repo.py").exists()
    assert (root / "backend" / "ribwave" / "repos" / "air_repo.py").exists()
    assert (root / "backend" / "ribwave" / "usecases" / "submit_reel.py").exists()
    assert (root / "backend" / "ribwave" / "usecases" / "login_staff.py").exists()
    catalog = (root / "backend" / "ribwave" / "cuts" / "catalog.py").read_text(encoding="utf-8")
    assert "CUT_MODULES" not in catalog
    assert "glob" in catalog
    from ribwave.cuts.catalog import discover

    rows = discover()
    assert [row["id"] for row in rows] == list(range(1, 16))
    assert all(row["wired"] is False for row in rows if row["id"] != 4)
    assert next(row for row in rows if row["id"] == 4)["wired"] is True
