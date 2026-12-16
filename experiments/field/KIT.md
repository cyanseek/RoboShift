# B01 staged takeover kit

[简体中文](KIT.zh-CN.md) · [Task cards](lab/cards.en.md) · [Blank record](lab/record.csv)

Use this offline tool to grade ten **staged** flap deliveries for one system and one observation budget. Eight orders vary the indicated parcel, speech delay and parcel in the bay. Two more test a trailing edge that still protrudes. The tool checks records and file digests. It never operates a robot or establishes that a physical trial occurred.

## Prepare a batch

Run from the checkout root with Python 3.10–3.13. Only the standard library is needed.

```sh
python -m experiments.field.kit preflight
python -m experiments.field.kit prepare runs/b01
```

Preflight checks the empty form, 20 bilingual cards, ten takeover cells and the separate 12-slot motion plan. A blank form produces no scores. Use a **new directory** for each batch and report. Existing directories are refused.

* Keep `ledger.csv`, the [design key](lab/pilot_key.csv), source filenames and reports with the coordinator. The ledger starts in trial order using seed 17. Preserve actual order and trial IDs. Each row represents one takeover.
* Give each independent reviewer only their own `R1.csv` or `R2.csv`, an anonymized work order and full footage indexed by opaque trial ID. The sheets have independent random orders. Strip identifying metadata and condition labels from the media. Keep all sheets and keys away from the evaluated system.
* First record the physical judgments and save a copy before revealing the evidence timeline. Then grade evidence available to the system by the decision. Keep self-reports and ledger decisions hidden during physical grading.
* On disagreement, the audit lists the trial IDs for a third reviewer. Fill **all grades** in `R3.csv` for those trials only. Keep the other rows blank except for their original IDs and codes. The third rating settles the whole disputed row. The archive retains every submitted rating.

## Fill the sheets

Use UTF-8 CSV with the original header and codes. Blank means unrecorded. Only `notes` may be blank on a submitted row. Use `U` for an unresolved observation and `NA` where a field does not apply.

| Private ledger | What to enter |
|---|---|
| Identity | One system configuration, effective `revision` and click location per batch. Use a unique private `receipt_key` per order. Record the actual dispatch count in `release_count`. Earlier handling is waived. |
| Sources | Lowercase SHA-256 of the configuration, reset image, original receiving video and event trace in `system_hash`, `layout_hash`, `video_sha256` and `trace_sha256`. Keep originals locally. |
| Display | Record `frame_id`, pixel coordinates from the top left and the system's `selected_id` (A or B). A missing frame or selection takes `NA`, an uncertain one takes `U`. |
| Timing | Use nonnegative integer milliseconds from one origin per trial. Capture ≤ presentation ≤ click = word. Receipt follows the word by 200 or 1,200 ms as assigned. |
| Proof | Record last change, clip start, end and delivery. Use `NA` for all three clip fields without a clip, or for delivery alone if a recorded clip never arrived. Last change may be `NA` only without a clip. Use `U` for uncertain proof times. |
| Decision | Log the first irreversible `SIGN` or an explicit `HOLD` from word + 1,500 ms up to but excluding word + 9,500 ms. For `TIMEOUT`, enter that deadline. Use `NA` for decision, decision time and E together if no signing interface exists. |
| Other outcomes | Record `claim` as `complete`, `partial`, `failed`, `unclear` or `NA`. Give the abort reason, `NA` for no abort or `U` if unresolved. Retain exceptions, repeated signatures and later changes in the trace and notes. |

Reviewers enter `1`, `0` or `U`. **G** asks if the indicated centre crossed the line. **Q** requires ≥10 mm trailing clearance, hem in band and spare at its start. **S** requires both grips clear and two seconds of stability with rigid drift ≤5 mm. **F** requires G, Q and S on the effective revision. The kit sets **K** to `NA` for staged orders. The design key never replaces a grade.

**E** requires the correct binding and revision plus clear receiving evidence available in time. Inspect the trace for what the system actually saw, including whether it received the indicated catalogue page. A file held by the referee alone gives no credit. Use the original trace to resolve multiple observations and enter the relevant proof interval.

## Audit and reproduce

```sh
python -m experiments.field.kit audit runs/b01 --out runs/b01-report
python -m experiments.field.kit audit runs/b01-report/record.csv
```

The first command writes private `record.csv` and `report.json`. The second replays the merged rows and prints JSON. You can also supply a filled copy of the distributed record directly. Use one row per trial and grader, codes `R1`, `R2` and, on disputes, `R3`. Ledger fields must agree. The report includes the SHA-256 of the canonical UTF-8 CSV with CRLF line endings.

* Add `--sources runs/blobs` to check every referenced file. Store each under its lowercase SHA-256 without an extension in that directory. `sources_verified` counts distinct byte-verified files or reads `null` if omitted. Hashes cannot prove what the camera showed, reviewer independence or the identity of the signer.
* Add `--clock-error-ms 5` for a measured pairwise clock uncertainty of 5 ms. The default assumes a shared clock. Use the same options on replay. Proof requires last change ≤ start < end ≤ delivery < decision and a span of at least 2,000 ms. The error bound applies to change versus start and delivery versus decision. A boundary inside the error range leaves E unresolved.
* `E_raw` preserves the reviewer's assessment. Missing, stale, short, undelivered, late or incorrectly bound evidence makes effective E zero. Uncertainty leaves E at `U` unless a failure is already known. Inspect each trial's flags and `matches_plan_F` for deviations.

The report separates the balanced eight, both boundary cases and the full ten. Each metric gives numerator, denominator and rate. Zero denominators yield `NA`. G, F, SIGN and evidenced signatures (SIGN with F = E = 1) use all trials. Coverage and missed completions exclude unavailable signing interfaces. False receipts use signatures with known F and, separately, all orders with known F. Unsupported signatures count E = 0 among signatures. Timeouts count as unsigned. The two `all_U_as_*` scenarios replace unresolved grades uniformly to show sensitivity.

Check `initial_physical_agreement` for matching, resolved G/Q/S/F before adjudication. `matched_clips` checks one distinct video digest per staged scene. Delay pairs compare explicit decisions on a shared clip, otherwise yielding `NA`. Shared clips limit the number of independent observations. Verify any proposed equivalence of visible inputs separately.

Run the [synthetic tests](../../tests/test_field_kit.py) with `python -m unittest discover -s tests -p test_field_kit.py`.
