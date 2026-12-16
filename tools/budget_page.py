"""Build a bilingual proof-of-delivery comparison and inspection calculator."""
from __future__ import annotations

import argparse
import re

from experiments.bounds import grid
from experiments.revisit import read
from tools.studies import CODE, RESULTS, TEMPLATE, URL, Export, compact, rows

# The order of the cells stays fixed by kit, even when service order changes.
NAMES = {"immediate": ("逐件签收", "Sign immediately"),
         "no-return": ("末次到站签收", "Last regular visit"),
         "deferred": ("等四单全看完", "Wait for all four"),
         "selective": ("按需回访", "Selective returns"),
         "alternate": ("交替配送", "Alternate sites")}


def records():
    summaries, data = {}, {}
    for study in ("routing", "revisit"):
        for item in rows(RESULTS / study / "summary.csv"):
            s, p = item["split"], item["policy"]
            summaries.setdefault(s, {})[p] = {
                k: int(item[k]) for k in ("documented", "views", "revisits", "actions",
                                          "max_views", "max_actions")}
            summaries[s][p]["meters"] = float(item["distance_m"])
        for r in rows(RESULTS / study / "runs.csv"):
            s, p = r["split"], r["policy"]
            key = r["case"].split("-")[1]
            data.setdefault(s, {}).setdefault(p, {})[key] = r
    sources = {item["source"] for d in data.values() for g in d.values() for item in g.values()}
    index = {(path, record["sha256"]): record for path in sorted(sources)
             for record in read(RESULTS / path)}
    traces = {}
    for split, group in data.items():
        for name, shifts in group.items():
            if set(shifts) != {format(i, "04b") for i in range(16)}:
                raise ValueError("Incomplete shelf states")
            for key, row in shifts.items():
                uid = row["sha256"]
                run = index[row["source"], uid]
                trace = run["transcript"]
                facts = run["facts"]
                if (row["commands"].split("|") != [x["action"] for x in trace] or
                        row["case"] != facts["case"] or not run["score"]["passed"] or
                        run["mode"] != "physics" or len(trace) != int(row["actions"])):
                    raise ValueError(uid)
                events = []
                for item in trace:
                    after = item["after"]
                    reply = after["last"]
                    events.append([item["action"], after["cart"]["station"],
                                   reply.get("view", reply["status"])])
                order = {x["kit"]:x["code"] for x in facts["orders"]}
                stops = [[x["site"], order[x["kit"]], x["ref"]] for x in facts["receipts"]]
                traces[uid] = dict(case=row["case"], proof=run["score"]["verified"],
                                    views=len(facts["inspection"]), trip=int(row["drives"]) > 8,
                                    meters=round(float(row["distance_m"]), 2), events=events,
                                    stops=stops, source=row["source"])
                shifts[key] = uid
            checks = [traces[x] for x in shifts.values()]
            for col, value in (("documented", sum(r["proof"] for r in checks)),
                               ("revisits", sum(r["trip"] for r in checks)),
                               ("views", sum(r["views"] for r in checks)),
                               ("actions", sum(len(r["events"]) for r in checks))):
                if summaries[split][name][col] != value:
                    raise ValueError((split, name, col))
    return dict(runs=data, traces=traces, totals=summaries, grid=grid(4))


BODY = """
<div class="eyebrow"><b></b> {{配送机器人 · MuJoCo 仿真|Robot delivery · MuJoCo simulation}}</div>
<h1>{{签收证据一样，<em>少跑六趟。</em>|Same proof of delivery. <em>Six fewer trips.</em>}}</h1>
<p class="leadtext">{{每班四单，送往两个站点。把“西西东东”改成“西东西东”，16 班仍全部送到，11 班有完整相机记录，配送车少跑了 96.78 米。|Four parcels per shift, two destinations. Alternate stops instead of grouping them and the courier travels 96.78 m less. All 16 shifts finish, 11 with a complete camera record.}}</p>
<div class="viewbar">
  <div id="schedule" role="group" aria-label="{{初始工单顺序|Initial work order queue}}">
    <button data-split="permuted" aria-pressed="true">{{西西东东|West first, then East}}</button>
    <button data-split="original" aria-pressed="false">{{东西东西|East and West in turn}}</button>
  </div>
  <span>{{平均每班最多看 5 次 · 共 80 次|5 views per shift on average · 80 total}}</span>
</div>
<div class="tablepan"><table id="fleet"><caption>{{两站必须现场签收。每行合计 16 班。选择一行查看原始指令。|Signatures are collected on site. Each row totals 16 shifts. Select a row for the commands.}}</caption>
<thead><tr><th>{{配送方案|Dispatch plan}}</th><th>{{留证|Proof}}</th><th>{{回访|Extra trips}}</th><th>{{查看次数|Views}}</th><th>{{指令|Actions}}</th><th>{{里程|Distance}} (m)</th></tr></thead>
<tbody>@TOTALS</tbody></table></div>
<div id="routeDeck" aria-live="polite">
<strong id="planStats"></strong><p id="explain">{{相机确认必须在签收前完成。可留单，等下次送货时再确认。|Check the camera before signing. An open order can wait for the next delivery to that site.}}</p>
<div id="gridRuns"></div><small>{{✓ 证据完整　– 缺复查　↩ 额外回访　·　选一班查看指令|✓ Documented　– Missing checks　↩ Extra trip　·　Select a shift to inspect}}</small></div>
<noscript>{{上表对应西西东东，交互与逐步指令需启用 JavaScript。|The table shows the West-first queue. Enable JavaScript for other queues and individual commands.}}</noscript>
<div id="inspector">
<div class="pick"><label>{{选一班|Shift}} <select id="assignment" aria-label="{{按套件编号选班次|Shift by kit pattern}}"></select></label>
<span>{{按红、蓝、绿、黄排列，1 表示物品卡在途中，0 表示已到位。|Red, blue, green, yellow in kit order. 1 means stalled, 0 means arrived.}}</span></div>
<div id="stops"></div>
<div class="subhead"><h2 id="caseTitle"></h2><span id="caseStats"></span></div>
<div id="steps" tabindex="0" role="region" aria-label="{{全部仿真指令|All simulation commands}}"></div><div id="credit"></div>
</div>
<p class="legend">{{这是五个确定性程序在两个布局上的 160 个任务分配。同一情形下指令完全相同就共用轨迹。三套调度方案是在看到逐件签收和延后签收的结果后设计的。|Five deterministic programs, two layouts and 160 assignments. Identical cases with identical commands share a trace. The three dispatch rules were designed after reviewing the two signing baselines.}}</p>
<div class="downloads"><a href="@ROOTdata/routing-runs.csv">{{三种调度|Dispatch runs}} · CSV ↓</a><a href="@ROOTdata/revisit-runs.csv">{{两种签收|Signing runs}} · CSV ↓</a><a href="@CODEresults/routing/">{{回访下界与代码|Trip bound and code}} ↗</a></div>
<section class="calc" id="calculator">
<div class="eyebrow"><b></b> {{四件物品 · 精确计算|Four parcels · Exact calculation}}</div>
<h2>{{相机至少要看几次？|How many views do you need?}}</h2>
<p class="leadtext">{{这里先不计行车和指令成本。把 16 种等可能的情况各算一遍。可选不同的最低送达和留证目标，每一格都同时满足两个目标。|Set two minimum targets over 16 equally likely assignments. Each result meets both targets. This calculation charges for camera views only.}}</p>
<div class="calcbox">
  <div class="ranges">
  <label for="p">{{至少完成几班|Shifts completed}} <output for="p" id="pv">16</output></label>
  <input id="p" type="range" min="0" max="16" value="16">
  <label for="w">{{至少几班证据齐全|Shifts with full proof}} <output for="w" id="wv">11</output></label>
  <input id="w" type="range" min="0" max="16" value="11">
  <div class="targets"><button data-goal="16,8">16 + 8</button><button data-goal="16,11">16 + 11</button><button data-goal="6,2">6 + 2</button></div>
  </div>
  <div class="costs" aria-live="polite">
  <article><h3>{{必须立刻确认|Immediate}}</h3><div id="immediate"></div></article>
  <article><h3>{{允许延后确认|Deferred}}</h3><div id="deferred"></div></article>
  </div>
</div>
<p id="diff"></p>
<p class="legend">{{“立刻”指查看下一件物品前确认本次补推。延后确认允许最后统一处理。一次查看只知道一个物品的位置。四件各自独立，卡住的概率各为一半，补推一次必定成功。未送到的班次也计入相机开销。|Immediate means confirming a recovery before inspecting the next parcel. Deferred confirmation may wait until all first views are in. Each view reveals one item. Stalls are independent with probability ½ and one advance reliably resolves each stall. Views on failed shifts count.}}</p>
<p class="legend">{{总计和均值对应确定性策略。随机策略可独立抽签选择如何处理这一班，按送达率、证据齐全率和相机用量的期望考核。它不保证每组 16 班都达到目标。图表按平均用量计费，每班有硬上限时请看另一组结果。|Totals and means refer to deterministic policies. With randomized policies the targets and cost are expectations over both the assignments and the policy’s choices. A batch of 16 can vary. A fixed limit per shift is a separate constraint.}}</p>
<div class="downloads"><a href="@CODEexperiments/bounds/">{{算法和可执行策略|Algorithm and policies}} ↗</a><a href="@ROOTdata/inspection-costs.json">{{全部计算值|Full grid}} · JSON ↓</a><a href="@CODEexperiments/BUDGET.md">{{每班固定上限|Per-shift limits}} ↗</a><a href="../camera/index.html">{{看 GPT 怎么用相机|How GPT spent its views}} →</a></div>
</section>
"""


def page(zh, data):
    def t(c, e):
        return c if zh else e

    lang = t("zh-CN", "en")
    url = URL + t("zh/", "") + "budget/"
    title = t("配送机器人要回去几趟才能确认签收？", "Proof of delivery for a robot courier") + " · RoboShift"
    desc = t("两站四单，换个配送顺序可少回访六次。比较五种调度、原始动作和相机成本。",
             "Compare five dispatch rules in a MuJoCo robot delivery benchmark. Read every command and calculate the camera cost of proof of delivery.")
    meta = {"@context": "https://schema.org", "@type": "Dataset", "name": title, "description": desc,
            "url": url, "inLanguage": lang, "isPartOf": {"@type": "WebSite", "name": "RoboShift", "url": URL},
            "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv",
                              "contentUrl": URL+"data/"+f+"-runs.csv"} for f in ("routing", "revisit")]}
    body = ""
    for name, label in NAMES.items():
        stats = data["totals"]["permuted"][name]
        body += f'<tr data-policy="{name}"><td><button>{t(*label)}</button></td>'
        body += ''.join(f"<td>{stats[col]}</td>" for col in ("documented", "revisits", "views", "actions"))
        body += f'<td>{stats["meters"]:,.2f}</td></tr>\n'
    source = TEMPLATE.replace("@BODY", BODY).replace("study.js", "budget.js")
    source = source.replace("</head>", '<link rel="stylesheet" href="@ROOTbudget.css"></head>')
    text = re.sub(r"\{\{([^{}|]+)\|([^{}]+)\}\}", lambda m:t(*m.groups()), source)
    for slot, value in {"@TITLE": title, "@DESC": desc, "@BASE": URL, "@URL": url, "@LANG": lang,
                        "@META": compact(meta), "@ROOT": t("../../", "../"), "@CODE": CODE,
                        "@OTHER": t("../../", "../zh/")+"budget/index.html", "@NAME": "budget",
                        "@POSTER": "roboshift", "@L": t("zh", "en"), "@TOTALS": body,
                        "@NEXTLABEL": t("查看配对实验", "Inspect matched pairs"), "@NEXT": "pairs"}.items():
        text = text.replace(slot, value)
    if re.search("@[A-Z]", text):
        raise ValueError("Unfilled slot")
    return text


def build(check):
    data = records()
    out = Export(check)
    out.emit("data/budget.js", "window.COURIER="+compact(data)+";\n")
    out.emit("data/inspection-costs.json", compact(data["grid"])+"\n")
    for study in ("routing", "revisit"):
        out.emit("data/"+study+"-runs.csv", (RESULTS / study / "runs.csv").read_text(encoding="utf8"))
    for zh in (True, False):
        out.emit(("zh/" if zh else "")+"budget/index.html", page(zh, data))
    print("160 assignments,", len(data["traces"]), "distinct traces,", len(out.files), "exports")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)
