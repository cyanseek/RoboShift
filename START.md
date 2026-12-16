# Start RoboShift · 启动 RoboShift

**Windows** · Extract the project to a writable folder and double-click `RoboShift.cmd`. Use 64-bit Python 3.10–3.13. Keep the console open while using the desk. Stop with Ctrl+C. If prompted, type `y` to install the packages in `requirements.txt` into a dedicated `.venv`. Downloads may be required. An existing incompatible environment is left alone.

**Windows** · 解压到可写目录，双击 `RoboShift.cmd`。使用 64 位 Python 3.10–3.13。保持命令窗口打开，按 Ctrl+C 停止。缺少依赖时，输入 `y` 才会按 `requirements.txt` 在项目的 `.venv` 中安装，可能需要联网。若已有环境版本不匹配，启动器会保留它，请换用匹配的 Python 或在新目录解压。

```powershell
.\RoboShift.cmd --lang zh
.\RoboShift.cmd --lang en --task dispatch
.\RoboShift.cmd --mode logic --no-open
.\RoboShift.cmd --check
```

**Linux / macOS** · Run from the extracted project root. Use an installed Python in the supported range. Headless Linux can use `MUJOCO_GL=egl` if EGL is available.

**Linux / macOS** · 从解压后的项目根目录运行。使用上述版本范围内的 Python。无桌面 Linux 具备 EGL 时可设置 `MUJOCO_GL=egl`。

```sh
python3 bootstrap.py --lang en
python3 bootstrap.py --mode logic --lang zh --no-open
```

The launcher opens the desk in the default browser and chooses Chinese for a Chinese system language, English otherwise. `--no-open` prints the loopback address without opening a browser. `--mode logic` skips the physics packages. `--check` inspects the environment without starting the server or installing packages. `--yes` approves setup for unattended use. Other options pass through to `python -m roboshift desk`. Voice is opt-in.

默认打开本机工作台，中文系统使用中文，其他语言使用英文。`--no-open` 仅打印本机地址，`--mode logic` 跳过物理依赖，`--check` 只检查环境，`--yes` 允许无人值守安装。其他参数原样转交 `python -m roboshift desk`。默认不启用语音。

## Two orders, three parcels · 签两单，发三件

Run `python -m examples.closeout` from the extracted folder. It uses two local MCP sessions and standard Python. Use `python -m roboshift mcp --review --mode logic` to offer a read-only `shift_review` tool to an assistant. Check for a prior release before retrying.

在解压目录运行 `python -m examples.closeout`，只需标准 Python。可用 `python -m roboshift mcp --review --mode logic` 为助手提供只读的 `shift_review` 工具。超时后先查账，再决定是否重发。

## Verify a shift · 验收一个班次

From the project root, use the interpreter that passed `--check`. For a local `.venv` its path is `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux and macOS. Run and replay on the same system. Floating-point results may differ across platforms.

在项目根目录使用 `--check` 显示的 Python。若使用本地 `.venv`，Windows 的解释器为 `.venv\Scripts\python.exe`，Linux 和 macOS 为 `.venv/bin/python`。请在同一环境内生成并重放，跨系统的物理数值可能有细微差异。

```sh
python -m roboshift run --task second-shift --out runs/check.json
python -m roboshift replay runs/check.json
```

Look for `verified: true` in the score and `matches_file: true` in the replay. For a dependency-free check, add `--mode logic` to the run command.

班次分数应显示 `verified: true`，重放应显示 `matches_file: true`。只检查逻辑时，在运行班次的命令中加 `--mode logic`。

## Local speech on Windows · Windows 本地语音

```powershell
.\RoboShift.cmd --lang zh --windows-voice
```

Select a kit and play the desktop speech sample to review a change without microphone access. This option uses .NET Framework 4.8 and the local desktop language pack. The ordinary browser speech option can use a network service. See [voice controls](integrations/windows_voice/README.md).

选中套件后点击“送西站”试听示例，不需要麦克风。此模式需要 .NET Framework 4.8 和本机中文桌面语音包。普通浏览器语音模式可能使用在线服务。[语音操作详解](integrations/windows_voice/README.zh-CN.md)

## Cross-platform replay · 跨平台重放

```sh
python -m roboshift replay runs/check.json --portable
```

The default requires an identical canonical record. The portable check also requires the original digest to match the input. It allows one arm control tick (0.02 s, plus 1 ns rounding) in arm and action durations and up to 1e-10 absolute error in cart odometry, pose, speed, yaw rate and station distances. It lists every class of difference. All scores, action choices, camera readings, deliveries and remaining fields must match. A matching digest alone cannot establish authorship.

默认严格核对完整记录。跨平台模式同时核对输入摘要，允许机械臂和动作耗时相差一个控制周期（20 毫秒，另留 1 纳秒舍入量），车身姿态、速度、角速度、里程误差和站点距离只允许 1e-10 以内的绝对误差。程序列出每类差异。动作、相机读数、交货状态、得分及其他字段必须一致。
