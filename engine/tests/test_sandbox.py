import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from insurer.sandbox.server import Sandbox, make_handler


@pytest.fixture(scope="module")
def base_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Sandbox(today="2027-01-01")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def call(base, method, path, body=None):
    req = urllib.request.Request(base + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


APP = {
    "applicant": {"first_name": "Alex", "last_name": "Example", "date_of_birth": "1990-05-17", "occupation_class": 1},
    "cover": {"sum_assured": 250000, "term_years": 25},
    "health": {"height_cm": 175, "weight_kg": 75, "smoker": False, "units_alcohol_per_week": 8, "conditions": []},
}


def test_page_and_about(base_url):
    with urllib.request.urlopen(base_url + "/") as r:
        assert b"public sandbox" in r.read()
    status, about = call(base_url, "GET", "/api/about")
    assert status == 200 and "Simulation only" in about["disclaimer"]


def test_apply_explain_accept_replay_verify(base_url):
    status, case = call(base_url, "POST", "/api/applications", APP)
    assert status == 201 and case["status"] == "quoted"
    assert any(s["kind"] == "outcome" for s in case["explanation"])
    text = json.dumps(case)
    assert not any(k in text for k in ("weight_kg", "height_cm", "units_alcohol", "conditions"))
    status, case = call(base_url, "POST", f"/api/cases/{case['case_id']}/accept")
    assert case["status"] == "policy_issued"
    assert call(base_url, "GET", f"/api/cases/{case['case_id']}/replay")[1]["match"]
    assert call(base_url, "GET", "/api/ledger/verify")[1]["ok"]


def test_review_queue(base_url):
    app = json.loads(json.dumps(APP))
    app["cover"]["sum_assured"] = 900000
    _, case = call(base_url, "POST", "/api/applications", app)
    assert case["status"] == "pending_human"
    queue = call(base_url, "GET", "/api/reviews")[1]
    assert any(r["case_id"] == case["case_id"] for r in queue)
    status, err = call(base_url, "POST", f"/api/reviews/{case['case_id']}",
                       {"reviewer": "A", "role": "Underwriter", "approve": True})
    assert status == 400
    status, done = call(base_url, "POST", f"/api/reviews/{case['case_id']}",
                        {"reviewer": "A", "role": "Chief Underwriting Officer", "approve": True})
    assert status == 200 and done["status"] == "quoted"


def test_bad_input_is_rejected(base_url):
    bad = json.loads(json.dumps(APP))
    bad["health"]["height_cm"] = "tall"
    assert call(base_url, "POST", "/api/applications", bad)[0] == 400
    assert call(base_url, "GET", "/api/cases/C999999")[0] == 404


def test_random_applicant(base_url):
    status, case = call(base_url, "POST", "/api/applications/random", {"seed": 42})
    assert status == 201 and case["seed"] == 42
