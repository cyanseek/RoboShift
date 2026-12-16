# When does a push count?

[Watch the same push at two times](https://cyanseek.github.io/RoboShift/pointing/) · [Methods and commands](../../experiments/pointing/) · [中文](../../experiments/pointing/README.zh-CN.md)

In this simulation a 100 ms wait earns 2,890 passes at the 850 ms deadline. Keep watching until 1,050 ms and 470 of those passes fail. To check that count, filter [motion.csv](motion.csv) to `final,positive,all,1050,delay100` and read `late_loss`. To compare methods at a common time after contact, start with [clocks.csv](clocks.csv).

## Two transfer tests

The [protocol and two choices](https://github.com/cyanseek/RoboShift/tree/c469b68e265ab90456c280cd8906536adc2f1ed9/experiments/pointing) were published before either transfer test. [Source cue times](../../experiments/pointing/speech/sample/cues.csv) come from a single replay of synthesized speech on Windows. The experiment uses the recorded callback times. All pointers, target choices and push requests are scripted.

| Question | Table | How to read it |
| --- | --- | --- |
| Which object was selected on a delayed video? | [Five selectors](video/summary.csv) · [paired scores](video/pairs.csv) | Use `holdout,6,all` for the primary comparison. Ratios are on a 0–1 scale. `macro` gives each of 30 clips one vote and `micro` gives each of 2,858 starts one vote. An invisible endpoint counts as a miss. |
| Which clips account for a difference? | [Per clip](video/by_video.csv) · [matched starts per clip](video/pairs_by_video.csv) · [metadata](video/metadata.json) | Gains favor the candidate over the baseline. The 27-clip sensitivity subset omits drift-chicane, motocross-jump and shooting. No image, mask or pointer coordinates are distributed. |
| Did a correct selection lead to a clean push? | [Outcomes](actions.csv) · [matched outcomes](changes.csv) | Primary rows use `final,positive,all,all`. `01` means false for gesture-velocity and true for displayed-velocity. For wrong contact, true is an error. Overlapping subgroup rows must not be added together. |

## Exploratory motion comparisons

[Motion plan](../../experiments/pointing/followup.md) · [Clock plan](../../experiments/pointing/clock_test.md)

| Table | Unit |
| --- | --- |
| [motion.csv](motion.csv) · [motion_pairs.csv](motion_pairs.csv) | Seven controllers at 850 and 1,050 ms. Compare the same assignments in both columns. `late_loss` and `late_gain` compare a controller to its own earlier result. Each pair compares a candidate to straight or clearance at the same time. |
| [timing.csv](timing.csv) | A separate sweep over possible gesture times on the saved position histories. These additional times do not enter either transfer score. |
| [clocks.csv](clocks.csv) | Time from command receipt (`dispatch`) or from each controller’s first qualifying tip contact (`contact`). `gain` and `loss` compare to straight. `sum_first_ms` sums first-contact times across `on_time` cases. |
| [first_loss.csv](first_loss.csv) | For cases passing at 850 ms, first failure at a sampled dispatch deadline. Sampling every 50 ms can miss brief violations. `final_pass` counts all passes at 1,450 ms. |
| [replays.json](replays.json) | Five selected cases, three controllers and 106 display times per case. The dashed positions in the viewer follow an undriven twin. These examples illustrate the scores. They are not a random sample. |

The primary comparison has 3,024 assignments. Rounding callback times to the 50 ms grid gives repeated histories. `assignment` keeps all timings, while `history_target` gives one vote to each of 1,848 distinct history and target pairs. Neither count measures independent trials. A strict pass requires at least 0.0005 N·s of cumulative tip impulse on the target and less on every neighbor. Relative to the undriven twin at that time, the target must advance at least 25 mm and each neighbor must move less than 25 mm. The simulation has a finite horizon.

### Offline records

The gzip files contain one JSON record per history. Keep the paired manifests with them. The [recount commands](../../experiments/pointing/#recount-offline) verify recorded data without downloading the source annotations or installing MuJoCo.

- [Straight stroke](dynamics.jsonl.gz) · [manifest](manifest.json) contains 1,568 histories with three possible selections each.
- [Seven motions](controllers.jsonl.gz) · [manifest](controllers.json) covers the same histories, selections and 32,928 simulated paths including straight.
- [Extended observation](clocks.jsonl.gz) · [manifest](clocks.json) covers the 616 histories in the primary comparison, with 12,936 paths. The last action is held. To check the repeated time points use `experiments.pointing.clocks --check`.

## Annotation sources

The video test uses the [DAVIS 2017 semi-supervised TrainVal 480p annotations](https://davischallenge.org/davis2017/code.html) from the DAVIS organizers. The [2017 challenge rules](https://davischallenge.org/challenge2017/rulesdates.html) describe [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for the new annotations. The Terms of Use in the README of the [official archive](https://data.vision.ee.ethz.ch/csergi/share/davis/DAVIS-2017-trainval-480p.zip) separately list [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) for the dataset. See its `SOURCES.md` for individual videos. RoboShift’s MIT license does not cover those materials.

We derive tight boxes, point locations and delayed identity labels locally, then publish only aggregate scores. The controlled playback rate is 24 fps. The archive credits drift-chicane and drift-turn to [one upload](https://www.youtube.com/watch?v=w8jv-WSgKzE) and motocross-jump and motocross-bumps to [another](https://www.youtube.com/watch?v=lWYG_xLG6YU). Both pairs cross the split. The shooting sequence comes from [Mango](https://mango.blender.org/). The sensitivity view drops the validation member of each pair and shooting.

- F. Perazzi et al. [A Benchmark Dataset and Evaluation Methodology for Video Object Segmentation](https://doi.org/10.1109/CVPR.2016.85), CVPR 2016.
- J. Pont-Tuset et al. [The 2017 DAVIS Challenge on Video Object Segmentation](https://arxiv.org/abs/1704.00675), 2017.
