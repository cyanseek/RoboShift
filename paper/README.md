# Can a Robot-Use Agent Sign Off on This Job?

[Read the report](../docs/RoboShift.pdf) · [Run the checks](../experiments/README.md) · [Data index](../results/README.md)

This technical report describes a simulation study and a separate analysis of two public physical datasets. The recorded assistant sessions demonstrate interfaces.

## Build

Use Python 3.10 or later, ReportLab and Tectonic. The figures and generated bibliography are included. From the repository root run

```sh
python paper/make_refs.py
python paper/plots.py
cd paper
tectonic RoboShift.tex
```

The first TeX build may download a bundle. To compile from the distributed figures and references, only the last two commands are needed. [sources.bib](sources.bib) contains full source metadata. [make_refs.py](make_refs.py) generates a short, linked bibliography in order of first citation.

The [vector panels](plots.py) use the archived simulator frames and numbers in `results`. The solid and dashed outlines in the paper are reading aids. Agents saw unannotated camera frames. To regenerate the five stills for Figure 1, install the simulator requirements and run `python -m paper.capture` from the project root on the original simulation stack. It checks the command replay against the recorded trace. Changes in the rendering environment can affect pixel equality.

## Where to look

* Figure 1 follows one order through a destination change and a timed-out write.
* Figure 2 compares hard and mean inspection budgets on the same assignments.
* Figure 3 shows why the same hold can require two different movements.
* Figure 4 records both completion and incorrect advances when repeated reads are disallowed.
* Figure 5 holds the approval fixed while the parcel moves. It compares an image model with an approval-only rule.
* Figure 6 shows a receiver outside both legal zones before and after a push.
* Figure 7 compares the same controllers by time from receipt and time from first contact. Use the [interactive figure](https://cyanseek.github.io/RoboShift/pointing/#clock) to change the deadline and sampling weights.
* Figure 8 moves a journal check from the end of the shift to the first timeout. [Watch the two shipments](https://cyanseek.github.io/RoboShift/field/) or run `python -m examples.closeout`.

Appendices A–G cover the bounds, delayed reads, camera calibration, decoding controls, reproduction commands and full-shift comparisons. Appendices H–J derive the [joint inspection bounds](../experiments/bounds/) and spell out the assumptions. K–M trace decisions across time and document separate product sessions and an external event log. Appendix N gives the [route calculation and drive totals](../results/routing/). The simulator and the offline takeover test have different action spaces.

Appendices O–Q ask how long evidence remains valid. [Two frozen decisions and two exploratory motion checks](../experiments/pointing/) use script-generated pointers on video annotations, measured speech timings and a separate MuJoCo scene. The figures can be rebuilt from the archived tables alone.

Appendices R–T examine which shifts look identical before closing, compare equal read budgets and recheck records from RoboColosseum-25K and StationeryBench. The [study guide](../experiments/field/) includes the source hashes, replay instructions and an unrun protocol for physical handovers.
