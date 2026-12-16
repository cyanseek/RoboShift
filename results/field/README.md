# What is in this directory?

[Interactive comparison](https://cyanseek.github.io/RoboShift/field/) · [Methods](../../experiments/field/) · [中文](../../experiments/field/README.zh-CN.md)

| File | Contents |
| --- | --- |
| [decisions.csv](decisions.csv) | One decision per original policy–case entry, in source order. `sha256` identifies the complete record. `public` identifies the pre-finish transcript. `opaque` treats identifiers as names in first-appearance order. Rule decisions are binary. |
| [rules.csv](rules.csv) | Counts by subset, decision rule and terminal target. The `unique` subset counts one entry per distinct complete record. It retains the underlying case definition. |
| [readback.json](readback.json) | Counts and hashes of public histories for which equal inputs carry different terminal labels. |
| [reads.jsonl.gz](reads.jsonl.gz) | 34 new MuJoCo records in the order of rows with `query=1`. Match with `read_sha256`. A read adds one action before the terminal command. |
| [timing.csv](timing.csv) | Four policies on each of 44 shifts. The origin column names the trajectory used for that row. |
| [timing_totals.csv](timing_totals.csv) | Paired gains and losses against late review, with extra releases and extra scans counted separately. |
| [early.jsonl.gz](early.jsonl.gz) | The four first-timeout trajectories that diverge from the archived repeated checks. Match by record digest. |
| [pairs.csv](pairs.csv) | Counts from the pinned RoboColosseum release, grouped by robot, verdict and progress. The first score belongs to the winner for decisive pairs, side A for ties and the available row for a lone entry. |
| [stops.csv](stops.csv) | Robocurve counts by task, policy, stop code and progress. T1 through T5 are marker, clips, ruler, sticky note and eraser. |
| [summary.json](summary.json) | Descriptive tallies on the two public sources, source hashes and four linked trial IDs. |

No raw third-party robot recordings, prompts or operator identities are distributed here. See [attribution](../../THIRD_PARTY.md).
