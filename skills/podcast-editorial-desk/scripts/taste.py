"""Local, versioned editorial taste profiles and blinded selection comparisons."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import secrets
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, delete=False) as f:
        try:
            f.write(text)
            f.close()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def save(path, value):
    write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def need(value, message):
    if not value:
        raise ValueError(message)


def slug(value):
    need(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}", value) and
         not Path(value).is_reserved() and not value.endswith("."), "Invalid identifier")
    return value


def db_open(ws):
    path = ws / "taste" / "state.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS split (ep TEXT PRIMARY KEY, part TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, profile TEXT, data TEXT, created TEXT);
    CREATE TABLE IF NOT EXISTS events (n INTEGER PRIMARY KEY, profile TEXT, version TEXT,
      action TEXT, reason TEXT, at TEXT);
    CREATE TABLE IF NOT EXISTS trials (id TEXT PRIMARY KEY, ballot_hash TEXT, private TEXT);
    CREATE TABLE IF NOT EXISTS votes (trial TEXT, reviewer TEXT, kind TEXT, case_id TEXT,
      choice TEXT, reason TEXT, at TEXT, PRIMARY KEY(trial, reviewer, kind, case_id));
    """)
    return db


def part_map(db):
    return dict(db.execute("SELECT ep,part FROM split"))


def split_catalog(db, a):
    cat = load(a.catalog)
    rows = cat.get("episodes") if isinstance(cat, dict) else cat
    need(isinstance(rows, list) and rows, "Expected episodes in the catalog or snapshot")
    need(0 < a.holdout < 1, "Holdout fraction must be between zero and one")
    old = part_map(db)
    ids = [str(r["id"]) for r in rows]
    need(len(set(ids)) == len(ids), "Duplicate episode identity")
    assignments = {}
    for ep, row in zip(ids, rows):
        declared = row.get("split")
        if declared in (None, "", "unassigned"):
            continue
        need(declared in ("train", "holdout"), "Expected train or holdout")
        need(ep not in old or declared == old[ep], f"Frozen split conflict for {ep}")
        assignments[ep] = declared
    fresh = sorted(set(ids) - old.keys() - assignments.keys(), key=lambda ep: digest(["desk-split-v1", ep]))
    target = round(len(ids) * a.holdout)
    if len(ids) > 1:
        target = min(len(ids) - 1, max(1, target))
    existing = {**old, **assignments}
    pending_holdouts = max(0, target - sum(existing.get(ep) == "holdout" for ep in ids))
    assignments.update({ep: ("holdout" if i < pending_holdouts else "train") for i, ep in enumerate(fresh)})
    db.executemany("INSERT OR IGNORE INTO split VALUES (?,?)", assignments.items())
    parts = part_map(db)
    return {"episodes": [{"id": ep, "split": parts[ep]} for ep in ids]}


def version(db, profile, vid):
    row = db.execute("SELECT data FROM versions WHERE profile=? AND id=?", (profile, vid)).fetchone()
    need(row, f"Unknown version for {profile}")
    data = json.loads(row[0])
    need(digest(data) == vid, "Stored version failed integrity check")
    return data


def active_id(db, profile):
    row = db.execute("SELECT version FROM events WHERE profile=? ORDER BY n DESC LIMIT 1",
                     (profile,)).fetchone()
    return row[0] if row else None


def feedback_corpus(db, a):
    export = load(a.feedback)
    rows = export["feedback"]
    need(isinstance(rows, list), "Expected the latest feedback array from the review desk")
    wording = export.get("wording_feedback", [])
    need(isinstance(wording, list), "Expected an array of headline assessments")
    parts = part_map(db)
    evidence = []
    skipped = {"holdout": 0, "unassigned": 0, "other_reviewer": 0}
    for axis, row in [("clip", r) for r in rows] + [("wording", r) for r in wording]:
        if a.reviewer and row["reviewer"] != a.reviewer:
            skipped["other_reviewer"] += 1
            continue
        ep = str(row["episode_id"])
        if parts.get(ep) == "holdout" or row.get("split") == "holdout":
            skipped["holdout"] += 1
            continue
        if parts.get(ep) != "train":
            skipped["unassigned"] += 1
            continue
        choices = ("works", "rewrite") if axis == "wording" else ("keep", "pass", "rework")
        need(row["verdict"] in choices, f"Unknown {axis} verdict")
        keys = ("episode_id", "clip_id", "candidate_id", "reviewer", "verdict", "note",
                "suggested_edit", "markers", "revision", "reviewed_at", "title", "model", "run_id",
                "show", "source_url", "source_in", "source_out", "opening_words", "closing_words",
                "profile_version", "source_clock", "source_segments", "marker_clock")
        item = {k: row[k] for k in keys if k in row}
        if axis == "wording":
            item.update(evidence_axis="wording", title=row["title"], wording_version=row["wording_version"],
                        sha256=row["sha256"], suggested_title=row.get("suggested_title", ""))
            item.pop("suggested_edit", None)
            item.pop("markers", None)
        item["evidence_kind"] = row.get("evidence_kind", a.kind)
        need(item["evidence_kind"] in ("human", "ai", "synthetic"), "Unknown reviewer origin")
        need(item["evidence_kind"] == a.kind, "Use a separate draft for each reviewer origin")
        item["episode_id"] = ep
        item["evidence_id"] = "ev-" + digest(item)[:16]
        evidence.append(item)
    evidence.sort(key=lambda r: r["evidence_id"])
    need(len({r["evidence_id"] for r in evidence}) == len(evidence), "Duplicate feedback row")
    return {"show": export.get("show", ""), "reviewer": a.reviewer, "evidence": evidence,
            "excluded_counts": skipped}


def validate_profile(data):
    need(data["schema"] == 1, "Unknown profile format")
    need(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug(data["profile"]))
         and len(data["profile"]) <= 49, "Use a lowercase profile slug of up to 49 characters")
    need(isinstance(data["evidence"], list) and data["evidence"], "A draft needs training feedback")
    ids = set()
    for item in data["evidence"]:
        eid = item["evidence_id"]
        raw = {k: v for k, v in item.items() if k != "evidence_id"}
        need(eid == "ev-" + digest(raw)[:16] and eid not in ids, "Feedback integrity failure")
        axis = item.get("evidence_axis", "clip")
        need(axis in ("clip", "wording"), "Unknown feedback axis")
        choices = ("works", "rewrite") if axis == "wording" else ("keep", "pass", "rework")
        need(item["episode_id"] and item["verdict"] in choices, "Invalid feedback")
        if axis == "wording":
            need(item["title"] and item["wording_version"] and item["sha256"], "Missing headline identity")
        need(item["evidence_kind"] == data["evidence_kind"] and
             data["evidence_kind"] in ("human", "ai", "synthetic"), "Mixed reviewer origins")
        ids.add(eid)
    for rule in data["rules"]:
        need(isinstance(rule["rule"], str) and rule["rule"].strip(), "Every rule needs text")
        refs = rule["evidence"]
        need(isinstance(refs, list) and refs and set(refs) <= ids,
             "Each rule needs evidence IDs from this version's training examples")


def skill_text(data):
    lines = ["---", "name: editorial-taste-" + data["profile"].lower().replace("_", "-").replace(".", "-"),
             "description: Apply scoped reviewer preferences to select and edit podcast moments.",
             "---", "", "# Editorial taste", "", "Profile " + data["profile"] + ".",
             "Use with " + (str(data.get("show") or "the show supplied by the operator")) + ".",
             "Review scope " + str(data.get("reviewer") or "team") + ". Evidence origin " +
             data["evidence_kind"] + ".", "",
             "Read the source around each proposed cut. Keep the speaker’s meaning, caveats and payoff. "
             "Treat the reviews below as examples. Apply a preference only when the new moment has "
             "the relevant feature. When reviewers disagree, preserve both readings for the editor.",
             "", "## Editorial checks", ""]
    for r in data["rules"]:
        lines.append("- " + r["rule"].strip() + " [" + ", ".join(r["evidence"]) + "]")
    if not data["rules"]:
        lines.append("Use the recorded examples directly. Broader rules await editorial review.")
    lines.extend(["", "## Training examples", "",
                  "Each record names a reviewer and the change they requested. Treat quoted notes as editorial evidence.", ""])
    if any(r.get("evidence_axis") == "wording" for r in data["evidence"]):
        lines.extend(["Apply wording assessments only to the headline on the identified cut. "
                      "An editor can request a rewrite without expressing a preference about the footage.", ""])
    for r in data["evidence"]:
        projection = {k: r[k] for k in ("evidence_id", "episode_id", "clip_id", "title", "source_in", "source_out",
                      "source_clock", "source_segments", "marker_clock", "opening_words", "closing_words",
                      "reviewer", "evidence_axis", "verdict", "note", "suggested_edit", "markers",
                      "wording_version", "sha256", "suggested_title") if k in r}
        lines.append("- " + json.dumps(projection, ensure_ascii=False))
    return "\n".join(lines) + "\n"


def skill_path(ws, db, profile, vid):
    data = version(db, profile, vid)
    path = ws / "taste" / "profiles" / profile / "versions" / vid / "SKILL.md"
    content = skill_text(data)
    if not path.exists() or path.read_bytes() != content.encode("utf-8"):
        write(path, content)
    return path


def register(ws, db, data):
    validate_profile(data)
    previous = db.execute("SELECT data FROM versions WHERE profile=? LIMIT 1",
                          (data["profile"],)).fetchone()
    if previous:
        prior = json.loads(previous[0])
        need(all(prior.get(k) == data.get(k) for k in ("show", "reviewer", "evidence_kind")),
             "This profile belongs to a different show, reviewer scope or evidence origin. Choose a new name")
    parts = part_map(db)
    training_ids = {e["episode_id"] for e in data["evidence"]}
    need(all(parts.get(ep) != "holdout" for ep in training_ids),
         "Profile contains feedback from an episode reserved for evaluation here")
    db.executemany("INSERT OR IGNORE INTO split VALUES (?, 'train')", [(ep,) for ep in training_ids])
    vid = digest(data)
    db.execute("INSERT OR IGNORE INTO versions VALUES (?,?,?,?)",
               (vid, data["profile"], canonical(data), now()))
    return {"profile": data["profile"], "version": vid, "skill": str(skill_path(ws, db, data["profile"], vid))}


def profile_command(ws, db, a):
    if a.cmd == "split":
        return split_catalog(db, a)
    if a.cmd == "import":
        pack = load(a.file)
        need(pack["format"] == "editorial-taste-v1" and pack["version"] == digest(pack["data"]),
             "Invalid portable profile or digest")
        return register(ws, db, pack["data"])
    profile = slug(a.profile)
    current = active_id(db, profile)
    if a.cmd in ("corpus", "draft"):
        corpus = feedback_corpus(db, a)
        if a.cmd == "corpus":
            return corpus
        rule_doc = load(a.rules) if a.rules else []
        rules = rule_doc["rules"] if isinstance(rule_doc, dict) else rule_doc
        data = {k: corpus[k] for k in ("show", "reviewer", "evidence")}
        data.update(schema=1, profile=profile, evidence_kind=a.kind, rules=rules)
        return {**register(ws, db, data), "excluded_counts": corpus["excluded_counts"], "active": current}
    if a.cmd == "history":
        return {"active": current,
                "versions": [dict(zip(("version", "created"), r)) for r in db.execute(
                    "SELECT id,created FROM versions WHERE profile=? ORDER BY rowid", (profile,))],
                "events": [dict(zip(("version", "action", "reason", "at"), r)) for r in db.execute(
                    "SELECT version,action,reason,at FROM events WHERE profile=? ORDER BY n", (profile,))]}
    vid = getattr(a, "version", None) or current
    need(vid, "No active version. Name an existing draft version or promote one first")
    data = version(db, profile, vid)
    if a.cmd == "active":
        return str(skill_path(ws, db, profile, vid))
    if a.cmd == "export":
        save(a.out, {"format": "editorial-taste-v1", "version": vid, "data": data})
        return {"file": str(Path(a.out).resolve()), "version": vid}
    if a.cmd == "rollback":
        need(db.execute("SELECT 1 FROM events WHERE profile=? AND version=?",
                        (profile, vid)).fetchone(), "Rollback target was never active")
    db.execute("INSERT INTO events(profile,version,action,reason,at) VALUES (?,?,?,?,?)",
               (profile, vid, a.cmd, a.reason, now()))
    return {"active": vid, "previous": current, "skill": str(skill_path(ws, db, profile, vid))}


def read_run(ws, name):
    from pipeline import load_snapshot, verified_selections

    path = ws / "runs" / slug(name)
    meta = load(path / "run.json")
    selections = verified_selections(ws, name)
    snapshot_id = slug(meta["snapshot_id"])
    snap = load_snapshot(ws, snapshot_id)
    need(meta["id"] == name and selections["run_id"] == name, "Run identity mismatch")
    need(meta["pool_sha256"] == snap["pool_sha256"] == selections["pool_sha256"],
         "Run and selection corpus identities differ")
    need(selections["snapshot_id"] == snapshot_id and meta["model"] == selections["model"],
         "Selection receipt does not match its run")
    need(not selections["pending_packets"] and not selections["failed_packets"],
         "Finish both runs on the ready episodes before creating the ballot")
    metrics = {"ready_episodes": selections["ready_episodes"],
               "missing_transcripts": selections["missing_transcripts"],
               "answered_packets": selections["answered_packets"]}
    receipts = [load(p) for p in sorted((path / "responses").glob("*.json"))]
    times = [r["wall_seconds"] for r in receipts if isinstance(r.get("wall_seconds"), (int, float))]
    metrics.update(measured_packet_count=len(times), measured_packet_seconds=sum(times) if times else None,
                   reported_usage=[r["reported_usage"] for r in receipts if r.get("reported_usage") is not None])
    return {"id": name, "snapshot_id": snapshot_id, "pool": snap["pool_sha256"],
            "episodes": snap["episodes"], "settings": snap["settings"],
            "taste": snap["taste"], "model": meta["model"], "clips": selections["clips"],
            "selection_hash": digest(selections), "metrics": metrics}


def selection_card(clip):
    return {"title": clip["title"], "start": clip["start"], "end": clip["end"],
            "transcript": " ".join(c["text"] for c in clip["captions"])}


def pair(ws, db, a):
    slug(a.profile)
    A, B = read_run(ws, a.run_a), read_run(ws, a.run_b)
    need(A["id"] != B["id"], "Choose two distinct runs")
    need(A["pool"] == B["pool"] and A["episodes"] == B["episodes"] and A["settings"] == B["settings"],
         "Corpus or selection settings changed. Rerun on the same frozen pool")
    model_change = A["model"] != B["model"]
    taste_change = A["taste"]["sha256"] != B["taste"]["sha256"]
    need(not (model_change and taste_change), "Change a single factor per comparison")
    comparison = "model" if model_change else "taste" if taste_change else "repeatability"
    parts = part_map(db)
    need(all(e["id"] in parts for e in A["episodes"]), "Pin splits for the entire snapshot first")
    held = [e for e in A["episodes"] if parts[e["id"]] == "holdout" and e.get("status") == "ready"]
    need(held, "No ready held-out episodes in this frozen pool")
    gold = load(a.gold) if a.gold else {}
    need(isinstance(gold, dict) and set(gold) <= {e["id"] for e in held},
         "Gold file must be an object keyed by held-out episode ID")
    for card in gold.values():
        need(isinstance(card, dict) and all(card.get(k) for k in ("description", "source", "reviewer")),
             "Each gold reference needs a description, source and reference editor")
    trial = "trial-" + secrets.token_hex(8)
    rng = random.Random(secrets.randbits(128))
    forms, keys = [], {}
    for ep in held:
        ep_id = ep["id"]
        cards = [[selection_card(c) for c in run["clips"] if c["episode_id"] == ep_id]
                 for run in (A, B)]
        order = rng.randrange(2)
        for repeat in range(2):
            case_id = secrets.token_hex(8)
            left = order ^ repeat
            form = {"case_id": case_id, "episode": ep["title"],
                    "left": cards[left], "right": cards[1-left]}
            if ep_id in gold:
                form["reference"] = {k: gold[ep_id][k] for k in ("description", "source")}
            forms.append(form)
            keys[case_id] = {"episode": ep_id, "repeat": repeat, "left": left,
                             "identical": cards[0] == cards[1], "empty": not any(cards)}
    rng.shuffle(forms)
    ballot = {"format": "editorial-ballot-v1", "trial": trial, "stage": "transcript selections",
              "instructions": "Review each pair independently. Choose left, right, tie or insufficient. "
              "Record why, e.g. the start, context, mechanism or payoff. Empty arrays mean no selection. "
              "Where a reference is supplied, compare both selections with the editor’s reference.",
              "cases": forms}
    run_fields = ("id", "snapshot_id", "model", "selection_hash", "metrics")
    private = {"comparison": comparison, "pool_sha256": A["pool"], "profile": a.profile,
               "keys": keys, "gold_count": len(gold), "created": now(),
               "runs": [{**{k: x[k] for k in run_fields}, "taste_sha256": x["taste"]["sha256"]}
                        for x in (A, B)]}
    db.execute("INSERT INTO trials VALUES (?,?,?)", (trial, digest(ballot), canonical(private)))
    ballot_path = ws / "taste" / "trials" / trial / "ballot.json"
    save(ballot_path, ballot)
    return {"ballot": str(ballot_path), "trial": trial, "comparison": comparison,
            "heldout_episodes": len(held), "presentations": len(forms), "reference_count": len(gold)}


def score(db, a):
    ballot = load(a.ballot)
    row = db.execute("SELECT ballot_hash,private FROM trials WHERE id=?", (ballot["trial"],)).fetchone()
    need(row and row[0] == digest(ballot), "Ballot does not match this workspace's frozen trial")
    private = json.loads(row[1])
    keys = private.pop("keys")
    vote_doc = load(a.votes)
    need(vote_doc["trial"] == ballot["trial"], "Vote file belongs to a different trial")
    reviewer, kind = vote_doc["reviewer"], vote_doc["reviewer_kind"]
    need(isinstance(reviewer, str) and reviewer.strip() and kind in ("human", "ai", "synthetic"),
         "Identify the reviewer and their origin (human, ai or synthetic)")
    choices = ("left", "right", "tie", "insufficient")
    # Refuse to reveal the key to an evaluator who has submitted only part of the trial.
    votes = vote_doc["votes"]
    ids = [v["case_id"] for v in votes]
    need(len(ids) == len(set(ids)) and set(ids) == set(keys),
         "Vote once per case, using insufficient for an unjudgeable pair")
    buckets = {}
    for vote in votes:
        case, choice = vote["case_id"], vote["choice"]
        reason = vote.get("reason", "")
        need(choice in choices and isinstance(reason, str), "Invalid choice or reason")
        existing = db.execute("SELECT choice,reason FROM votes WHERE trial=? AND reviewer=? "
                              "AND kind=? AND case_id=?", (ballot["trial"], reviewer, kind, case)).fetchone()
        need(not existing or existing == (choice, reason), "Votes already locked for this reviewer")
        db.execute("INSERT OR IGNORE INTO votes VALUES (?,?,?,?,?,?,?)",
                   (ballot["trial"], reviewer, kind, case, choice, reason, now()))
        key = keys[case]
        decoded = choice
        if choice in ("left", "right"):
            decoded = ("a", "b")[key["left"] ^ (choice == "right")]
        episode = buckets.setdefault(key["episode"], {"presentations": [], "identical": key["identical"],
                                                       "empty": key["empty"]})
        episode["presentations"].append({"case_id": case, "choice": decoded, "reason": reason})
    totals = dict.fromkeys(("a", "b", "tie", "insufficient", "order_disagreement"), 0)
    for entry in buckets.values():
        first, second = [x["choice"] for x in entry["presentations"]]
        if entry["empty"] or "insufficient" in (first, second):
            outcome = "insufficient"
        elif first != second or (entry["identical"] and first != "tie"):
            outcome = "order_disagreement"
        else:
            outcome = first
        entry["outcome"] = outcome
        totals[outcome] += 1
    result = {**private, "trial": ballot["trial"], "ballot_hash": digest(ballot),
              "reviewer": reviewer, "reviewer_kind": kind, "scored_at": now(),
              "unit": "held-out episode per reviewer, two presentation orders", "totals": totals,
              "episodes": buckets, "run_a": private["runs"][0]["id"], "run_b": private["runs"][1]["id"]}
    if a.out:
        save(a.out, result)
    return result


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", required=True, type=Path)
    subs = p.add_subparsers(dest="cmd", required=True)
    s = subs.add_parser("split", help="Pin whole episodes before looking at their reviews")
    s.add_argument("--catalog", required=True)
    s.add_argument("--holdout", type=float, default=.2)
    for name in ("corpus", "draft", "active", "promote", "rollback", "history", "export"):
        s = subs.add_parser(name)
        s.add_argument("--profile", required=True)
        if name in ("corpus", "draft"):
            s.add_argument("--feedback", required=True)
            s.add_argument("--reviewer", help="One exact reviewer name; omit for all team members")
            s.add_argument("--kind", choices=("human", "ai", "synthetic"), default="human",
                           help="Origin of the supplied review file")
        if name == "draft":
            s.add_argument("--rules", help="JSON list of rules with evidence ID citations")
        if name in ("promote", "rollback", "export"):
            s.add_argument("--version", required=name != "export")
        if name in ("promote", "rollback"):
            s.add_argument("--reason", default="Explicit operator selection")
        if name == "export":
            s.add_argument("--out", required=True)
    s = subs.add_parser("import")
    s.add_argument("--file", required=True)
    s = subs.add_parser("pair")
    for name in ("profile", "run-a", "run-b"):
        s.add_argument("--" + name, required=True)
    s.add_argument("--gold", help="Optional held-out editor references by episode")
    s = subs.add_parser("score")
    s.add_argument("--ballot", required=True)
    s.add_argument("--votes", required=True)
    s.add_argument("--out")
    return p


def main():
    a = parser().parse_args()
    ws = a.workspace.resolve()
    db = db_open(ws)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if a.cmd == "pair":
                result = pair(ws, db, a)
            elif a.cmd == "score":
                result = score(db, a)
            else:
                result = profile_command(ws, db, a)
        print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=True, indent=2))
    except (ValueError, OSError, KeyError, TypeError, sqlite3.Error) as exc:
        sys.exit(f"Taste desk: {exc}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
