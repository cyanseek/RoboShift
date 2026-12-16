"""Render bilingual evidence and link to the original real-robot recordings."""
import argparse
import json
import re

from experiments.field.recount import STATIONERY, check
from tools.studies import CODE, RESULTS, TEMPLATE, URL, Export, compact, rows

FIELD = RESULTS / "field"
HF = "https://huggingface.co/datasets/RoboColosseum/RoboColosseum-25K"
RULES = {
    "desk": ("签单齐全", "All orders signed"),
    "linked": ("逐单匹配回执", "Matching receipts"),
    "witness": ("逐单核对到货证据", "Check each delivery"),
    "ledger": ("超时未核对就暂缓", "Hold on unresolved timeout"),
    "readback": ("必要时查一次账", "Read once if needed"),
    "serial": ("假定原始回执连续编号", "Trust consecutive IDs"),
    "renumbered": ("重编号后仍查缺号", "Trust IDs after renaming"),
    "masked": ("保守核对，遮去相机读数", "Hold rule without camera labels"),
}
NAMES = {"all": ("三种机器人", "All three robots"), "franka": ("Franka", "Franka"),
         "bimanual-yam": ("双臂 YAM", "Bimanual YAM"), "so101": ("SO-101", "SO-101")}


def records():
    data = json.loads((FIELD / "summary.json").read_bytes())
    runs = list(rows(FIELD / "rules.csv"))
    policies = {}
    for r in runs:
        key = f'{r["part"]}/{r["target"]}'
        policies.setdefault(key, {})[r["rule"]] = [int(r[k]) for k in
            ("n","eligible","accepted","correct_accept","false_accept","held_eligible","reads")]
    if (policies["all/verified"]["readback"] != [528,215,215,215,0,0,34]
            or policies["all/passed"]["witness"][4] != 22
            or policies["all/passed"]["desk"][4] != 160):
        raise ValueError("Revisit the summary")
    return {"robots":{row["robot"]:row for row in data["open_track"]},
            "policies":policies,"examples":data["examples"], "revision":data["revision"]}


BODY = """
<div class="eyebrow"><b></b> {{交班前核对 · MuJoCo 仿真|Proof of delivery · MuJoCo simulation}}</div>
<div class="opening">
<div class="captionblock">
<h1>{{签了两单，<br><em>发了三件。</em>|Two orders.<br><em>Three parcels.</em>}}</h1>
<p>{{两班的发货请求都超时了。甲班的请求没送到。乙班的货已经发出，只丢了回信。两边都重试，只有乙班多发。|Both shifts timed out. In A, the request never made it. In B, the parcel left but the reply was lost. Both retried. Only B sent a duplicate.}}</p>
<p class="result">{{在 528 次仿真中，只看逐单证据还会误放 <b>22</b> 班。对 34 班各查一次账，找出全部 22 班，另 12 班可结单。|Checking each order would clear <b>22</b> failed shifts in 528 simulations. One log read in each of 34 shifts identified all 22 and cleared the other 12.}}</p>
<div class="jumplinks"><a href="#timing">{{早查还是晚查|When to check}} ↓</a><a href="#review">{{复算 528 班|See all 528 shifts}} ↓</a><a href="#clips">{{真机原片|Real robot videos}} ↓</a></div>
</div>
<figure class="movie">
<video id="demo" width="1280" height="880" controls playsinline muted preload="metadata" aria-label="@TITLE" poster="@ROOTmedia/closeout-@L.jpg" src="@ROOTmedia/closeout-@L.mp4">
<track kind="captions" srclang="@LANG" label="{{中文|English}}" src="@ROOTmedia/closeout-@L.vtt"></video>
<div id="jumps" hidden><button data-time="0">{{取件|Pick}}</button><button data-time="3">{{超时|Timeout}}</button><button data-time="6.5">{{查账|Read log}}</button><a href="@ROOTmedia/closeout-@L.mp4">{{下载 12 秒视频|Download 12 s film}} ↗</a></div>
<figcaption>{{实跑节选，按记录重排画面。两班都在第 4 步超时，第 5 步重发。第 20 步，乙班查到未关联的 R1。|Condensed replay from recorded commands and camera frames. Both time out at step 4 and retry at 5. The extra receipt R1 surfaces in B at step 20.}}</figcaption>
</figure></div>
<section class="evidence" id="timing">
<div class="eyebrow">{{01 · 查询次数相同|01 · Same number of log reads}}</div>
<h2>{{一次查账，用在什么时候？|When should the agent spend a read?}}</h2>
<p>{{22 种任务，各换一次布局。20 班没有超时，另外 24 班各查一次。首次超时之前和当步，两套方案的操作和回报完全相同。|We tried 22 tasks in two layouts. Twenty shifts ran without a timeout. In the other 24, each policy read once. The commands and observations matched through the first timeout in each pair.}}</p>
<div class="compare when">@WHEN</div>
<p>{{两个布局改善的是同 7 种任务。提前查账后，重复发货从 16 次降至 2 次，重复扫码从 2 次降至 0 次。后续检查从 66 次增到 72 次，补推从 2 次增到 8 次。|The same seven tasks improved in both layouts. Extra releases fell from 16 to two and extra scans from two to zero. The earlier check led to 72 inspections instead of 66, and eight recovery moves instead of two.}}</p>
<p class="muted">{{早查只花一次，第二次超时就无法再查。剩下两次重复发货都发生在第二次超时后。每次超时都查要读 28 次，44 班全部完成。这是规则程序在设计场景中的表现。|A one-read allowance leaves the second timeout unresolved. Both remaining duplicate releases followed that second timeout. Reading after every timeout took 28 queries and all 44 shifts passed. These are scripted controllers in designed scenarios.}}</p>
<div class="jumplinks"><a href="@ROOTdata/field-timing.csv">{{逐班配对|Every pair}}</a><a href="@ROOTdata/field-timing_totals.csv">{{动作和查询次数|Actions and reads}}</a><a href="@CODEexperiments/field/timing.py">{{复算脚本|Reproduction code}} ↗</a></div>
</section>
<section class="evidence" id="review">
<div class="eyebrow">{{02 · 交班前核对|02 · Before finishing}}</div>
<h2>{{结束前，助手能看出什么？|What can the agent tell before it finishes?}}</h2>
<p>{{核对只用最后一条 finish 指令前可见的操作回报。选择验收条件，查看哪些班次被放行、哪些被暂缓。查账只能发现多发，没法收回已发出的货。|The review sees only public action responses before the final finish command. Change the criterion to see what each check accepts or holds. Reading the log can expose an extra release. It cannot undo it.}}</p>
<div class="filters" id="controls" hidden>
<label>{{验收条件|Criterion}}<select id="target"><option value="verified">{{完成且签单时有证据|Completed with evidence}}</option><option value="passed">{{只看是否完成|Outcome alone}}</option></select></label>
<label>{{样本|Runs}}<select id="part">@PARTS</select></label></div>
<p id="population" class="focusline" aria-live="polite">{{528 班中 215 班完成且签单时证据齐全。|215 of 528 shifts finished with evidence at signing.}}</p>
<div class="scroll" tabindex="0" role="region" aria-label="{{核对规则|Rules}}">
<table><thead><tr><th>{{放行条件|Rule}}</th><th>{{放行|Accepted}}</th><th>{{误放|False accepts}}</th><th>{{达标被暂缓|Eligible held}}</th><th>{{额外查账|Extra reads}}</th></tr></thead>
<tbody>@ROWS</tbody></table></div>
<p class="muted">{{前两条规则在这批记录里结果一样。连续编号法依赖每班从 R1 开始的原始序号。把可见回执从头编号就会掩盖漏项。最后一行只遮去相机读数，未让视觉模型重看图片。|The first two rules tie on this archive. The ID rule requires the original sequence from R1 in each shift. Renaming visible receipts conceals gaps. The final row masks camera labels and makes no call to a vision model.}}</p>
<div class="twonotes"><div><h3>{{两段相同的记录也可能有不同结果|Identical histories, different outcomes}}</h3>
<p>{{按完整指令和公开观察分组，270 组中 27 组既有通过也有失败。在这 528 行上，只据这些记录强制二选一，无论用什么确定性规则，至少错 45 行。|Grouping full commands and public observations gives 270 histories. In 27 groups, outcomes disagree. Any deterministic yes or no outcome rule on these histories must miss at least 45 of the 528 rows.}}</p></div>
<div><h3>{{查账结果如何验证？|How did we verify the extra read?}}</h3>
<p>{{34 次重放只在结束前多读了一次，先前每一步、仿真物体状态和原评分均不变。档案里有重复轨迹，去重后为 402 条，含 24 次查账。|In 34 fresh simulations we added one read before finishing. All earlier steps, physical outcomes and grades matched. After deduplicating complete records, 402 remain with 24 reads.}}</p></div></div>
<div class="runbox"><code>python -m examples.closeout</code><a href="@CODEexamples/closeout.py">{{看两个班次的代码|Run both cases}} ↗</a></div>
<div class="jumplinks"><a href="@ROOTdata/field-decisions.csv">{{逐班明细|Per-shift CSV}}</a><a href="@ROOTdata/field-rules.csv">{{规则汇总|Rule counts}}</a><a href="@CODEresults/field/">{{34 份重放|34 replays}}</a><a href="@CODEexperiments/field/@DOC">{{复现方法|Methods}}</a></div>
</section>
<section id="clips" class="evidence">
<div class="eyebrow">{{03 · 公开真机记录 · StationeryBench|03 · Public robot trials · StationeryBench}}</div>
<h2>{{说了 done，就拿到满分吗？|Does “done” earn full credit?}}</h2>
<p>{{在 100 次 GPT-6 Astra 双臂操作中，15 次以 done 结束。其中 6 次满分，9 次部分完成。拔笔帽第 8 次的终止标签为 give_up，人工评分为 100 分。点开相同任务的原片和逐步记录，直接对照。|Across 100 GPT-6 Astra trials on a two-arm robot, 15 ended with done. Six earned full credit and nine earned partial credit. Marker trial 8 carries a give_up tag and earned 100. Compare the source videos and logs below.}}</p>
<div class="sourcecards">@CLIPS</div>
<p class="muted">{{分数和终止标签来自 Robocurve。完整评分细则没有全部写进任务提示，评分者也知道模型身份。终止原因与得分回答了不同问题。原片由发布者托管。|Robocurve reports the stop code and human score. The task prompts omit details of the full rubric, and graders knew the model identity. The two fields answer different questions. The publisher hosts the recordings.}}</p>
<div class="jumplinks"><a href="@STATION">{{查看全部 200 次真机试验|All 200 source trials}} ↗</a><a href="@ROOTdata/field-stops.csv">{{两种模型的终止数据|Stop codes for both models}}</a></div>
</section>
<section id="pairs" class="evidence">
<div class="eyebrow">{{04 · 公开真机对决 · RoboColosseum-25K|04 · Public head-to-head trials · RoboColosseum-25K}}</div>
<h2>{{赢了对手，任务就完成了吗？|Did the winner finish the job?}}</h2>
<p>{{同一批人评。两种筛选方式。两边的分子完全一样，区别在于是否保留双方都没完成的对决。|One set of judgments and the same number of completed winners. The difference is whether the denominator includes contests where neither robot completed the task.}}</p>
<div class="filters" id="robots" hidden><label>{{机器人|Robot}}<select id="robot">@ROBOTS</select></label></div>
<div class="compare" aria-live="polite">
@RATES
</div>
<p class="focusline" id="neither">@NEITHER</p>
<p class="muted">{{只算有胜负、两条记录能互相对应的对决。满分指进度 100。限定至少一方满分属于事后筛选，并非事先知道哪个机器人会完成。|Only reciprocal pairs with a clear winner enter these rates. Full credit means progress 100. Restricting to pairs with any completion uses the observed outcome. It cannot predict success in advance.}}</p>
<div class="jumplinks"><a href="@HF/tree/@REV/open-track">{{原始数据|Original data}} ↗</a><a href="@ROOTdata/field-pairs.csv">{{配对计数|Pair counts}}</a><a href="https://arxiv.org/abs/2611.02497">{{原论文|Source paper}} ↗</a></div>
</section>
<section class="evidence">
<h2>{{用自己的设备测|Try the handover on your setup}}</h2>
<p>{{20 份交班任务卡，先记录设备再判读动作。我们还没在实机上执行这套方案。以上两组公开真机记录各自独立，均未运行 RoboShift 的关单检查。|The kit includes 20 handover cards, a logging protocol and a checker. We have yet to run this protocol on hardware. The two external datasets above are independent. Neither tested RoboShift’s review.}}</p>
<div class="jumplinks"><a href="@CODEexperiments/field/@KIT">{{查看准备步骤|Prepare the study}} ↗</a><a href="@ROOTdownloads/RoboShift-lab.zip">{{下载仿真工作台|Download the simulated lab}} ↘</a></div>
</section>
"""

def page(zh, data):
    def t(a, b):
        return a if zh else b

    title = t("机器人签了两单，发了三件 · RoboShift", "Two signed orders, three parcels · RoboShift")
    desc = t("重放两次配送超时，核对 528 个仿真班次。查看 StationeryBench 真机原片和 RoboColosseum 对决的完成率。",
             "Replay two timeouts and review 528 simulated shifts. Compare StationeryBench videos with human scores and inspect completion rates in RoboColosseum.")
    lang, short = t("zh-CN", "en"), t("zh", "en")
    url = URL + t("zh/", "") + "field/"
    film = URL + "media/closeout-" + short
    meta = {"@context":"https://schema.org", "@type":"VideoObject", "url":url, "name":title,
            "description":desc, "thumbnailUrl":film+".jpg", "contentUrl":film+".mp4",
            "duration":"PT12S", "inLanguage":lang, "uploadDate":"2026-12-17"}
    choices = {"all":("全部记录","All shifts"), "unique":("整条记录去重","Distinct records"),
               "work":("原布局","First layout"),"transfer":("换布局","Changed layout"),
               "independent":("独立条件","Independent"),"station":("按站点共享","By station"),
               "common":("全班共享","Common")}

    def options(names):
        return "".join(f'<option value="{k}">{t(*v)}</option>' for k,v in names.items())

    tr = ""
    for rule, label in RULES.items():
        n, eligible, yes, hit, error, held, reads = data["policies"]["all/verified"][rule]
        tr += (f'<tr data-rule="{rule}"><th scope="row">{t(*label)}</th><td>{yes}</td>'
               f'<td>{error}</td><td>{held}</td><td>{reads}</td></tr>\n')

    cards = ""
    for item in data["examples"]:
        what = (t("拔笔帽","Uncap marker") if item["task"] == "T1" else
                t("往碗里倒回形针","Pour paper clips"))
        host, run = STATIONERY + "runs/", item["run"]
        label = f'{what} · #{item["trial"]}'
        cards += (f'<article><h3>{label}</h3><code>{item["termination"]}</code>'
                  f'<strong>{item["points"]}<small> / 100</small></strong>'
                  f'<a href="{host}videos/{run}.mp4" aria-label="{label} · {t("原片","Video")}">'
                  f'▶ {t("原片","Video")}</a><a href="{host}transcripts/{run}.html" '
                  f'aria-label="{label} · {t("记录","Log")}">{t("记录","Log")} ↗</a></article>\n')
    timing = {r["method"]:r for r in rows(FIELD/"timing_totals.csv") if r["group"] == "all"}
    when = ""
    for key,label in [("late",t("交班前再查","Read at closeout")),("early",t("首次超时就查","Read at first timeout"))]:
        item = timing[key]
        n, hits, reads = (int(item[k]) for k in ("n","verified","reads"))
        when += (f'<article><h3>{label}</h3><strong>{hits} / {n}</strong>'
                 f'<span>{t(f"完成且留证 · 查 {reads} 次",f"Verified · {reads} reads")}</span>'
                 f'<div><i style="width:{hits/n:.4%}"></i></div></article>')
    sample = data["robots"]["all"]
    rates = ""
    for field, label in [("decided",t("全部分出胜负的对决","All decisive pairs")),
                         ("any_full",t("其中至少一方满分","At least one full score"))]:
        n, d = sample["winner_full"], sample[field]
        rates += (f'<article id="{field}"><h3>{label}</h3><strong>{n/d:.2%}</strong>'
                  f'<span>{n:,} / {d:,}</span><div><i style="width:{n/d:.4%}"></i></div></article>')
    neither = t("7,580 对双方都没完成。仅一方满分的 1,470 对里，满分方赢了 1,469 对。",
                "Neither finished in 7,580 pairs. Where only one finished, that robot won 1,469 of 1,470.")
    src = TEMPLATE.replace("@BODY", BODY).replace("study.js","field.js")
    src = src.replace("@POSTER-@L.png", "closeout-@L.jpg").replace(
        "</head>", '<link rel="stylesheet" href="@ROOTfield.css"></head>')
    src = re.sub(r"\{\{([^{}|]+)\|([^{}]+)\}\}", lambda m:t(*m.groups()), src)
    for k,v in {"@META":compact(meta),"@TITLE":title,"@DESC":desc,"@BASE":URL,"@URL":url,
                "@LANG":lang, "@ROOT":t("../../","../"),"@CODE":CODE, "@L":short,
                "@OTHER":t("../../","../zh/")+"field/index.html", "@NAME":"field",
                "@NEXTLABEL":t("再看 0.2 秒","A later camera check"),"@NEXT":"pointing",
                "@WHEN":when, "@ROWS":tr, "@PARTS":options(choices), "@CLIPS":cards, "@ROBOTS":options(NAMES),
                "@STATION":STATIONERY, "@DOC":t("README.zh-CN.md","README.md"),
                "@KIT":t("KIT.zh-CN.md","KIT.md"), "@RATES":rates, "@NEITHER":neither,
                "@HF":HF, "@REV":data["revision"]}.items():
        src = src.replace(k,v)
    if re.search("@[A-Z]", src) or "{{" in src:
        raise ValueError("Unfilled template slot")
    return src


def build(verify):
    check()
    data = records()
    out = Export(verify)
    out.emit("data/field.js", "window.SHIFTS="+compact(data)+";\n")
    for table in ("decisions", "rules", "stops", "pairs", "timing", "timing_totals"):
        out.emit(f"data/field-{table}.csv", (FIELD / f"{table}.csv").read_text(encoding="utf-8"))
    for zh in (True,False):
        out.emit(("zh/" if zh else "")+"field/index.html", page(zh,data))
    print("2 pages,", len(data["examples"]), "source videos,", len(data["policies"]), "rule tables")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    build(parser.parse_args().check)
