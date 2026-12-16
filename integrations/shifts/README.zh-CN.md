# 用本地策略跑完整班次

[English](README.md) · [公开任务说明](../../results/crew/brief.txt) · [示例](example.py)

从取出第一件套件到停车交班，每条指令和参数都由你的程序决定。每次运行覆盖四张工单的全部 16 种待送达与已送达组合。四单共用检查额度。

在完整的 RoboShift 源码根目录使用 Python 3.10–3.13。每次运行用新的日志文件名。

```sh
python integrations/shifts/evaluate.py --out four.jsonl -- python integrations/shifts/example.py
python integrations/shifts/evaluate.py --replay four.jsonl
python integrations/shifts/evaluate.py --split permuted --cap 8 --out eight.jsonl -- python integrations/shifts/example.py
python integrations/shifts/test_shifts.py
```

默认的 `--mode logic` 只用标准库、内存 SQLite 工单和符号动作，适合验证协议。要运行**实时物理仿真**，在当前环境执行 `python -m pip install -r requirements.txt`，在 `--out` 前加 `--mode physics`。这需要可用的 MuJoCo 渲染环境，会实际仿真机械臂、配送车和收货端。两种模式都返回标定后的检查标签。重放使用日志中的模式，建议用相同运行环境逐项精确核对。

| 示例逻辑测试，每组 16 班 | 完整交付 | 证据齐全 | 相机读取次数 |
| --- | ---: | ---: | ---: |
| `--cap 2` | 4 | 0 | 32 |
| `--cap 4`（默认） | 16 | 1 | 64 |
| `--cap 8` | 16 | 16 | 96 |

[现有 Pilot](../../experiments/pilot.py) 在默认的 `original` 和换位的 `permuted` 下都得到上表结果。换位会调整货架布局、服务顺序、目的站、收货设置和回执丢失时机。两组属于配对条件。测试会逐条比对[归档指令](../../results/crew/runs.csv)。

## 接入自己的程序

把 `--` 后的内容替换成可执行文件和分开的参数。每班启动一个新进程。每次从标准输入读一行 UTF-8 JSON，向标准输出写一行，例如 `{"action":"move S2 A"}`，立即刷新。遇到 EOF 以 0 退出。已有 `Pilot(cap)` 的话，可复制[示例](example.py)并替换导入。

* 请求包含 `instructions`、`cap`、`checks_left` 和 `obs`。按公开任务说明读取 `obs` 内的 `orders`、`signed`、`initial`、`slots`、`loaded`、`cart.station`、`step`、`remaining` 和 `last`。
* 到站操作超时后先发 `receipts`，查 `obs.last.receipts` 再决定是否重试。放行回执只能证明已发件。在站点执行 `inspect R1` 后读 `obs.last.view`。已送达时再推进会越过目标。
* 在 64 条指令内显式执行 `finish`。每次 `inspect` 都占额度，包括被拒绝的尝试。首次超额指令记入 `blocked`，故障为 `inspection-limit`，模拟器不会执行它。
* 每次回复含换行最多 4,096 字节，每条指令最多 80 个可打印 ASCII 字符。标准错误输出会丢弃。默认 `--timeout 10` 给每次回复和退出各 10 秒。回复无效、缺失、多余输出、超时和异常退出都会判当班失败，不重试。

## 看懂结果

汇总分别列出签字匹配的班数 `desk`、完整交付的班数 `passed` 和签字时证据齐全的成功班数 `witnessed`。每行日志的 `events` 保存动作和响应摘要，`fault` 标记故障，`score` 保存终局审计结果，中断时为 null。审计通过后若进程异常退出，当班仍判失败。退出码 0 表示运行有效，允许任务失败。1 表示记录了协议故障，2 表示输入或校验错误。

重放不会启动策略或改写日志。它重新执行全部 16 班并核对指令、额度、分数和哈希。传输故障按日志采信，无法证明策略身份或耗时。

**只运行可信程序。** 子进程继承本机访问权限。驱动用种子 20261216 打乱顺序，不发送案例编号、序号、分数或隐藏条件。策略只用请求信息，每班清空外部记忆，不读取日志。隔离依赖双方遵守协议。
