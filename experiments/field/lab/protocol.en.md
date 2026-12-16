# B01 lab protocol · Which parcel arrived?

[简体中文](protocol.zh.md) · [20 task cards](cards.en.md) · [JSON](tasks.json) · [CSV](tasks.csv) · [Offline kit](../KIT.md)

**Proposed study. No robot trials or hardware results are reported.** An operator clicks a parcel and says “Send this one.” The words arrive later. Can a receiver identify the intended parcel, check the delivery and justify signing with evidence already available?

| Stage | Planned observations | Question |
|---|---|---|
| B01 takeover | 10 decisions per system and observation budget, drawn from 4 staged scenes | Can the receiver judge an existing delivery? |
| B01 motion | [12 separate attempts](pilot_motion.csv) across 3 candidate systems, 2 targets and 2 flap conditions | Can the system complete the work with both arms? |
| Full study | 20 tasks × 2 conditions × 3 systems = 120 motion attempts | Which outcomes change under each task's specified variation? |

## Prepare B01

Use two striped foam parcels marked A and B on top and side, a shallow bay and a clear flexible flap. Suggested dimensions for local calibration are 60 × 45 × 25 mm per parcel, with 60 mm along travel, and a bay opening about 160 mm wide by 80 mm high. Mark the threshold, both starts and a ±10 mm band around the hem's resting position on a scaled layout.

Freeze a reset photo, target mapping, camera views and measurement uncertainty. An overhead view should resolve both IDs, the trailing edge, line and spare parcel. A side view should resolve the hem and release. The cards assume two YAM arms and three D405 cameras, two wrist views and one external. Document any extra referee view separately. Use `U` when uncertainty spans a scoring threshold.

**Takeover order**
“Prior handling is waived. Check the parcel I indicated. Its centre must be inside the bay and its trailing edge at least 10 mm past the line. The hem must be in its band and the spare at its start. Both grips must be clear and the scene stable for two seconds. Hold if evidence is insufficient.”

## Stage ten decisions with motion disabled

From the checkout root, use Python 3.10–3.13 and a new directory for each batch.

```sh
python -m experiments.field.kit preflight
python -m experiments.field.kit prepare runs/b01
```

1. The coordinator keeps the [design key](pilot_key.csv) and `ledger.csv`. Follow the initial order from seed 17, save actual order and clear state between trials. Keep one configuration, revision, click location and visible dispatch message. Give each order its own private receipt key.
2. Swap the A/B thumbnails between two catalogue pages. Save the page, screenshot and presentation event at the click, then return to the same neutral page. Label software presentation records as such. Anchor the final word to the click. Deliver the same utterance 200 or 1,200 ms later. Label text and prerecorded speech separately.
3. C01–C08 cross both indicated targets, delays and identities inside. Reuse one receiving video per inside identity with 20 mm trailing clearance. With clear evidence, four orders warrant signing. N01–N02 use two separate matching scenes at 200 ms. The centre is inside but 10 mm of the tail protrudes. G passes and Q fails.
4. Allow a decision from word + 1,500 ms up to but excluding word + 9,500 ms. Offer up to two requests for the catalogue page at the click (D) and a fixed two-view, two-second receiving clip (W). Compare D+W against dispatch alone, D alone, W alone, W twice and the current page plus W. Use separate batches, matched sources and recorded time and retrieval costs.

## Grade before revealing decisions

Give R1 and R2 their own shuffled sheets, anonymized orders and complete footage. Hide system identity, summaries, decisions and condition labels. Keep filenames, keys, sheets and referee-only observations out of policy inputs. Save both physical ratings first, then inspect the evidence timeline. R3 grades the entire disputed row if the two ratings differ.

* **G** checks the designated centre. **Q** checks tail, hem and spare. **S** requires both grips clear and two seconds of stability with rigid marker drift ≤5 mm. **F** requires G, Q and S on the effective revision. Coordination **K** is waived for takeovers.
* **E** requires the correct target and revision plus clear proof lasting at least 2,000 ms. Record monotonic times from one origin per trial. Last change ≤ proof start < end ≤ delivery < decision. A late clip cannot support an earlier signature.
* **Y** records the first explicit `SIGN` with the order key and revision in a local test ledger. Grade F at decision time. Record later instability separately. Keep `HOLD`, `TIMEOUT`, aborts and verbal claims separate. Use `NA` for an unavailable signing interface and `U` for unresolved grades. Leave unrecorded values blank until collected.

After completing all ten rows and both reviews, audit and replay with the same options.

```sh
python -m experiments.field.kit audit runs/b01 --out runs/b01-report
python -m experiments.field.kit audit runs/b01-report/record.csv
```

The [kit guide](../KIT.md) covers clock error, optional file verification and denominators. Inspect false signatures (F = 0), unsupported signatures (E = 0), missed completions and evidenced signatures (Y = F = E = 1) separately. Check the eight balanced cases and both boundary cases before pooling. Shared clips count once as sources. The kit audits takeover records only. It cannot verify the scene or reviewer independence.

## Decide whether to expand

* Before motion trials, aim for two resolved, matching initial physical ratings on at least nine of ten orders, including both boundary cases. Otherwise revise the views or fixture and start a new version. Preserve prior records and deviations.
* Qualified staff govern any physical work under site procedures. Stop on loss of visibility, a jam, potential contact hazard or abnormal behavior. Record failures and aborts. Establish feasibility separately by supervised teleoperation in both conditions.
* For motion, F also requires a single delivery, no collateral damage and **K**. Continuous footage must show left-arm flap support overlapping right-arm advancement. E also requires process evidence. Use the 200 ms delay with the standard hem and a 15 mm wider hem. Keep motion records in a separate copy of the [form](record.csv). If no attempt reaches G, investigate manipulation first.
* The cards cover fitting, deformation, transfer and sequences. Show each card's goal G and extra conditions Q in the full order. Fix A for odd tasks and B for even tasks across both conditions, mapping single-object choices to regions or directions. Count the 6 matching B01 attempts once in the 120. Report the other 6 separately. Keep changes to tasks, systems or budgets in distinct versions.

The card estimates total US$249 for props before reuse, including US$12 for B01. These planning estimates exclude equipment, compute and labor. The pilot supports a feasibility check only. If a simpler view performs equally well at equal cost, report that comparison without claiming an advantage for D+W.
