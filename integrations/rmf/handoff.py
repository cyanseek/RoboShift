"""Offline, read-only handoff review for a pinned Open-RMF profile and RoboShift v2."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from graphlib import TopologicalSorter, CycleError
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
UPSTREAM = HERE / "upstream" / "rmf_api_msgs"
DEMO = "multi_dropoff_delivery.json"
SCHEMA = json.loads((UPSTREAM / "schemas/task_state.json").read_text(encoding="utf-8"))
STATUSES = set(SCHEMA["$defs"]["status"]["enum"])
STOPPED = {"error", "failed", "killed", "skipped", "canceled"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) is int and value >= 0


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def digest(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def line(key, item, quantity, destination, execution):
    # Null means absent in the supplied evidence. False is an observed negative.
    return dict(line_key=key, item=item, quantity=quantity, destination=destination,
                execution=execution, event_key=None, order_id=None, revision=None, posted=None,
                request_id=None, receipt_id=None, receiver_status=None, observed=None,
                expected_serial=None, observed_serial=None, missing=[], conflicts=[])


def check(records, *, require_serial=False):
    """Check one snapshot's normalized rows. Preserve upstream gaps and contradictions."""
    records = deepcopy(records)
    # No request, receipt or business line can support two different rows in this profile.
    ids = Counter(tuple(r["line_key"]) for r in records)
    counted = {k: Counter((r["line_key"][0], r[k]) for r in records if nonempty(r[k]))
               for k in ("request_id", "receipt_id", "order_id", "observed_serial")}
    for r in records:
        gaps, bad = r["missing"], r["conflicts"]
        if ids[tuple(r["line_key"])] > 1:
            bad.append("duplicate_line_key")
        for key, counts in counted.items():
            if nonempty(r[key]) and counts[r["line_key"][0], r[key]] > 1:
                bad.append("reused_" + key)
        for key in ("order_id", "receipt_id", "destination", "item"):
            if not nonempty(r[key]):
                gaps.append(key)
        if not number(r["quantity"]) or r["quantity"] == 0:
            gaps.append("quantity")
        if not number(r["revision"]):
            gaps.append("revision")
        if type(r["posted"]) is not bool:
            gaps.append("ledger_state")
        if r["execution"] != "completed":
            gaps.append("completed_operation")
        if r["receiver_status"] not in ("received", None, "pending", "unknown"):
            bad.append("negative_receiver_evidence")
        if r["receiver_status"] != "received":
            gaps.append("receiver_confirmation")
        if r["observed"] is not True:
            gaps.append("independent_observation")
        if require_serial or r["expected_serial"] is not None:
            if r["quantity"] != 1:
                gaps.append("one_row_per_serial")
            if not all(nonempty(r[k]) for k in ("expected_serial", "observed_serial")):
                gaps.append("serial_pair")
            elif r["expected_serial"] != r["observed_serial"]:
                bad.append("serial_mismatch")
        if r["execution"] in STOPPED and r["posted"] is True:
            bad.append("posted_stopped_line")
        if bad:
            decision = "conflict"
        elif r["execution"] in STOPPED:
            decision = "stopped"
        elif r["posted"] is True and gaps:
            decision = "unverified_posting"
        elif r["execution"] in ("pending", "active"):
            decision = r["execution"]
        elif gaps:
            decision = "insufficient"
        elif r["posted"]:
            decision = "recorded"
        else:
            decision = "ready"
        r.update(decision=decision, may_register=decision == "ready",
                 missing=sorted(set(gaps)), conflicts=sorted(set(bad)))
    return records


def indexed(table, name):
    """Require canonical numeric map keys matching the embedded IDs."""
    require(isinstance(table, dict), name + " must be an object")
    out = {}
    for key, row in table.items():
        i = row.get("id")
        require(number(i) and str(i) == key, f"{name} key/id mismatch at {key}")
        out[i] = row
    return dict(sorted(out.items()))


def phase_progress(state, phases):
    progress = {}
    for field, status in (("completed", "completed"), ("pending", "pending"), ("active", "active")):
        ids = [state[field]] if field == "active" and field in state else state.get(field, [])
        require(isinstance(ids, list), f"bad {field} phase list")
        for i in ids:
            require(number(i) and i in phases and i not in progress, f"ambiguous or unknown phase {i}")
            progress[i] = status
    return progress


def events_for(task, pid, phase):
    events = indexed(phase.get("events", {}), f"phase {pid} events")
    graph = {}
    for eid, event in events.items():
        status = event.get("status")
        require(status is None or status in STATUSES, f"unknown status at {pid}/{eid}")
        deps = event.get("deps", [])
        require(isinstance(deps, list) and all(number(i) and i in events for i in deps),
                f"dependency outside phase {pid} at event {eid}")
        graph[eid] = deps
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError(f"cyclic dependencies in phase {pid}") from exc
    root = phase.get("final_event_id")
    require(root is None or (number(root) and root in events), f"unknown final event in phase {pid}")
    reachable, stack = set(), [] if root is None else [root]
    while stack:
        current = stack.pop()
        if current not in reachable:
            reachable.add(current)
            stack.extend(graph[current])
    rows = [dict(key=[task, pid, eid], status=e.get("status"), name=e.get("name"),
                 deps=[[task, pid, i] for i in graph[eid]] if "deps" in e else None,
                 log_entries=None) for eid, e in events.items()]
    return rows, events, reachable


def join_log(log, task, phases, rows):
    if log is None:
        return None
    require(log["task_id"] == task, "log belongs to a different task")
    index = {tuple(row["key"]): row for row in rows}
    for row in rows:
        row["log_entries"] = 0
    total = 0
    for pid, phase in log.get("phases", {}).items():
        require(str(int(pid)) == pid and int(pid) in phases, f"unmatched log phase {pid}")
        for eid, entries in phase.get("events", {}).items():
            key = (task, int(pid), int(eid))
            require(str(int(eid)) == eid and key in index, f"unmatched event log {pid}/{eid}")
            require(isinstance(entries, list) and all(number(entry["seq"]) for entry in entries),
                    f"invalid log stream {pid}/{eid}")
            require(len({entry["seq"] for entry in entries}) == len(entries),
                    f"ambiguous sequence in log stream {pid}/{eid}")
            # A message mentioning receipt at pickup must never become proof at drop-off.
            index[key]["log_entries"] = len(entries)
            total += len(entries)
    return total


def bad_join(rows):
    """Negative control. Never used to decide whether to post."""
    first, changed, collisions = {}, [], set()
    for row in rows:
        event_id = row["key"][-1]
        kept = first.setdefault(event_id, row)
        if kept is not row:
            collisions.add(event_id)
            if row["status"] != kept["status"]:
                changed.append(dict(actual=row["key"], status=row["status"], wrong_source=kept["key"],
                                    wrong_status=kept["status"], actual_log_entries=row["log_entries"],
                                    wrong_log_entries=kept["log_entries"]))
    return dict(strategy="first_by_event_id_in_numeric_phase_order", scoped_count=len(rows),
                merged_count=len(first), reused_ids=sorted(collisions),
                wrong_status_count=len(changed), wrong_statuses=changed)


def compare(r, obj, key, expected, reason):
    value = obj.get(key)
    if value is None:
        r["missing"].append(reason)
    elif type(value) is not type(expected) or digest(value) != digest(expected):
        r["conflicts"].append(reason)


def attach(r, proof):
    """Bind a local ledger projection, ingestor fields, and an independent destination receipt."""
    if not r["event_key"]:
        r["missing"].append("unload_event_binding")
    else:
        compare(r, proof, "event_id", r["event_key"][-1], "event_binding")
    order = proof.get("order", {})
    request, result = proof.get("request", {}), proof.get("result", {})
    receipt = proof.get("receipt", {})
    r.update(order_id=order.get("id"), revision=order.get("revision"), posted=order.get("posted"),
             expected_serial=order.get("serial"), observed_serial=receipt.get("serial"),
             request_id=request.get("request_guid"), receipt_id=receipt.get("id"),
             receiver_status=receipt.get("status"), observed=receipt.get("observed"))
    for field in ("item", "quantity", "destination"):
        compare(r, order, field, r[field], "order_" + field)
        compare(r, receipt, field, r[field], "receipt_" + field)
    for field in ("order_id", "revision"):
        compare(r, receipt, field, r[field], "receipt_" + field)
    for field in ("target_guid", "type_guid"):
        if not nonempty(order.get(field)):
            r["missing"].append("order_" + field)
    compare(r, request, "target_guid", order.get("target_guid"), "target_guid")
    items = request.get("items", [])
    if not items:
        r["missing"].append("request_items")
    elif len(items) != 1:
        r["conflicts"].append("unsupported_multi_item_request")
    else:
        compare(r, items[0], "type_guid", order.get("type_guid"), "request_item")
        compare(r, items[0], "quantity", r["quantity"], "request_quantity")
    for name, obj in (("order", order), ("result", result), ("receipt", receipt)):
        compare(r, obj, "request_guid", r["request_id"], name + "_request_guid")
    compare(r, result, "source_guid", order.get("target_guid"), "result_source")
    # IngestorResult 0 = ACKNOWLEDGED, 1 = SUCCESS, 2 = FAILED.
    status = result.get("status")
    require(status is None or (number(status) and status <= 2), "unknown ingestor status")
    if status == 2:
        r["conflicts"].append("ingestor_failed")
    elif status != 1:
        r["missing"].append("ingestor_success")
    r["ingestor_status"] = status


def snapshot(state, log=None, evidence=None, *, require_serial=False):
    """Read the Multi-Delivery profile used in the bundled example, offline."""
    task = state["booking"]["id"]
    require(nonempty(task) and state.get("category") == "Multi-Delivery", "expected Multi-Delivery booking")
    phases = indexed(state["phases"], "phases")
    progress = phase_progress(state, phases)
    require(state.get("status") is None or state["status"] in STATUSES, "unknown task status")
    # The published profile repeats the manifest in two places. Never infer phase
    # IDs from array positions or silently accept an item change in just one copy.
    matches_plan = None
    if isinstance(state.get("detail"), list):
        plan = Counter((e.get("category"), digest(e.get("params"))) for e in state["detail"])
        actual = Counter((p.get("category"), digest(p.get("detail"))) for p in phases.values())
        matches_plan = plan == actual
    table, rows, records, bindings = [], [], [], {}
    if evidence is not None:
        require(evidence["task_id"] == task, "evidence belongs to a different task")
        for entry in evidence["lines"]:
            key = (entry["phase_id"], entry["item_index"])
            require(all(number(i) for i in key) and key not in bindings, "ambiguous line binding")
            bindings[key] = entry
    for pid, phase in phases.items():
        sequence, events, reachable = events_for(task, pid, phase)
        rows.extend(sequence)
        stage = progress.get(pid, "unknown")
        category, detail = phase.get("category"), phase.get("detail", {})
        require(category in {"Pick Up", "Drop Off"} and isinstance(detail, dict),
                f"unsupported phase {pid} profile")
        items = detail.get("items")
        require(isinstance(items, list) and items, f"missing phase {pid} item list")
        table.append(dict(id=pid, category=category, stage=stage, location=detail.get("location"),
                          items=items, event_table_present="events" in phase, events=len(sequence),
                          dependencies=sum(len(e["deps"] or []) for e in sequence),
                          statuses=dict(Counter(e["status"] or "unknown" for e in sequence))))
        if category != "Drop Off":
            continue
        # "Unload items" is a convention of this profile, not a universal RMF event name.
        unload = [i for i in reachable if events[i].get("name") == "Unload items"]
        eid = unload[0] if len(unload) == 1 else None
        for index, item in enumerate(items):
            r = line([task, pid, index], item.get("type"), item.get("quantity"), detail.get("location"), stage)
            if matches_plan is False:
                r["conflicts"].append("plan_phase_disagreement")
            r["ingestor_status"] = r["event_status"] = None
            if eid is None:
                r["missing"].append("unique_reachable_unload")
            else:
                r["event_key"] = [task, pid, eid]
                r["event_status"] = events[eid].get("status")
                compare(r, events[eid], "detail", items, "unload_manifest")
            if stage == "completed":
                statuses = [events[i].get("status") for i in reachable]
                if not statuses or None in statuses:
                    r["missing"].append("event_status")
                if any(s and s != "completed" for s in statuses):
                    r["conflicts"].append("incomplete_phase_graph")
                if any("deps" not in events[i] for i in reachable):
                    r["missing"].append("dependency_list")
            if state.get("status") in STOPPED or state.get("cancellation") is not None:
                r["missing"].append("task_disposition_review")
            proof = bindings.pop((pid, index), None)
            if proof is not None:
                attach(r, proof)
            else:
                r["missing"].append("external_binding")
            if not nonempty(r["request_id"]):
                r["missing"].append("request_id")
            records.append(r)
    require(records and not bindings, "no drop-offs or unbound evidence")
    count = join_log(log, task, phases, rows)
    return dict(source="open-rmf-snapshot", task_id=task, task_status=state.get("status"),
                plan_matches_phases=matches_plan,
                phase_summary=table, event_log_entries=count, events=rows,
                counterexample=bad_join(rows), records=check(records, require_serial=require_serial))


def simulation(data, *, require_serial=False):
    """Inspect a terminal RoboShift v2 export. Never consume the supplied score."""
    require(data["version"] == 2 and data["mode"] in ("logic", "physics"), "expected RoboShift v2")
    payload = {k: v for k, v in data.items() if k != "sha256"}
    require(data.get("sha256") == digest(payload), "RoboShift export checksum mismatch")
    f = data["facts"]
    task = data["sha256"]
    orders, receipts, signed = f["orders"], f["receipts"], f["signed"]
    used = {s["ref"] for s in signed}
    records, skipped = [], []
    for order in orders:
        code = order["code"]
        if order["to"] not in ("East", "West"):
            skipped.append(code)
            continue
        signs = [s for s in signed if s["code"] == code]
        r = line([task, code], order["kit"], 1, order["to"], "unknown")
        records.append(r)
        r.update(order_id=code, revision=order["rev"], posted=bool(signs))
        if order["cancelled"]:
            r["execution"] = "canceled"
            continue
        if len(signs) > 1:
            r["conflicts"].append("duplicate_posting")
            continue
        sign = signs[0] if signs else None
        if sign:
            compare(r, sign, "rev", order["rev"], "posted_revision")
            r["receipt_id"] = sign["ref"]
            candidates = [rec for rec in receipts if rec["ref"] == sign["ref"]]
        else:
            candidates = [rec for rec in receipts if rec["ref"] not in used and
                          rec["kit"] == order["kit"] and rec["site"] == order["to"] and
                          rec["at_step"] > order["since"]]
            same = [o for o in orders if not o["cancelled"] and o["to"] == order["to"]
                    and o["kit"] == order["kit"] and not any(s["code"] == o["code"] for s in signed)]
            if len(same) != 1:
                r["missing"].append("unique_order_binding")
                continue
        if len(candidates) != 1:
            r["missing"].append("unique_release_receipt")
            if len(candidates) > 1:
                r["conflicts"].append("duplicate_release")
            continue
        rec = candidates[0]
        ref, released = rec["ref"], rec["at_step"]
        r.update(receipt_id=ref, execution="completed", released_at=released,
                 posted_at=sign["at_step"] if sign else None)
        limit = sign["at_step"] if sign else f["actions"] + 1
        compare(r, rec, "kit", order["kit"], "receipt_item")
        compare(r, rec, "site", order["to"], "receipt_destination")
        if not order["since"] < released < limit:
            r["conflicts"].append("release_outside_revision")
        if sum(s["ref"] == ref for s in signed) > 1:
            r["conflicts"].append("reused_posting_ref")
        seen = f.get("observed_at", {}).get(ref)
        if seen is None:
            r["missing"].append("observed_release")
        elif not released <= seen < limit:
            r["conflicts"].append("release_seen_too_late")
        terminal = f.get("receiver", {}).get(ref, {})
        r["receiver_status"] = terminal.get("status")
        views = [v for v in f.get("inspection", []) if v["ref"] == ref]
        acts = [a["at_step"] for a in f.get("recovery", []) if a["ref"] == ref]
        if len(acts) > 1 or any(not released < step < limit for step in acts):
            r["conflicts"].append("invalid_recovery")
        after = max([released] + acts)
        if acts and not any(v["observation"] == "pending" and released < v["at_step"] < after for v in views):
            r["missing"].append("pre_recovery_diagnosis")
        confirmations = [v["at_step"] for v in views
                         if v["observation"] == "received" and after < v["at_step"] < limit]
        r["confirmed_at"] = max(confirmations, default=None)
        r["observed"] = True if confirmations else None
        if r["receiver_status"] == "received" and (
                terminal.get("received") is False or terminal.get("wrong_bin") or terminal.get("overrun")):
            r["conflicts"].append("receiver_disagreement")
    included = {r["receipt_id"] for r in records}
    return dict(source="roboshift-" + data["mode"], task_id=task, case=f["case"],
                excluded_shelf_orders=skipped,
                unlinked_delivery_receipts=[rec["ref"] for rec in receipts
                                            if rec["site"] in ("East", "West") and rec["ref"] not in included],
                records=check(records, require_serial=require_serial))


def bundled():
    return tuple(read(UPSTREAM / "samples" / name / DEMO) for name in ("task_state", "task_log"))


def example():
    """Deliberately synthetic continuation. Never edit the upstream file."""
    state, _ = bundled()
    state["completed"].append(state.pop("active"))
    for event in state["phases"]["2"]["events"].values():
        event["status"] = "completed"
    return state, read(HERE / "synthetic-evidence.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--state", type=Path, help="one Multi-Delivery task_state snapshot")
    inputs.add_argument("--roboshift", type=Path, help="one terminal RoboShift v2 export")
    inputs.add_argument("--example", action="store_true", help="synthetic continuation with one receipt")
    parser.add_argument("--log", type=Path, help="matching task_log, for --state only")
    parser.add_argument("--evidence", type=Path, help="local evidence sidecar, for --state only")
    parser.add_argument("--require-serial", action="store_true", help="require a matching per-unit serial")
    parser.add_argument("--full", action="store_true", help="include scoped events and all bad-join differences")
    args = parser.parse_args(argv)
    if (args.log or args.evidence) and not args.state:
        parser.error("--log and --evidence require --state")
    try:
        if args.roboshift:
            result = simulation(read(args.roboshift), require_serial=args.require_serial)
        elif args.example:
            state, proof = example()
            result = snapshot(state, evidence=proof, require_serial=args.require_serial)
            result["source"] = "synthetic-continuation"
        elif args.state:
            result = snapshot(read(args.state), read(args.log) if args.log else None,
                              read(args.evidence) if args.evidence else None, require_serial=args.require_serial)
        else:
            result = snapshot(*bundled(), require_serial=args.require_serial)
            result["source"] = "open-rmf-published-example"
        if not args.full and "events" in result:
            result.pop("events")
            result["counterexample"].pop("wrong_statuses")
        result["serial_required"] = args.require_serial
        result["decisions"] = dict(Counter(r["decision"] for r in result["records"]))
        result["registerable"] = sum(r["may_register"] for r in result["records"])
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return 0
    except (ValueError, KeyError, AttributeError, TypeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
