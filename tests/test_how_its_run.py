"""Section 9: the How it's run page's org chart and model cards match the code, and every link points to a real file."""

import json
from pathlib import Path

from insurer.agents import AGENTS

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/DavidALADE/lifeinsurance/blob/main/"
DATA = json.loads((ROOT / "site" / "data" / "how-its-run.json").read_text())


def test_every_agent_is_on_the_org_chart_with_its_current_version_and_owner():
    shown = {a["agent"]: a for a in DATA["agents"]}
    assert set(shown) == set(AGENTS)
    for name, cls in AGENTS.items():
        assert shown[name]["version"] == cls.version and shown[name]["accountable"] == cls.owner


def test_every_link_to_the_repository_points_to_a_file_that_exists():
    links = [a["code"] for a in DATA["agents"]] + [u for c in DATA["cards"] for u in c["code"] + c["tests"] + [c["validation"]]]
    links += [s["url"] for s in DATA["sources"].values()]
    for url in links:
        if url.startswith(REPO):
            assert (ROOT / url[len(REPO):]).exists(), url


def test_every_card_names_its_sources_and_where_a_person_signs():
    for c in DATA["cards"]:
        assert all(k in DATA["sources"] for k in c["sources"]), c["id"]
        assert c["human"] and c["purpose"] and c["limits"], c["id"]
