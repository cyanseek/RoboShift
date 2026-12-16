# Third-party materials

RoboShift code and original documentation use the [MIT license](LICENSE). The following materials keep their original terms, credits and notices.

| Component | What is included | Source and license |
| --- | --- | --- |
| Franka Emika Panda | Reduced set of MuJoCo Menagerie assets and original robot description | [Attribution and manifest](arm/THIRD_PARTY.md) · [Apache 2.0](arm/panda/LICENSE) |
| Open-RMF | Published example task state, task log and schemas | [Source revision](integrations/rmf/THIRD_PARTY.md) · [Apache 2.0](integrations/rmf/upstream/LICENSE.md) |
| OpenSkydive for Windows | Local speech recognizer factory and metered input stream | [Snapshot and credits](integrations/windows_voice/upstream/NOTICE.md) · [MIT](integrations/windows_voice/upstream/LICENSE) |

The [pointing test](https://github.com/cyanseek/RoboShift/blob/main/results/pointing/README.md#annotation-sources) reports scores derived from DAVIS 2017 video annotations. The source videos, annotations and per-click coordinates are excluded. Consult the linked terms and attribution before regenerating the inputs.

The delivery examples use simulated data. Open-RMF reports label the published snapshot and synthetic continuation separately. The optional speech adapter uses installed Windows components. Its videos show synthesized test input and the actual desk interface. The distribution does not include a speech engine, voices or a recording of a person.

Python packages, FFmpeg, fonts, model weights and external desktop applications are not bundled. Model identifiers describe the configurations tested. Check the corresponding model cards before obtaining weights. No organization named here is represented as an endorser of this project.

## Real-robot comparisons

[The Open Track](https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K/tree/92ce78c1e34068547a8a7759736671081373316b/open-track) is part of RoboColosseum-25K by the RoboColosseum team. The dataset card specifies [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0). We computed an aggregate histogram of human preference and progress, with ties and unmatched rows retained. See [the paper](https://arxiv.org/abs/2611.02497).

[StationeryBench](https://openai.robocurve.org/stationerybench/) was reported by Zihan Jack Zhang, Sravanthi Machcha, Sabrina Zou, Tzu Kit Chan and Jay Chooi at Robocurve. We counted progress by task, system and termination code. The recordings and transcripts are links to the publisher. We do not redistribute individual recordings, upstream tables or controller prompts. The [methods](experiments/field/) describe the transformations and source checksums.
