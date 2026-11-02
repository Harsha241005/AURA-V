"""End-to-end evaluation.

Part A - incident detection (CV): run every labelled clip through the pipeline and check that the expected
         incident type opens, how long after the real event it opens, and how many wrong incidents open.
Part B - agent organisation (LLM): investigate each clip's main incident with the single agent, the fixed
         pipeline and the dynamic team, and compare decision quality, evidence grounding and cost.

Labels: eval/clips/labels.csv  (clip, expected_type, is_real, event_start_s, notes)
        expected_type: fire | smoke | fall | gun | knife | accident | none     is_real: 1 = genuine emergency

Run:    python -m eval.run_eval [--modes single,fixed,dynamic] [--only fire_1.mp4] [--skip-agents]
        python -m eval.run_eval --resume      continue after stopping (Ctrl+C) - finished clips/runs are skipped
A fresh run (no --resume) clears the incident database and checkpoints first.
"""
import argparse
import json
import re
import shutil
import time
from pathlib import Path

import pandas as pd

from core import config, db

CLIPS = config.ROOT / "eval" / "clips"
OUT = config.ROOT / "eval" / "results"
FAMILY = {"fire": "fire", "smoke": "fire", "fall": "fall", "gun": "gun", "knife": "knife", "accident": "accident"}
VIDEO_EXT = (".mp4", ".webm", ".avi", ".mov", ".mkv")


PROGRESS_A = OUT / "progress_partA.jsonl"   # one line per finished clip
PROGRESS_B = OUT / "progress_partB.jsonl"   # one line per finished (clip, mode) investigation


def _load(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append(path, row):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")


def _reset_database():
    for table in ("events", "incidents", "messages", "tool_calls", "alerts", "llm_usage"):
        db.execute(f"DELETE FROM {table}")
        db.execute("DELETE FROM sqlite_sequence WHERE name=?", (table,))
    shutil.rmtree(config.EVIDENCE_DIR, ignore_errors=True)


def load_labels():
    labels = pd.read_csv(CLIPS / "labels.csv")
    known = set(labels["clip"])
    extra = []
    for p in sorted(CLIPS.rglob("*")):
        rel = p.relative_to(CLIPS).as_posix()
        if p.suffix.lower() in VIDEO_EXT and rel not in known:
            guess = p.stem.split("_")[0].lower()
            itype = guess if guess in FAMILY else "none"
            extra.append({"clip": rel, "expected_type": itype, "is_real": int(itype != "none"),
                          "event_start_s": 0.0, "notes": "auto-labelled from file name - please check"})
            print(f"  [label guessed] {rel}: {itype}")
    return pd.concat([labels, pd.DataFrame(extra)], ignore_index=True) if extra else labels


# ---------------------------------------------------------------- part A

def eval_clip(row, detector):
    import cv2
    from cv.pipeline import Pipeline
    cap = cv2.VideoCapture(str(CLIPS / row.clip))
    stride = max(2, round((cap.get(cv2.CAP_PROP_FPS) or 25) / 12))  # ~12 analysed frames per second of video
    cap.release()
    pipe = Pipeline(CLIPS / row.clip, stride=stride, detector=detector)
    opened, t0, n = {}, time.perf_counter(), 0
    for out in pipe.frames():
        n += 1
        for ch in out["changes"]:
            if ch["event"] == "opened":
                opened[ch["incident_id"]] = out["video_time_s"]
    fps = n / max(1e-6, time.perf_counter() - t0)

    incs = {i["id"]: i for i in db.rows(f"SELECT * FROM incidents WHERE id IN ({','.join('?' * len(opened))})",
                                        tuple(opened))} if opened else {}
    expected_fam = FAMILY.get(row.expected_type)
    matching = [iid for iid in opened if expected_fam and FAMILY.get(incs[iid]["type"]) == expected_fam]
    wrong = [iid for iid in opened if iid not in matching]
    main = matching[0] if matching else (next(iter(opened)) if opened else None)
    delay = round(opened[matching[0]] - float(row.event_start_s), 2) if matching else None
    return {
        "clip": row.clip, "expected": row.expected_type, "is_real": int(row.is_real),
        "incidents": ", ".join(f"#{i} {incs[i]['type']}@{opened[i]}s" for i in opened) or "-",
        "detected_expected": int(bool(matching)) if expected_fam else None,
        "detection_delay_s": delay, "wrong_incidents": len(wrong), "processing_fps": round(fps, 1),
        "main_incident": main,
    }


# ---------------------------------------------------------------- part B

def grounding(report, iid):
    """Share of event/frame citations in the report that point to real evidence of this incident.
    The appended "Reality check" section is excluded: it quotes the wrong citations it caught."""
    report = (report or "").split("### Reality check")[0]
    events = {r["id"] for r in db.rows("SELECT id FROM events WHERE incident_id=?", (iid,))}
    frames = {r["frame_idx"] for r in db.rows("SELECT DISTINCT frame_idx FROM events WHERE incident_id=?", (iid,))}
    ev = [int(x) for x in re.findall(r"\bevents?\s*#?(\d+)", report or "", flags=re.I)]
    fr = [int(x) for x in re.findall(r"\bframes?\s*#?(\d+)", report or "", flags=re.I)]
    cited = len(ev) + len(fr)
    valid = sum(e in events for e in ev) + sum(f in frames for f in fr)
    return cited, (round(valid / cited, 2) if cited else None)


def decision_score(is_real, alert):
    alert = (alert or "none").lower()
    if alert == "needs_human_review":
        return 0.5
    raised = alert in ("medium", "high", "critical")
    return 1.0 if raised == bool(is_real) else 0.0


def eval_agents(row, iid, mode):
    from agents.orchestrator import investigate
    r = investigate(iid, mode=mode)
    cited, ground = grounding(r["report"], iid)
    m = r["metrics"]
    return {
        "clip": row["clip"], "incident": iid, "is_real": row["is_real"], "mode": mode,
        "team": ",".join(r["team"]), "verdict": r["verdict"], "final_severity": r["final_severity"],
        "alert_level": r["alert_level"], "decision_score": decision_score(row["is_real"], r["alert_level"]),
        "citations": cited, "grounding": ground,
        "llm_calls": m["llm_calls"], "vlm_calls": m["vlm_calls"],
        "total_tokens": m["prompt_tokens"] + m["completion_tokens"], "a2a_calls": m["a2a_calls"],
        "tool_calls": m["tool_calls"], "agent_failures": m.get("agent_failures", 0), "wall_s": m["wall_s"],
        "rc_checks": m.get("rc_checks", 0), "rc_issues": m.get("rc_issues", 0), "rc_corrections": m.get("rc_corrections", 0),
        "backend": r["backend"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", default="single,fixed,dynamic")
    ap.add_argument("--only", default="")
    ap.add_argument("--skip-agents", action="store_true")
    ap.add_argument("--resume", action="store_true", help="continue a paused run (keeps the database and checkpoints)")
    ap.add_argument("--retry-failed", action="store_true",
                    help="with --resume: also re-run investigations where any agent failed (e.g. network drop)")
    ap.add_argument("--rescore", action="store_true",
                    help="only rebuild the CSV tables from saved results with the current labels (no CV, no LLM calls)")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.rescore:
        return rescore()
    if not args.resume:  # fresh run: incident ids in the checkpoints must match the database, so start both clean
        for p in (PROGRESS_A, PROGRESS_B):
            p.unlink(missing_ok=True)
        _reset_database()
        print("fresh run: database and checkpoints cleared (use --resume to continue a paused run)")
    done_a = {r["clip"]: r for r in _load(PROGRESS_A)}
    done_b = {}
    for r in _load(PROGRESS_B):  # later lines win, so a successful retry replaces the failed run
        retry = args.retry_failed and (r.get("agent_failures") or 0) > 0
        if r.get("verdict") == "error" or retry:
            done_b.pop((r["clip"], r["mode"]), None)
        else:
            done_b[(r["clip"], r["mode"])] = r

    labels = load_labels()
    if args.only:
        labels = labels[labels["clip"].str.contains(args.only, regex=False)]
    print(f"Part A: {len(labels)} clips ({sum(c in done_a for c in labels['clip'])} already done)")
    detector = None
    rows_a = []
    for row in labels.itertuples():
        if row.clip in done_a:
            rows_a.append(done_a[row.clip])
            continue
        if detector is None:
            from cv.detector import Detector
            detector = Detector()
        res = eval_clip(row, detector)
        rows_a.append(res)
        _append(PROGRESS_A, res)
        print(f"  {res['clip']}: {res['incidents']} | expected {res['expected']} detected={res['detected_expected']} "
              f"delay={res['detection_delay_s']}s wrong={res['wrong_incidents']}")
    write_tables(rows_a, [], labels)

    if args.skip_agents:
        return
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    print(f"\nPart B: modes {modes} ({len(done_b)} runs already done)")
    rows_b = []
    for res in rows_a:
        if res["main_incident"] is None:
            print(f"  {res['clip']}: no incident opened - nothing for the agents to investigate")
            continue
        for mode in modes:
            if (res["clip"], mode) in done_b:
                rows_b.append(done_b[(res["clip"], mode)])
                continue
            try:
                r = eval_agents(res, res["main_incident"], mode)
            except Exception as e:
                print(f"  {res['clip']} [{mode}] FAILED: {type(e).__name__}: {str(e)[:150]}")
                r = {"clip": res["clip"], "incident": res["main_incident"], "is_real": res["is_real"],
                     "mode": mode, "verdict": "error", "alert_level": None, "decision_score": 0.0}
                rows_b.append(r)
                _append(PROGRESS_B, r)
                continue
            rows_b.append(r)
            _append(PROGRESS_B, r)
            print(f"  {r['clip']} [{mode}] verdict={r['verdict']} alert={r['alert_level']} score={r['decision_score']} "
                  f"grounding={r['grounding']} calls={r['llm_calls']}+{r['vlm_calls']}vlm tokens={r['total_tokens']} {r['wall_s']}s")
    write_tables(rows_a, rows_b, labels)


def incident_is_real(clip_is_real, expected_type, incident_id):
    """An investigated incident is a real emergency only if the clip is one AND the CV opened the right type.
    (A 'smoke' incident opened in a gun clip is a false positive: refuting it is the correct decision.)"""
    if not clip_is_real or incident_id is None:
        return 0
    found = db.rows("SELECT type FROM incidents WHERE id=?", (incident_id,))
    return int(bool(found) and FAMILY.get(found[0]["type"]) == FAMILY.get(expected_type))


def write_tables(rows_a, rows_b, labels):
    """(Re)build all CSVs from raw results using the CURRENT labels, so relabelling never needs a re-run."""
    truth = {r.clip: (int(r.is_real), r.expected_type) for r in labels.itertuples()}
    df_a = pd.DataFrame(rows_a)
    df_a["is_real"] = [truth.get(c, (r, None))[0] for c, r in zip(df_a["clip"], df_a["is_real"])]
    df_a.drop(columns=["main_incident"]).to_csv(OUT / "incident_eval.csv", index=False)
    real, fake = df_a[df_a["is_real"] == 1], df_a[df_a["is_real"] == 0]
    pd.DataFrame([{
        "clips": len(df_a), "real_emergencies": len(real), "non_emergencies": len(fake),
        "detection_rate": round(real["detected_expected"].mean(), 2) if len(real) else None,
        "mean_first_detection_s": round(real["detection_delay_s"].dropna().mean(), 2) if len(real) else None,
        "wrong_type_incidents": int(df_a["wrong_incidents"].sum()),
        "non_emergency_clips_alarmed_by_cv": int((fake["incidents"] != "-").sum()),
        "mean_fps": round(df_a["processing_fps"].mean(), 1),
    }]).to_csv(OUT / "incident_eval_summary.csv", index=False)
    if not rows_b:
        return

    df_b = pd.DataFrame(rows_b)
    for i, r in df_b.iterrows():  # recompute grounding from the saved report with the current definition
        run = OUT / "runs" / f"inc{r['incident']}_{r['mode']}.json"
        if r.get("verdict") != "error" and run.exists():
            cited, ground = grounding(json.loads(run.read_text(encoding="utf-8")).get("report", ""), r["incident"])
            df_b.at[i, "citations"], df_b.at[i, "grounding"] = cited, ground
    df_b["clip_is_real"] =[truth.get(c, (r, None))[0] for c, r in zip(df_b["clip"], df_b["is_real"])]
    df_b["incident_is_real"] = [incident_is_real(cr, truth.get(c, (0, None))[1], i)
                                for c, cr, i in zip(df_b["clip"], df_b["clip_is_real"], df_b["incident"])]
    df_b["decision_score"] = [0.0 if v == "error" else decision_score(ir, a)
                              for v, ir, a in zip(df_b["verdict"], df_b["incident_is_real"], df_b["alert_level"])]
    df_b = df_b.drop(columns=["is_real"])
    df_b.to_csv(OUT / "agent_eval.csv", index=False)
    ok = df_b[df_b["verdict"] != "error"]
    summary = ok.groupby("mode", sort=False).agg(
        runs=("mode", "size"), accuracy=("decision_score", "mean"), grounding=("grounding", "mean"),
        citations=("citations", "mean"), llm_calls=("llm_calls", "mean"), vlm_calls=("vlm_calls", "mean"),
        total_tokens=("total_tokens", "mean"), a2a_calls=("a2a_calls", "mean"), wall_s=("wall_s", "mean"),
        **({"rc_issues": ("rc_issues", "mean"), "rc_corrections": ("rc_corrections", "sum")}
           if "rc_issues" in ok.columns else {}),
    ).round(2).reset_index()
    errors = df_b[df_b["verdict"] == "error"].groupby("mode").size()
    summary["errors"] = summary["mode"].map(errors).fillna(0).astype(int)
    # split accuracy by ground truth: catching real incidents vs. rejecting false ones
    for name, flag in (("acc_real", 1), ("acc_false_alarm", 0)):
        part = ok[ok["incident_is_real"] == flag].groupby("mode")["decision_score"].mean()
        summary[name] = summary["mode"].map(part).round(2)
    summary.to_csv(OUT / "agent_eval_summary.csv", index=False)
    print("\n", summary.to_string(index=False))


def rescore():
    rows_a = list({r["clip"]: r for r in _load(PROGRESS_A)}.values())
    rows_b = {}
    for r in _load(PROGRESS_B):  # later lines (retries) replace earlier ones
        rows_b[(r["clip"], r["mode"])] = r
    write_tables(rows_a, list(rows_b.values()), load_labels())


if __name__ == "__main__":
    main()
