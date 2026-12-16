# Can a Robot-Use Agent Sign Off on This Job?

[Read the report](../docs/RoboShift.pdf) · [Run the checks](../experiments/README.md) · [Data index](../results/README.md)

This technical report describes a simulation study. The recorded sessions demonstrate interfaces. They are not a ranking of deployed assistants.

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

Appendices A–G cover the bounds, delayed reads, camera calibration, decoding controls, reproduction commands and full-shift comparisons.
