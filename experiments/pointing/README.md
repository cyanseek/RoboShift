# Two controllers agree on 504 cases. Which one follows the pointer?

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

From the full checkout root, check the recorded choice with the Python standard library. The second command replays selection using the [simulation dependencies](../../requirements.txt).

```sh
python -S -m experiments.pointing.select_clock --check
python -m experiments.pointing.select_clock --replay
```

The frozen file records the two selections, five candidates and source hashes. The planned transfer tests use held-out video annotations and a separate grid of physical actions with measured callback delays.
