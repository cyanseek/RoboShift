# Third-party model attribution

The Franka Emika Panda model and mesh files are from [Google DeepMind's MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/c78175e250ba36b0c131b8886bdce64eb77bb22a/franka_emika_panda), revision `c78175e250ba36b0c131b8886bdce64eb77bb22a`. Credit goes to the MuJoCo Menagerie contributors and the original developers of the [Franka ROS robot description](https://github.com/frankaemika/franka_ros/tree/develop/franka_description). The [upstream model documentation](panda/README.md) describes the conversion and its provenance. The subset is not an official product or endorsement of this station.

The model is licensed under [Apache License 2.0](panda/LICENSE). Keep that complete license, this attribution, the upstream README and the included manifest with any redistribution of these model files. At the pinned revision the repository root and Panda model directory contained no separate NOTICE file. No upstream file was modified. The upstream README includes links to other upstream files outside the bundled subset.

- `panda/manifest.json` identifies the 15 bundled upstream files, their Git blob IDs and SHA-256 digests. This includes the XML, 12 mesh files, license and README.
- `detail_files.json` lists the sizes and Git blob IDs of the 55 additional optional visual meshes. `fetch_detail.py` fetches them unchanged from the same revision. They are covered by the same model license.
- `panda_station.py` builds the simulated station in memory. Runtime changes include removing the home keyframe, optionally drawing the collision geometry instead of detailed meshes, tuning contact and finger actuation, applying robot gravity compensation and adding task geometry, guided tray motors, packages, cameras and lighting. The original description remains intact. Do not use the subset XML as a standalone full Menagerie distribution.
- The Python runtime, MuJoCo, NumPy, Pillow and FFmpeg are external dependencies. No runtime or encoder binary is bundled.

本仿真站使用 MuJoCo Menagerie 提供的 Panda 模型，保留原模型的 Apache 2.0 许可、上游说明及逐文件校验清单。运行时构建工作站、调节夹爪控制与接触参数，模型原文件保持不变。额外视觉网格按需从同一版本下载。
