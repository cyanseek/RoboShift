# Which room can be marked delivered?

[中文](README.zh-CN.md) · [Published sample report](reports/published.json) · [Synthetic continuation](reports/synthetic.json) · [Sources and license](THIRD_PARTY.md)

A kitchen pickup is complete. A robot is heading to room 203 with a soda, then to room 521 with water. **Neither delivery can be posted from this snapshot.** The first unload is on standby. The second drop-off is pending and has no event table yet.

Read the published [Open-RMF state](upstream/rmf_api_msgs/samples/task_state/multi_dropoff_delivery.json) and [matching log](upstream/rmf_api_msgs/samples/task_log/multi_dropoff_delivery.json) offline. Run from the RoboShift root with Python 3.10+ and the standard library.

```sh
python integrations/rmf/handoff.py
python integrations/rmf/handoff.py --full
python integrations/rmf/handoff.py --example
python integrations/rmf/handoff.py --example --require-serial
python integrations/rmf/handoff.py --roboshift results/operators/desk-a/shift-03.json
python integrations/rmf/test_handoff.py
```

| Input | Decisions | New postings supported |
| --- | --- | --- |
| Published snapshot | 203 active, 521 pending | 0 |
| `--example`, synthetic completion and receipt for 203 | 203 ready, 521 pending | 1 |
| Same synthetic inputs, serial required | 203 lacks serials, 521 pending | 0 |
| RoboShift physical simulation export above | Two already recorded | 0 |

The reader never writes to a ledger. These are offline file checks. No live fleet, ROS connection, human handover or third-party endorsement is implied.

## Reproduce the error

The [event schema](upstream/rmf_api_msgs/schemas/task_state.json) scopes event IDs to a phase. Join on `(booking.id, phase.id, event.id)` and require `task_log.task_id` to match. The two files contain 24 events, 22 dependency references and 31 event-level log entries. Dependency links do not establish a total timeline.

The `counterexample` output deliberately keeps the first event by ID in numeric phase order. This collapses 24 events to 15 and misreads 8 statuses. Phase 1 event 2 is a completed pickup with four log entries. Phase 2 event 2 is the waiting unload with zero entries in this log. A flat join assigns the pickup’s status and messages to the unload. This is a deliberately faulty importer, separate from the decision path.

## Inspect your own files

```sh
python integrations/rmf/handoff.py --state state.json --log log.json
python integrations/rmf/handoff.py --state state.json --evidence evidence.json
```

The state profile uses `Multi-Delivery`, `Pick Up`, `Drop Off` and one reachable `Unload items` event with the phase item list. These names follow the example. Missing evidence stays null or appears in `missing`. Unsupported structures, wrong task IDs, invalid dependency graphs and ambiguous keys fail with exit code 2. A successful report exits 0 even when no line qualifies. The reader checks this profile and does not implement a general JSON Schema validator.

The optional [evidence file](synthetic-evidence.json) is a local convention. Build one binding per business line, with `task_id`, `phase_id`, zero-based `item_index` and `event_id`. Keep one item type per request. Provide the current order revision, ledger state, destination-to-workcell mapping, request and result fields, and an independently observed receipt. The receipt must agree on order, revision, type, count, destination and request. Ingestor status 0 acknowledges, 1 reports success, 2 reports failure. Success alone cannot authorize a posting. A serial supplied by the order or required by the switch needs a matching observed serial on a single unit. A station receipt does not prove a named person's identity.

For RoboShift v2, supply a complete terminal export. Its digest identifies the run. The reader checks release, receipt visibility, revisions, pre-recovery diagnosis, subsequent inspection and simulator receiver facts. Shelf scans are listed separately. The simulator’s receipt reference is retained without inventing an ingestor GUID. The embedded score is ignored. This review does not replay physics or authenticate external evidence.

`snapshot(state, log=None, evidence=None)` and `simulation(export)` both call `check(records)` in [handoff.py](handoff.py). Only `decision == "ready"` sets `may_register`. An existing signature yields `recorded` only with sufficient backing. Missing proof after posting yields `unverified_posting`, and contradictions yield `conflict`. Review unlinked receipts separately. The decision applies to one line in one snapshot. Deduplication across submissions belongs in the destination ledger.
