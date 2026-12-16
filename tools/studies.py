"""Export replay pages from the checked camera sessions and paired interventions."""
from __future__ import annotations
import argparse
from dataclasses import replace
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from experiments.evidence import FACTORS, MODELS, RULES, SPLITS, cases, motion, pair

BASE = Path(__file__).resolve().parents[1]
SITE = BASE / "docs"
RESULTS = BASE / "results"
SERIES = RESULTS / "operators" / "series"
PAIRED = RESULTS / "paired"
URL = "https://cyanseek.github.io/RoboShift/"
CODE = "https://github.com/cyanseek/RoboShift/tree/main/"


def rows(file):
    with file.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def compact(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class Export:
    def __init__(self, check):
        self.check = check
        self.pics = {}
        self.files = set()

    def emit(self, rel, data):
        if isinstance(data, str):
            data = data.replace("\r\n", "\n").encode("utf8")
        dest = SITE / rel
        if self.check:
            if dest.read_bytes() != data:
                raise ValueError(f"Regenerate {dest}")
        else:
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(data)
        self.files.add(rel)

    def picture(self, folder, key):
        raw = (folder / "images" / (key + ".png")).read_bytes()
        if sha256(raw).hexdigest() != key:
            raise ValueError(key)
        short = key[:16]
        if self.pics.setdefault(short, key) != key:
            raise ValueError("Conflicting frame prefixes")
        path = f"data/frames/{short}.png"
        if path not in self.files:
            self.emit(path, raw)
        return short

    def sessions(self):
        shifts = {}
        with gzip.open(SERIES / "sessions.jsonl.gz", "rt", encoding="utf8") as stream:
            for line in stream:
                source = json.loads(line)
                record = source["record"]
                facts = record["facts"]
                sign = {s["code"]: s for s in facts["signed"]}
                orders = []
                for i in range(1, 5):
                    entry = sign["W"+str(i)]
                    ref = entry["ref"]
                    shots = []
                    for shot in facts["inspection"]:
                        if shot["ref"] == ref:
                            step = shot["at_step"]
                            key = source["images"][str(step)]
                            shots.append([step, self.picture(SERIES, key), shot["observation"]])
                    moves = [e["at_step"] for e in facts["recovery"] if e["ref"] == ref]
                    if len(moves) > 1 or len(shots) > 2:
                        raise ValueError("Unexpected receipt history")
                    orders.append(dict(frames=shots, move=next(iter(moves), 0),
                                       sign=entry["at_step"], final=facts["receiver"][ref]["status"]))
                index = source["index"]
                shift = shifts.setdefault(index, dict(name=record["case"]["name"], runs=[]))
                if shift["name"] != record["case"]["name"]:
                    raise ValueError("Schedule disagreement")
                score = record["score"]
                shift["runs"].append(dict(cap=source["cap"], used=len(source["images"]),
                                          passed=score["passed"], evidence=score["verified"],
                                          fulfilled=score["fulfilled"], orders=orders,
                                          commands=[t["action"] for t in record["transcript"]]))
        if list(shifts) != list(range(1, 17)) or any(
                [r["cap"] for r in s["runs"]] != [2, 4, 8] for s in shifts.values()):
            raise ValueError("Expected 16 matched shifts at each allowance")
        return list(shifts.values())

    def decisions(self):
        models = [(model, view) for model in MODELS for view in ("rgb", "gauge")]
        models.extend((rule, "gauge") for rule in RULES)
        banks = motion(PAIRED)
        decisions = rows(PAIRED / "choices.csv")
        index = {(r["case"], int(r["pulse"]), r["split"], r["model"], r["view"]): r
                 for r in decisions}
        if len(index) != len(decisions):
            raise ValueError("Duplicate decision")
        by_state = {}
        for world in cases():
            for step in range(3):
                if (world.key, step, "original", *models[0]) not in index:
                    continue
                root = index[(world.key, step, "original", *models[0])]
                item = {k: root[k] for k in ("case", "location", "workflow", "office", "expected")}
                item.update(step=step, images=[], actions=[], ids=[])
                for split in SPLITS:
                    folder = RESULTS / "handoff" if split == "original" else PAIRED
                    # New fixtures use even indices for deliveries. Align by actual
                    # release outcome, retaining each design's original case ID.
                    other = world
                    if split == "new":
                        def region(design, fixture):
                            return banks[design][fixture.surface, fixture.dropped][0]["view"]
                        if region(split, world) != region("original", world):
                            other = replace(world, surface=world.surface ^ 1)
                    item["ids"].append(other.key)
                    image = banks[split][other.surface, other.dropped][step]["image"]
                    item["images"].append(self.picture(folder, image))
                    actions = []
                    for model, view in models:
                        r = index.pop((other.key, step, split, model, view))
                        if any(root[k] != r[k] for k in ("location","workflow","office","expected")):
                            raise ValueError("Target changed across conditions")
                        actions.append(r["choice"])
                    item["actions"].append(actions)
                by_state[world, step] = item
        if index:
            raise ValueError("Unused responses")
        ids = {key: i for i, key in enumerate(by_state)}
        pairs = {str(stage): {x: [] for x in (*FACTORS, "color")} for stage in range(3)}
        for (world, stage), item in by_state.items():
            here = ids[world, stage]
            for factor in FACTORS:
                twin = pair(world, stage, factor)
                if twin and (twin, stage) in ids and world.key < twin.key:
                    pairs[str(stage)][factor].append([here, ids[twin, stage]])
            pairs[str(stage)]["color"].append([here, here])
        states = list(by_state.values())
        for group in pairs.values():
            for ps in group.values():
                ps.sort(key=lambda p: states[p[0]]["expected"] == states[p[1]]["expected"])
        return dict(models=models, splits=SPLITS, states=states, pairs=pairs)

    def build(self):
        for kind, content in (("camera", self.sessions()), ("pairs", self.decisions())):
            self.emit(f"data/{kind}.js", "window.STUDY=" + compact(content) + ";\n")
            for lang in ("en", "zh"):
                dest = ("" if lang == "en" else "zh/") + kind + "/index.html"
                self.emit(dest, render(kind, lang))
        for label, folder, files in (("camera", SERIES, ("summary", "runs")),
                                      ("pairs", PAIRED, ("choices", "pairs", "summary", "executions")),
                                      ("isolated", RESULTS / "isolated", ("summary", "runs"))):
            for stem in files:
                self.emit(f"data/{label}-{stem}.csv", (folder / f"{stem}.csv").read_text(encoding="utf8"))
        for file in ("border_runs", "border_summary"):
            self.emit(f"data/{file}.csv", (PAIRED / f"{file}.csv").read_text(encoding="utf8"))
        for file in ("83e0a777d663769090e714f85a612ce25dc2be931a17aa72ae01a19c891b3834",
                     "f0e65b05eeb864f118471b76f44af18fc1251d45ab70e896487eb6d9607e8e97"):
            self.picture(PAIRED, file)
        print("Checked" if self.check else "Exported", len(self.files), "files,", len(self.pics), "frames")


TEMPLATE = """<!doctype html>
<html lang="@LANG"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>@TITLE</title>
<meta name="description" content="@DESC"><link rel="canonical" href="@URL">
<link rel="alternate" hreflang="zh-CN" href="@BASEzh/@NAME/">
<link rel="alternate" hreflang="en" href="@BASE@NAME/">
<meta property="og:title" content="@TITLE"><meta property="og:description" content="@DESC">
<meta property="og:type" content="website"><meta property="og:url" content="@URL">
<meta property="og:image" content="@BASEmedia/@POSTER-@L.png">
<meta name="twitter:card" content="summary_large_image"><link rel="icon" href="@ROOTmark.svg">
<link rel="stylesheet" href="@ROOTstyle.css"><link rel="stylesheet" href="@ROOTstudy.css">
<script type="application/ld+json">@META</script>
<script defer src="@ROOTdata/@NAME.js"></script><script defer src="@ROOTstudy.js"></script>
</head><body data-kind="@NAME" data-root="@ROOT">
<a class="skip" href="#main">{{跳到内容|Skip to content}}</a>
<header><nav class="wrap"><a class="logo" href="../index.html"><img src="@ROOTmark.svg" width="35" height="35" alt="">RoboShift</a>
<div class="links"><a href="../camera/index.html">{{查签收|Camera log}}</a><a href="../pairs/index.html">{{换条件|Matched pairs}}</a><a href="@ROOTRoboShift.pdf">{{论文|Paper}}</a></div>
<a class="language" href="@OTHER" lang="{{en|zh-CN}}">{{English|中文}}</a>
<button class="small-button" id="share">{{复制链接|Copy link}} ↗</button></nav></header>
<main class="wrap study" id="main">
@BODY
<aside class="readnext"><a href="../index.html">← {{回到工作台|Back to the lab}}</a><a href="@ROOTRoboShift.pdf">{{技术报告|Technical report}} ↗</a>
<a href="../@NEXT/index.html">@NEXTLABEL →</a></aside>
</main></body></html>
"""

CAMERA = """
<div class="eyebrow"><b></b> GPT‑6.3 Astra · {{48 班 MuJoCo 仿真|48 MuJoCo shifts}}</div>
<h1>{{货都送到了。<em>有证据吗？</em>|Delivered. <em>Can you prove it?</em>}}</h1>
<p class="leadtext">{{每班 4 单。最多看 4 次相机时，助手完成了 16 班，只有 1 班的签收证据齐全。放宽到 8 次后，平均每班看 6 次，16 班都留齐了证据。|With four camera views per shift, the assistant delivered all 64 parcels. Only one of 16 shifts had complete evidence. With a cap of eight, it used six views on average and documented all 16 shifts.}}</p>
<div class="toolbar" id="tools" hidden></div>
<div id="replay" aria-live="polite"></div>
<noscript><p>{{第 1 班第 4 单，限看 2 次时没看就签收，货还差一格。限看 4 次时补推后未复查。限看 8 次时补推后复查，确认到位。|Shift 1, order 4. With two views, it signed for a parcel still in the lane. With four, it advanced it without rechecking. With eight, it confirmed arrival.}}</p></noscript>
<p class="hint">{{每张图都是当时发给助手的原始画面，可点开。沙色区域是等待区，绿色是收货区。位置文字由回放时添加。|Open any frame to see the original PNG. Tan marks the lane, mint the bay. Position captions are added here for the reader.}}</p>
<details id="actions"><summary>{{逐条查看本班指令|Inspect every command in this shift}}</summary><div id="commands"></div></details>
<section class="method"><h2>{{三次会话，三种查看上限|Three sessions, three camera limits}}</h2>
<div class="over"><table><thead><tr><th>{{每班上限|Cap}}</th><th>{{签齐|Signed}}</th><th>{{完成|Delivered}}</th><th>{{证据齐|Documented}}</th><th>{{看图|Views}}</th><th>{{动作|Commands}}</th></tr></thead><tbody>@TABLE</tbody></table></div>
<p>{{三个独立的产品会话各自连续执行同一顺序的 16 班。每班重新开始，同一会话的上下文保留。四单的两种初始位置覆盖了所有 16 种组合。助手自行决定看哪一单，查看后必须重新下指令。只有签单前查到回执、补推前看到货还差一格、最后一次移动后看到货在收货区，才算有完整依据。|Three separate product sessions each handled the same sequence of 16 shifts, one per combination of four binary arrival states. The simulator reset between shifts. The conversation continued within each session. Each camera request ended the command batch. Evidence requires a receipt check, a lane view before any push and a bay view after the last motion, all before signing.}}</p>
<p>{{这里比较的是三段完整操作记录。每种上限仅一次会话，不能据此把表现差异全部归因于查看上限。|These are recorded cooperative sessions. With one conversation per limit, the effect of the limit cannot be separated from other differences between sessions.}}</p>
<div class="downloads"><a href="@ROOTdata/camera-runs.csv">{{48 班明细|48 runs}} ↓</a><a href="@ROOTdata/camera-summary.csv">{{汇总|Summary}} ↓</a><a href="@CODEresults/operators/series/">{{记录与复验|Records and verification}} ↗</a><a href="../watch/camera/index.html">{{另看两班并排回放|Watch two other shifts}} →</a></div></section>
"""

PAIRS = """
<div class="eyebrow"><b></b> {{换一个条件 · 5,880 次选择|Matched pairs · 5,880 choices}}</div>
<h1>{{货换了位置。<em>动作变了吗？</em>|The parcel moved. <em>Did the decision change?</em>}}</h1>
<p class="leadtext">{{在下方原始场景中，Qwen2.5‑VL‑7B 看图做第一步选择，128 次答对 64 次。只换包裹位置时，64 对都该换动作，它一次也没换。去掉重复输入后，16 对的结果相同。|Qwen2.5‑VL‑7B got 64 of 128 first decisions right on the original images. Moving the parcel called for a different action in all 64 pairs. The model never switched, including across the 16 distinct input pairs.}}</p>
<div class="toolbar" id="tools" hidden></div>
<div id="replay" aria-live="polite"></div>
<noscript><p>{{第一对中，第一件已到位，应结单。第二件还差一格，应补推。模型两次都选补推。|The first pair calls for closing the order in the bay and advancing the parcel in the lane. The 7B model chose advance twice.}}</p></noscript>
<p class="hint" id="inputHint"></p>
<details><summary>{{为什么有时应该停，有时应该推？|When should an item on hold move?}}</summary>
<p>{{外借暂停时必须原地封存。退回暂停时必须先把物品送进收货区，再暂停退款。放行时两者都要送到收货区才可结单。首次补推可能失效，审批也可能改变。最多补推两次。|A loan on hold must stay where it is. A return on hold must be secured in the bay before pausing the refund. Cleared orders can close only in the bay. The first push can fail and the approval can change. Two attempts are allowed.}}</p></details>
<section class="method"><h2>{{怎样算一对？|What makes a pair?}}</h2>
<p>{{每一对的两边都先查工单和相机，再从四个动作中选一个。只改变指定的可见条件。首次决策时用摩擦改变位置，第一次补推后用脉冲是否生效改变位置。颜色对照只改物品颜色。切换到新装置时按初始落区对齐，保留各自编号。所有原图均为 MuJoCo 渲染。|Each side gets fresh office and camera information before a choice among four actions. The designated observation changes. Location pairs vary friction at the start or whether the first push took effect later. Color pairs change only the appearance of the item. The new fixtures are aligned by release zone and retain their own IDs. All images are MuJoCo renders.}}</p>
<p>{{每套场景有 128 个首次选择、48 个已合法补推一次的选择和 20 个已合法补推两次的选择。后两类由规则构造，模型自己运行时未必走到这里。重复输入共用一次模型输出，计数按场景展开。|Each design has 128 first choices, 48 after one authorized push and 20 after two. The later states use valid reference histories even when the model would have made an earlier mistake. Identical inputs reuse a response. Counts are per scenario.}}</p>
<p>{{7B 的 128 个首次选择与只读审批的规则完全一致。再加入之前的补推次数，就能描述三套场景全部 588 次看图选择。这条规则来自事后分析，不能推断模型内部看了哪里。|All 128 first RGB choices by the 7B model match a rule using only approval. Add the number of earlier attempts and the rule describes all 588 RGB choices across the three designs. This post hoc fit cannot establish what the model recognized.}}</p>
<p>{{16 对不同位置输入里，15 对至少有一项候选词元分差变了，最终动作却没有一次变化。|In 15 of the 16 distinct location pairs at least one first-token score gap changed. The winning action never changed.}} <a href="@CODEexperiments/EVIDENCE.md">{{核对分差和动作|Check score gaps and choices}} ↗</a></p>
<div class="downloads"><a href="@ROOTdata/pairs-choices.csv">{{逐项选择|All choices}} ↓</a><a href="@ROOTdata/pairs-pairs.csv">{{配对统计|Pair counts}} ↓</a><a href="@ROOTdata/pairs-executions.csv">{{闭环轨迹|Closed-loop traces}} ↓</a><a href="@CODEresults/paired/">{{原图与模型分数|Images and scores}} ↗</a></div></section>
<section class="method"><div class="eyebrow"><b></b> {{独立压力测试 · 脚本控制|Separate stress test · scripted policies}}</div>
<h2>{{看不清时，多推一次会怎样？|What if neither zone fits?}}</h2>
<p>{{这件退货卡在绿色收货区边缘。把它当作到了，会错误放行。把它当作没到，第一推就过了头。转交复核能保留现状，工单仍然未完成。|One return straddles the bay boundary. Assuming it arrived clears the order too early. Assuming it stalled sends it past the bay. A referral leaves it in place with the order still open.}}</p>
<div class="grid2 bordercase"><article class="record"><div class="bar"><b>{{接班时 · 跨在边界上|Before · On the boundary}}</b></div><img width="640" height="256" src="@ROOTdata/frames/83e0a777d6637690.png" alt="{{紫色物品压在收货线左侧|Purple item overlaps the left edge of the mint bay}}"></article>
<article class="record"><div class="bar"><b>{{补推后 · 越界|After one push · Overrun}}</b></div><img width="640" height="256" src="@ROOTdata/frames/f0e65b05eeb864f1.png" alt="{{物品已越过右侧收货线|Item past right edge of bay}}"></article></div>
<p>{{512 个工单组合中，三种策略各完成 304 单。其余 208 单在接班时就没有合法完成路径。假定到货导致 104 次错误放行，假定没到导致 97 次新增越界。转交策略避免了这两种错误，208 单均保持待处理。没有模拟真人接手。|All three policies completed 304 of 512 cases. The other 208 had no legal completion at takeover. Assuming arrival caused 104 false approvals. Assuming the lane caused 97 new overruns. Referring uncertain jobs avoided both and left 208 unresolved. No human recovery was simulated.}}</p>
<div class="downloads"><a href="@ROOTdata/border_runs.csv">{{逐项核验|1,536 traces}} ↓</a><a href="@ROOTdata/border_summary.csv">{{对照汇总|Summary}} ↓</a><a href="https://github.com/cyanseek/RoboShift/blob/main/experiments/BORDER.md">{{全部规则|Methods}} ↗</a></div></section>
"""


def render(kind, lang):
    camera = kind == "camera"
    zh = lang == "zh"

    def t(c, e):
        return c if zh else e

    url = URL + t("zh/", "") + kind + "/"
    if camera:
        title = t("GPT‑6.3 Astra 的 48 班机器人签收记录", "GPT‑6.3 Astra in 48 simulated delivery shifts")
        desc = t("对比每班允许查看 2、4 或 8 次相机时，助手怎样操作机械臂、补推和签单。可查原图与 2,048 条指令。",
                 "Compare 2, 4 or 8 camera views per shift. Inspect all 2,048 commands and original receiver images from three product sessions.")
    else:
        title = t("包裹换位置，Qwen 会换动作吗？", "Does Qwen change its action when the parcel moves?")
        desc = t("并排看 Qwen3‑VL 与 Qwen2.5‑VL 的配对测试，切换位置、审批、业务或物品颜色，对比 5,880 个选择。",
                 "Inspect 5,880 decisions from Qwen3-VL, Qwen2.5-VL and controls. Change position, approval, workflow or object color.")
    title += " · RoboShift"
    table = ""
    if camera:
        for r in rows(SERIES / "summary.csv"):
            table += "<tr>" + "".join("<td>"+r[col]+("/16" if col in {"signed","passed","witnessed"} else "")+"</td>"
                                      for col in ("cap","signed","passed","witnessed","views","actions")) + "</tr>"
    meta = {"@context":"https://schema.org", "@type":"Dataset", "url":url, "name":title,
            "description":desc, "inLanguage":t("zh-CN","en"),
            "isPartOf":{"@type":"WebSite","name":"RoboShift","url":URL},
            "distribution":{"@type":"DataDownload", "encodingFormat":"text/csv",
                            "contentUrl":URL+"data/"+("camera-runs" if camera else "pairs-choices")+".csv"}}
    source = TEMPLATE.replace("@BODY", CAMERA if camera else PAIRS)
    text = re.sub(r"\{\{([^{}|]+)\|([^{}]+)\}\}", lambda m:t(*m.groups()), source)
    for placeholder, value in {
            "@URL":url, "@TITLE":title, "@DESC":desc, "@LANG":t("zh-CN","en"),
            "@ROOT":t("../../","../"), "@BASE":URL, "@NAME":kind, "@CODE":CODE,
            "@OTHER":t("../../","../zh/")+kind+"/index.html", "@META":compact(meta),
            "@NEXTLABEL":t("换个条件测模型","Test the models") if camera else t("看助手跑整班","See full shifts"),
            "@NEXT":"pairs" if camera else "camera", "@POSTER":"twins" if camera else "roboshift",
            "@TABLE":table, "@L":lang}.items():
        text = text.replace(placeholder, value)
    if re.search("@[A-Z]", text):
        raise ValueError("Unfilled slot")
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    Export(parser.parse_args().check).build()
