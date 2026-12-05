"""Country core controls and port pages: seed content validates, broken refs fail."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from app.static_extras import ExtrasError, build_extras

from .conftest import SEED


def _cards() -> list[dict]:
    cards = []
    for path in sorted((SEED / "entries").glob("*.json")):
        raw = json.loads(path.read_text("utf-8"))
        cards.append(
            {
                "slug": raw["slug"],
                "title": raw["title"],
                "countries": raw["countries"],
                "last_verified": raw["lastVerified"],
            }
        )
    return cards


def test_seed_extras_validate_and_link_back() -> None:
    extras = build_extras(SEED, _cards())
    codes = [c["code"] for c in extras["controls"]]
    assert codes == ["NG", "GH", "KE", "TZ", "UG", "ZA", "AO", "MZ", "CV", "GW", "ST"]
    for card in extras["controls"]:
        assert card["entry_count"] >= 1
        assert card["last_verified"]
        assert all(row["entry_title"] for row in card["controls"])
    # 港口按国家卡顺序排列；每页都有官方来源和关联条目
    assert [p["slug"] for p in extras["ports"]] == [
        "lagos-apapa",
        "tema",
        "mombasa",
        "dar-es-salaam",
        "durban",
    ]
    for page in extras["port_pages"].values():
        assert page["sources"] and page["related_entries"]
        assert all(s["url"].startswith("https://") for s in page["sources"])
    ids = [s["id"] for p in extras["port_pages"].values() for s in p["sources"]]
    assert len(ids) == len(set(ids))


def _copy_seed(tmp_path: Path) -> Path:
    target = tmp_path / "seed"
    shutil.copytree(SEED, target)
    return target


def test_control_pointing_at_other_country_entry_fails(tmp_path: Path) -> None:
    seed = _copy_seed(tmp_path)
    path = seed / "country_controls.json"
    data = json.loads(path.read_text("utf-8"))
    data[0]["controls"][0]["entry"] = "kenya-pvoc-building-materials"
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    with pytest.raises(ExtrasError) as exc:
        build_extras(seed, _cards())
    assert any("不涉及 NG" in line for line in exc.value.errors)


def test_port_without_sources_or_unknown_entry_fails(tmp_path: Path) -> None:
    seed = _copy_seed(tmp_path)
    path = seed / "ports" / "tema.json"
    data = json.loads(path.read_text("utf-8"))
    data["sources"] = []
    data["relatedEntries"] = ["no-such-entry"]
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    with pytest.raises(ExtrasError) as exc:
        build_extras(seed, _cards())
    joined = "\n".join(exc.value.errors)
    assert "至少一条官方来源" in joined
    assert "no-such-entry" in joined
