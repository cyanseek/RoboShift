# Check a delivery

Start with the [interactive record](https://cyanseek.github.io/RoboShift/#operator), [reproduction commands](../experiments/README.md) or the [technical report](../docs/RoboShift.pdf).

| Question | File | What the rows count |
| --- | --- | --- |
| When should the agent read the log? | [Closeout counts](field/) · [interactive cases](https://cyanseek.github.io/RoboShift/field/) | 528 archived decisions, a 44-shift timing comparison and two external reports kept separate |
| When does a push count? | [Timing and motion](pointing/) · [interactive comparison](https://cyanseek.github.io/RoboShift/pointing/) | Five target selectors on 30 video clips and seven simulated motions on 3,024 weighted assignments |
| Did the signatures match the deliveries? | [Work](work/runs.csv) · [second layout](transfer/runs.csv) | Eight policies on 22 shifts per layout |
| Can the controller tell which parcels stalled? | [Independent](independent/runs.csv) · [by station](station/runs.csv) · [shared](common/runs.csv) | Controlled changes to the receiver, with the public orders held fixed |
| How many views are needed? | [Budgets](budget.json) | Exact enumeration and checks against the archived observations |
| How often does the cart need to return? | [Immediate and deferred signatures](revisit/) · [optimized routes](routing/) | 64 baseline assignments and 96 planned ones on two layouts. Equal command paths share a trace. |
| Was the final position checked? | [48 shifts](operators/series/) · [replay](https://cyanseek.github.io/RoboShift/camera/) | Three conversations, 16 shifts each, 192 image requests and 2,048 commands |
| Which changes move the decision? | [5,880 choices](paired/choices.csv) · [300 comparisons](paired/pairs.csv) · [method](../experiments/EVIDENCE.md) | Distinct input counts and scenario counts. Color, position, workflow and approval tests |
| What happens outside calibration? | [Three scripted controllers](../experiments/BORDER.md) | 512 handoffs per policy, with 208 unrecoverable at takeover |
| Do duplicate shipments explain the failure? | [Journal, route and menu controls](isolated/) | 256 assignments, including 190 additional physical records |
| How many optimal trees are there? | [All ties](handoff/ties.json) · [count and transfer](../experiments/TIES.md) | All 12 original optima checked on the second-change grid |
| What did the assistants see? | [Session A](operators/north/shift.json) · [Session B](operators/south/shift.json) | Two complementary four-order runs, six camera views each |
| Did the open models finish a whole shift? | [Summary](crew/summary.csv) · [every command](crew/runs.csv) · [program brief](crew/brief.txt) | 288 combinations, including a program written from the public instructions |
| Can a model read the camera? | [Vision](vision.csv) · [labels and PNG hashes](vision/labels.json) | 48 paired images and 32 stress images |
| How does the next operator decide? | [Summary](handoff/summary.csv) · [histories](handoff/rollouts.csv) · [motion](handoff/belt.json) | 39 conditions on 128 takeover cases |
| What if a third move is unavailable? | [Diagnostic controls](handoff/limited.csv) | 768 first choices and 2,304 trajectories with a third move masked |
| Can the policy defer a read? | [Compiled trees](handoff/inspection.json) | Exact policy costs for two finite contracts |

## Scope of the archives

[traces.jsonl.gz](traces.jsonl.gz) contains 528 original simulated shifts from five sets. Each shift contains the case, public transcript and evaluation data. [crew/additional.jsonl.gz](crew/additional.jsonl.gz) adds 187 distinct physical records. An identical case and command sequence can occur in multiple conditions. The complete-shift study uses 234 distinct records, including 47 from the original archive.

The handoff is a separate experiment. Its 4,992 histories reuse 16 motion trajectories with a live SQLite decision state. These histories are for inspecting decisions under a controlled design. They are correlated and have no deployment-frequency interpretation.

## Read a score

**Signed** means the required order revisions are on the desk. **Completed** also checks what happened to the goods, duplicate releases, custody and return conditions. **Witnessed** additionally checks when the controller acquired evidence. A model can acquire the right evidence and still ignore it. Some tables record this third field as `verified`.

For full-shift totals, `short` and `overshot` count samples. `duplicates` counts excess releases. `desk`, `passed` and `witnessed` count shifts. The last two fields can be false even if every signature was recorded.

These are simulated outcomes. The assistant traces, written programs, open-weight commands and rule controls are distinct protocols. They are unsuitable for a single model ranking.
