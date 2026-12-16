# The same push can pass and then fail

[Watch two pushes](https://cyanseek.github.io/RoboShift/pointing/) · [Move the scoring clock](https://cyanseek.github.io/RoboShift/pointing/#clock) · [Records](../../results/pointing/) · [中文](README.zh-CN.md)

A controller waits an extra 100 ms before pushing. At 850 ms it passes 342 more cases than a straight stroke. Give each controller 200 ms of observation **after its first contact** and the delayed controller passes 32 fewer. On this grid, a fixed deadline can reward a late push by leaving less time to notice a collision. The geometry at impact also changes.

In a RoboShift delivery, a signed order can precede physical proof. This separate experiment checks two more decisions in a robot command. Which moving object did the user mean? When has the robot done enough to call the push successful?

## Which controller follows the pointer?

When the operator points at a moving object, the frame on screen can be older than the gesture. We compare five ways to choose the object that should move. Each gets the same point, displayed frame number, gesture time and anonymous position history.

**The two leading selectors both identify the correct target in 484 of 504 development cases.** Adding two more ordinary examples leaves the tie intact. In one matched pair two different objects pass through the same point. Changing the displayed frame changes which object the user means. Only one of the tied controllers follows both choices.

| Selection test | Ordinary | Two more ordinary | Same pointer, two frames |
| --- | ---: | ---: | ---: |
| Nearest at command receipt | 382 / 504 | 2 / 2 | Missed a side |
| Nearest updates from gesture | 477 / 504 | 2 / 2 | Missed a side |
| Velocity updates from gesture | 484 / 504 | 2 / 2 | Missed a side |
| Nearest updates from displayed frame | 477 / 504 | 2 / 2 | Both right |
| Velocity updates from displayed frame | 484 / 504 | 2 / 2 | Both right |

We use a fixed tie order and also evaluate uniform tie breaking. The ordinary rule chooses gesture-velocity. The paired rule chooses displayed-velocity. Both are deterministic single-target trackers. These scores describe a scripted MuJoCo development set with anonymous detections. Earlier tests on this simulator suggested this intervention. The zero-delay design makes gesture and display bindings identical by construction.

[Protocol](PROTOCOL.md) · [Frozen selection and probe inputs](selected.json) · [Policy inputs](selector.py) · [Physical engine](engine.py)

[This public commit](https://github.com/cyanseek/RoboShift/tree/c469b68e265ab90456c280cd8906536adc2f1ed9/experiments/pointing) records the two selections before the transfer tests. Both displayed-frame rules pass all 72 development pairs. The equality at zero lag follows directly from the inputs.

## Test 1 · A gesture on a delayed video

On 30 DAVIS 2017 validation clips, replayed at 24 fps, we script 2,858 points on visible instances. Each point uses a pixel inside the target mask close to its bounding box center. The gesture occurs 6 frames after display and the command arrives 18 frames after display. Trackers see only sorted anonymous box centers. The evaluator knows the identities. The primary score includes 48 invisible endpoints as failures.

| Rule | Correct | Mean over clips |
| --- | ---: | ---: |
| Latest | 2,277 | 82.42% |
| Gesture, nearest | 2,558 | 91.02% |
| Gesture, velocity · ordinary selection | 2,551 | 90.90% |
| Display, nearest | **2,672** | **95.04%** |
| Display, velocity · paired selection | 2,663 | 94.58% |

The two frozen choices differ by **+3.67 percentage points** with 143 gains and 31 losses. Uniformly choosing between the two ordinary winners halves that difference. The best of all five uses the simpler nearest update. No rule was reselected. With zero display lag, the two velocity rules agree at every start. With lag, 12 clips improve, 17 tie and one declines. Omitting one clip at a time gives +3.04 to +3.82 points. Removing two potential source overlaps and one film sequence leaves +3.29 points over 27 clips. These are correlated starts with privileged detections. They cannot measure raw-image perception, user intent or manipulation.

## Test 2 · Physical execution in MuJoCo

Nine cue times from [one Windows speech recording](speech/) supply each of the partial and final delays. We use synthesized Mandarin, including recognition errors, with nine referring expressions in 12 prompts. The median final callback arrives 1,739 ms after its cue. The recording supplies timing only. The push direction is scripted. The test uses no microphone or model predictions.

Across 9,072 assignments per selector, every one of the four tracking rules gets the intended object. On the 3,024 primary assignments (final callback, 250 or 500 ms display lag), 2,548 pass using a straight stroke. The two preselected rules tie on every endpoint. Nearest at receipt gets 2,036 targets and 1,560 strict passes. The timing sweep includes later gestures with conflicts, but no such conflict occurs at the planned gesture times.

## Exploratory checks · Same target, different push

We wrote the [motion follow-up](followup.md) after seeing the tie. An 850 ms control period is followed by a 200 ms hold. In each column the target must receive at least 0.0005 N·s of tip impulse and each neighbor less than that. Relative to a twin with no push, the target must advance at least 25 mm and each neighbor must drift less than 25 mm. Approaching neighbors can move each other even when the tip touches only the target.

| Motion | 850 ms from receipt | 1,050 ms from receipt | 200 ms from contact |
| --- | ---: | ---: | ---: |
| Straight | 2,548 | 2,404 | 2,560 |
| Left 35° | 2,545 | 2,448 | 2,564 |
| Right 35° | 2,556 | 2,466 | 2,565 |
| Wait 100 ms | 2,890 | 2,420 | 2,528 |
| Short stroke | 2,814 | 2,456 | 2,749 |
| Turn away from closest neighbor | 2,642 | 2,588 | 2,650 |
| Plan clearance | 3,024 | 3,018 | 3,016 |

All denominators are 3,024. The clearance controller estimates space for a sliding puck and a pusher across 54 angle, launch and stroke combinations. At 1,050 ms it fails six weighted cases that passed at 850 ms. They come from just two scene–target states and four measurement histories. [See every failure and a contrasting example](https://cyanseek.github.io/RoboShift/pointing/#replay). In the two filmed examples the winning strategy switches. These were selected to illustrate the effect.

The [second exploratory check](clock_test.md) aligns time to the first 2 ms step at which the target reaches the impulse threshold. At 200 ms after contact the wait gains 24 and loses 56 against straight. Count each distinct history and target once and the sign persists (1,552 vs. 1,564 of 1,848). At 400 ms after contact, however, the weighted difference is −4 and the distinct-history difference is +2. The direction is sensitive to both the deadline and the weights. The simulation stops at 1,450 ms and does not establish eventual stability.

## Recount offline

Run from the full repository root with Python 3.10–3.13. The small lab ZIP omits these research archives. The video table check uses per-clip counts. The motion audit independently reconstructs all five tracking rules and both primary motion endpoints from the archives.

~~~sh
python -B -S -m experiments.pointing.select_clock --check
python -B -S -m experiments.pointing.check_tables
python -B -S experiments/pointing/speech/verify.py experiments/pointing/speech/sample
python -B -S -m experiments.pointing.scores --check
python -B -S -m experiments.pointing.compare_motion --check
python -B -S -m experiments.pointing.verify_motion
python -B -S -m experiments.pointing.clocks --check
python -B -S -m experiments.pointing.replay
python -B -S -m unittest experiments.pointing.test_video experiments.pointing.test_verify_motion
~~~

### Regenerate the physical records

Use a clean virtual environment and fresh output directories. Simulation uses one deterministic stream, seed 20261216. Use the same dependencies and host for byte-identical trajectory hashes. The first replay checks the development selection, the second checks all 15 filmed or interactive paths.

~~~sh
python -m pip install -r requirements.txt
python -B -m experiments.pointing.select_clock --replay
python -B -m experiments.pointing.replay --replay
python -B -m experiments.pointing.measure --simulate runs/pointing-physics
python -B -S -m experiments.pointing.scores --pack runs/pointing-physics --folder runs/pointing-results
python -B -m experiments.pointing.motion --source runs/pointing-results --simulate runs/pointing-controls
python -B -S -m experiments.pointing.compare_motion --folder runs/pointing-results --pack runs/pointing-controls
python -B -m experiments.pointing.clocks --folder runs/pointing-results --simulate runs/pointing-clocks
python -B -S -m experiments.pointing.clocks --folder runs/pointing-results --pack runs/pointing-clocks
python -B -S -m experiments.pointing.verify_motion --folder runs/pointing-results
~~~

### Regenerate video scores from the original annotations

Follow the [DAVIS source terms](../../results/pointing/README.md#annotation-sources) before accessing the data. Replace `--fetch --cache runs/davis-cache` with `--root PATH_TO_DAVIS` or `--archive PATH_TO_OFFICIAL_ZIP` for local files. The optional download uses two verified byte ranges totaling 21,707,331 bytes. It skips the image region. The final command independently recomputes every published row using the extracted points.

~~~sh
python -m pip install numpy==2.2.6 Pillow==12.0.0
python -B -m experiments.pointing.extract --fetch --cache runs/davis-cache --out runs/tracks
python -B -S -m experiments.pointing.video --input runs/tracks --out runs/davis-results
python -B -S -m experiments.pointing.verify_video --input runs/tracks --out runs/davis-results
python -B -S -m experiments.pointing.verify_video --input runs/tracks --out results/pointing/video
~~~

The extractor reads 6,208 original annotation files. The archived results contain aggregate scores, with no videos, masks, identities or per-click coordinate files. Keep your derived inputs local.
