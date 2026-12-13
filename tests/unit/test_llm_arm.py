"""A10: a/llm_arm.py (K3 ablation: rules vs one cheap LLM). Synthetic rows; HTTP is a fake, never the network."""
import csv
import json

import pytest

from a import llm_arm as L
from a.era_rules import ERA_IDS
from a.parse import OUTBREAK_FIELDS, write_csv
from tests.unit.test_matrix import row

KEY = "AIzaFAKE-test-key-0123456789"
SHA = "e" * 64
TEXT = "District RRT investigated the outbreak. 4 Stool samples were sent to DPHL. Health education given."
SPLIT = f"""# SPLIT
```csv
set,pdf_sha256,bulletin_year,epi_week,page,k
irr,{SHA},2024,30,3,2
holdout,{SHA},2024,30,4,3
holdout,{"f" * 64},2024,31,9,1
```
"""


def rows():
    def at(page, uid):                       # distinct text per row, so each row is its own cache entry
        return row("Kerala", uid=uid, page=page, sha=SHA, row_id=uid.replace("/", ""), action_text=f"{TEXT} Ref {uid}.")
    return [at(3, "KL/A/2024/30/1"), at(3, "KL/A/2024/30/2"), at(4, "KL/A/2024/30/3"), at(4, "KL/A/2024/30/4")]


def reply(actions, status=200, usage=None):
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps({"actions": actions})}]}}],
            "usageMetadata": usage or {"promptTokenCount": 900, "candidatesTokenCount": 120, "totalTokenCount": 1020}}
    return FakeResp(status, body)


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def llm_actions(span="stool SAMPLES were sent to dphl"):
    acts = [{"action_id": e, "status": "not_evidenced", "evidence_span": None} for e in ERA_IDS]
    acts[0] = {"action_id": ERA_IDS[0], "status": "evidenced_in_text", "evidence_span": "District RRT investigated"}
    acts[2] = {"action_id": ERA_IDS[2], "status": "evidenced_in_text", "evidence_span": span}
    acts[5] = {"action_id": ERA_IDS[5], "status": "evidenced_in_text", "evidence_span": "community meetings held"}
    return acts


class FakePost:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self.responses.pop(0)


# ---------------- coordinates ----------------

def test_split_coordinates_and_mapping_with_wrap(tmp_path):
    coords = L.parse_split(SPLIT)
    assert [(c["set"], c["page"], c["k"]) for c in coords] == [("irr", 3, 2), ("holdout", 4, 3), ("holdout", 9, 1)]
    mapped, unmapped = L.map_coords(coords, rows())
    assert [m["row"]["uid"] for m in mapped] == ["KL/A/2024/30/2", "KL/A/2024/30/3"]   # k=3 on a 2-row page wraps to 1
    assert [m["wrapped"] for m in mapped] == [False, True] and len(unmapped) == 1


def test_real_split_has_25_coordinates():
    coords = L.parse_split((L.ROOT / "ground_truth" / "SPLIT.md").read_text())
    assert len(coords) == 25 and sum(c["set"] == "holdout" for c in coords) == 15


# ---------------- arms ----------------

def test_rules_arm_is_deterministic_and_verbatim():
    a, b = L.rules_arm(TEXT), L.rules_arm(TEXT)
    assert a == b and [x["action_id"] for x in a] == ERA_IDS
    assert all(x["evidence_span"] is None or x["evidence_span"] in TEXT for x in a)


def test_substring_guard_keeps_case_insensitive_matches_verbatim_and_drops_others():
    raw = json.dumps({"actions": llm_actions()})
    acts, rejected = L.guard_llm(raw, TEXT)
    assert rejected == 1                                                   # "community meetings held" is not in TEXT
    by = {a["action_id"]: a for a in acts}
    assert by[ERA_IDS[2]]["evidence_span"] == "Stool samples were sent to DPHL"   # source casing, not the model's
    assert by[ERA_IDS[5]]["evidence_span"] is None and by[ERA_IDS[5]]["status"] == "evidenced_in_text"
    assert all(a["evidence_span"] is None or a["evidence_span"] in TEXT for a in acts)


def test_guard_rejects_malformed_output():
    assert L.guard_llm("not json", TEXT) == (None, 0)
    assert L.guard_llm(json.dumps({"actions": llm_actions()[:6]}), TEXT) == (None, 0)          # 6 of 7 actions
    bad = llm_actions()
    bad[1]["status"] = "maybe"
    assert L.guard_llm(json.dumps({"actions": bad}), TEXT) == (None, 0)


def test_backoff_on_429_is_exponential():
    slept = []
    post = FakePost([FakeResp(429, {}), FakeResp(429, {}), reply(llm_actions())])
    resp = L.post_with_backoff(post, "u", {}, {}, slept.append)
    assert resp.status_code == 200 and slept == [4.0, 8.0]


def test_request_puts_key_only_in_header_with_temperature_zero():
    url, headers, body = L.build_request("gemini-x", KEY, TEXT)
    assert KEY not in url and "key=" not in url and headers["x-goog-api-key"] == KEY
    assert body["generationConfig"]["temperature"] == 0 and TEXT in json.dumps(body)
    assert url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-x:generateContent"


# ---------------- live -> cache -> replay ----------------

def setup(tmp_path):
    write_csv(tmp_path / "outbreaks.csv", rows(), OUTBREAK_FIELDS)
    (tmp_path / "SPLIT.md").write_text(SPLIT)
    return ["--cache", str(tmp_path / "llm_cache.jsonl"), "--out", str(tmp_path / "ablation.json"),
            "--rows", str(tmp_path / "outbreaks.csv"), "--split", str(tmp_path / "SPLIT.md"),
            "--irr", str(tmp_path / "none.csv")]


def test_live_then_replay_and_key_never_persisted(tmp_path, capsys, monkeypatch):
    args = setup(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    slept = []
    post = FakePost([FakeResp(429, {}), reply(llm_actions()), reply(llm_actions("not in the text"))])
    assert L.main(["--live", "--budget-usd", "5"] + args, post=post, sleep=slept.append) == 0
    assert len(post.calls) == 3 and all(c["headers"]["x-goog-api-key"] == KEY for c in post.calls)
    assert all(KEY not in c["url"] for c in post.calls)
    assert 4.0 in slept                                                    # 4 s between calls / first backoff step
    live = json.loads((tmp_path / "ablation.json").read_text())
    assert live["arms"]["llm"]["spans_rejected"] == 3 and live["cost_usd"] == 0.0
    assert live["arms"]["llm"]["cost_usd_list_price_estimate"] > 0 and live["prompt_sha256"] == L.PROMPT_SHA256
    for f in ("llm_cache.jsonl", "ablation.json", "records_717_llm.csv", "records_717_rules.csv"):
        assert KEY not in (tmp_path / f).read_text()
    assert KEY not in capsys.readouterr().out
    assert TEXT not in (tmp_path / "ablation.json").read_text()            # no action_text in the summary

    monkeypatch.delenv("GEMINI_API_KEY")
    never = FakePost([])
    assert L.main(["--replay-only"] + args, post=never, sleep=slept.append) == 0
    assert never.calls == []
    replay = json.loads((tmp_path / "ablation.json").read_text())
    assert replay["predictions"] == live["predictions"] and replay["arms"]["llm"]["calls_live"] == 0
    llm = list(csv.DictReader(open(tmp_path / "records_717_llm.csv")))
    rules = list(csv.DictReader(open(tmp_path / "records_717_rules.csv")))
    assert {r["method"] for r in llm} == {"llm"} and {r["method"] for r in rules} == {"rules"}
    assert [r["row_id"] for r in llm] == [r["row_id"] for r in rules] == ["KLA2024302", "KLA2024303"]
    assert KEY not in capsys.readouterr().out


def test_replay_only_fails_when_uncached(tmp_path, capsys):
    args = setup(tmp_path)
    assert L.main(["--replay-only"] + args, post=FakePost([]), sleep=lambda s: None) == 1
    assert "uncached" in capsys.readouterr().out


def test_live_stops_at_budget(tmp_path, monkeypatch):
    args = setup(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    huge = {"promptTokenCount": 10 ** 9, "candidatesTokenCount": 0, "totalTokenCount": 10 ** 9}
    post = FakePost([reply(llm_actions(), usage=huge), reply(llm_actions())])
    assert L.main(["--live", "--budget-usd", "5"] + args, post=post, sleep=lambda s: None) == 1
    assert len(post.calls) == 1


def test_live_requires_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        L.main(["--live", "--budget-usd", "5"] + setup(tmp_path), post=FakePost([]), sleep=lambda s: None)
