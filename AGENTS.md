# RoboShift for agents

Use Python 3.10–3.13 from the checkout root. The default experiments and demos require no service credentials. Install only the optional features you use.

* To see a result without installing packages, run `python -m roboshift handoff --case 11 --auto`. This uses previously simulated motion and an in-memory work queue.
* For the live arm, cart and receiver, install `python -m pip install -r requirements.txt`, then run `python -m roboshift run --task second-shift --out runs/check.json`. Reproduce with `python -m roboshift replay runs/check.json`.
* Start an MCP server over stdio with `python -m roboshift mcp --raw`. One process serves one shift. Use `shift_observe` and `shift_act` with the current revision. An inspection returns an image. A release receipt cannot tell you whether the sample arrived.
* Test a separate local policy over JSON Lines using [the driver](integrations/agent/README.md). Do not pass case labels, order indices from the dataset, image filenames or hidden simulator state to an evaluated policy.
* To reproduce an ambiguous timeout locally, run `python -m examples.closeout`. In an assisted session, start MCP with `--review`. Call `shift_review` before retrying and before `finish`. Test the archive with `python -B -S -m experiments.field.monitor` and `python -B -S -m experiments.field.timing`.
* To review results, distinguish a recorded signature, a completed physical job and the evidence available at signing. Include the observation format and budget. A verified score checks a trace, not a person's intent.
* The desktop and MCP interfaces operate on a local simulation. Microphone access is optional. Use synthetic fixtures for tests. Keep private audio, access files, user logs, credentials, local paths and test recordings out of public contributions.
* Run `python -m unittest discover -s tests` and `python -m experiments.check` for changes to protocols. Keep immutable trial evidence aligned with its original source fingerprint. Record any new study as a separate version.
