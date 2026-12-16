---
name: roboshift
description: Run or audit RoboShift simulations where a computer-use agent operates a robot arm and a mobile courier. Use for work orders, package delivery, MCP control, inspection budgets and sign-off evidence in this benchmark.
---

# RoboShift

For a demonstration, open the [replay](https://cyanseek.github.io/RoboShift/) or [中文回放](https://cyanseek.github.io/RoboShift/zh/). The model selector shows archived decisions. For local work, use the [RoboShift checkout](https://github.com/cyanseek/RoboShift) as the working directory. This is a simulator with software handoffs.

## Choose the requested test

- For one short takeover using a recorded belt and a live SQLite desk, run `python -m roboshift handoff --case 11 --auto`. Python 3.10–3.13 suffices. The automatic control demonstrates the protocol.
- For your own agent, start `python -m roboshift mcp --raw` as a local stdio process with the checkout as its working directory. Use a virtual environment with `requirements.txt` installed. The default shift has changing orders. Omit `--raw` for calibrated receiver labels. For the interactive UI use `python -m roboshift desk --open --lang en` or `--lang zh`.
- For a full physical example run `python -m roboshift run --task second-shift --out runs/example.json` with a fresh filename. Check it with `python -m roboshift replay runs/example.json` in the same environment.
- For a retrospective audit start at the [results index](https://github.com/cyanseek/RoboShift/tree/main/results). The [verification guide](https://github.com/cyanseek/RoboShift/tree/main/experiments) separates the 528 original shifts, 288 controller assignments, 128 takeover cases and single-image tests.
- For a full four-order benchmark with a custom JSON Lines process use [the shift adapter](https://github.com/cyanseek/RoboShift/tree/main/integrations/shifts). For [raw camera sessions](https://cyanseek.github.io/RoboShift/camera/) or [matched model decisions](https://cyanseek.github.io/RoboShift/pairs/) inspect the selected case before stating a result. Match the view allowance, sensor interface and denominator to the question.

## Operating a fresh shift

Call `shift_observe` for the task rules. Send `shift_act` one `command` and its observed integer `revision`. A stale action spends a step. `shift_camera` shows the arm or courier. The receiver requires an on-site inspection. Read the latest order after an edit. A release receipt verifies that a parcel left the station. Check the receiver before signing. If asked to measure an unaided policy, provide only the specified public interface and brief. Keep the evaluator, case IDs, reference actions and scores out of its context.

## Reviewing a timeout

After a timeout, read the journal before retrying. To test the reviewer, use `python -m examples.closeout` or start MCP with `--review` and call `shift_review` before retrying and before finishing. Report this assistance. In raw mode the reviewer sees no inspection labels. Compare [early and late reads](https://cyanseek.github.io/RoboShift/field/#timing) separately from the 528 pre-finish reviews. A ready signal describes the public record. Only the terminal audit can grade a completed job.

## Delayed pointing

For the separate [pointing and pushing task](https://cyanseek.github.io/RoboShift/pointing/), name the clock, delay, controller and counting unit. Use `python -B -S -m experiments.pointing.verify_motion` to check the simulator records and `python -B -S -m experiments.pointing.check_tables` to audit video aggregates. The data include scripted points, synthetic speech timing and simulation. Report target selection separately from physical execution.

## Reporting

State whether the run was live simulation, archived replay or logic only. Distinguish a signed order from a completed delivery and a delivery with the required evidence. Include counts, denominators and the observation mode. Keep independent controller programs separate from turn-by-turn model choices. Hardware outcomes and the reliability of a commercial service cannot be inferred from this benchmark.
