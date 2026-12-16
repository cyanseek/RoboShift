"""Generate a shareable comparison of evaluation clocks from verified records."""
from __future__ import annotations

import argparse
import json
import re

from experiments.pointing.motion import CONTROLS
from experiments.pointing.selector import NAMES
from tools.studies import CODE, RESULTS, TEMPLATE, URL, Export, compact, rows

DATA = RESULTS / "pointing"
RULES = {"straight": ("直推", "Straight"), "left35": ("向左 35°", "Left 35°"),
         "right35": ("向右 35°", "Right 35°"), "delay100": ("等 100 ms 再推", "Wait 100 ms"),
         "short65": ("缩短行程", "Shorter stroke"), "away35": ("背离最近邻", "Turn away"),
         "clearance": ("预测避让", "Plan clearance")}
SELECT = {"latest": ("收到时就近选", "Nearest at receipt"),
          "gesture-nearest": ("手势时刻 · 就近跟踪", "Gesture · nearest"),
          "gesture-velocity": ("手势时刻 · 速度预测", "Gesture · velocity"),
          "displayed-nearest": ("显示画面 · 就近跟踪", "Display · nearest"),
          "displayed-velocity": ("显示画面 · 速度预测", "Display · velocity")}


def records():
    clocks = {}
    for r in rows(DATA/"clocks.csv"):
        key = f'{r["weight"]}/{r["clock"]}/{r["ms"]}'
        entry = clocks.setdefault(key, {})
        n, ok, gain, loss, both, neither = (int(r[k]) for k in ("n","strict","gain","loss","both","neither"))
        assert r["control"] not in entry and ok == gain+both and n == gain+loss+both+neither
        entry[r["control"]] = [n, ok, gain, loss]
    assert len(clocks)==32 and all(set(entry)==set(CONTROLS) for entry in clocks.values())
    for key,entry in clocks.items():
        for n,ok,gain,loss in entry.values():
            assert entry["straight"][1]+gain-loss==ok
    assert clocks["assignment/dispatch/850"]["delay100"]==[3024,2890,362,20]
    assert clocks["assignment/dispatch/1050"]["delay100"][1]==2420
    assert clocks["assignment/contact/200"]["delay100"]==[3024,2528,24,56]
    video = {}
    for r in rows(DATA/"video"/"summary.csv"):
        key = f'{r["cohort"]}/{r["lag_frames"]}/{r["subset"]}'
        cell = video.setdefault(key, {})
        cell[r["controller"]] = [int(r[k]) for k in ("clips","n","correct","invisible")]+[float(r["macro"])]
    for r in rows(DATA/"video"/"pairs.csv"):
        if r["baseline"]=="gesture-velocity" and r["candidate"]=="displayed-velocity":
            entry = video[f'{r["cohort"]}/{r["lag_frames"]}/{r["subset"]}']
            entry["pair"] = [int(r["gains"]),int(r["losses"]),float(r["macro_delta"])]
    assert len(video)==12 and all(set(entry)==set(NAMES)|{"pair"} for entry in video.values())
    assert video["holdout/6/all"]["pair"][:2]==[143,31]
    rep = json.loads((DATA/"replays.json").read_bytes())
    fail = [e for e in rep["examples"] if not e["results"]["clearance"]["1050"]["strict"]]
    assert len(fail)==4 and sum(len(e["cues"]) for e in fail)==6
    return dict(**rep,clocks=clocks,video=video)


BODY = """
<div class="eyebrow"><b></b> MuJoCo · {{3,024 条指令条件|3,024 command conditions}}</div>
<h1>{{多看 0.2 秒，<em>470 次成功变成失败。</em>|Watch 0.2 seconds longer.<br><em>470 passes turn into failures.</em>}}</h1>
<div class="proof">
<figure><video id="demo" controls playsinline muted loop preload="metadata" poster="@ROOTmedia/pucks-@L.jpg"
  aria-label="{{对照两种推法的回放|Two ways to push the same puck}}">
<source media="(max-width: 560px)" src="@ROOTmedia/pucks-@L-vertical.mp4" type="video/mp4">
<source src="@ROOTmedia/pucks-@L.mp4" type="video/mp4"></video>
<figcaption>{{两组仿真慢放。虚线圆是不推时白盘应在的位置。|Two selected runs in slow motion. The dotted circle shows where the white puck would have been without a push.}}</figcaption>
</figure>
<div class="summaryBox">
<p class="leadtext">{{只推黄盘。白盘相对不推时的位置偏了 25 毫米，就算失败。等 100 毫秒再推，留给白盘滑动的时间也少了。|Push the yellow puck. If either white puck drifts 25 mm from its no-push position, the attempt fails. Waiting 100 ms to push leaves less time for drift before the first check.}}</p>
<table><caption>{{达到全部条件的次数，分母 3,024|Strict passes out of 3,024}}</caption><thead><tr><th>{{推法|Motion}}</th><th>850 ms</th><th>1,050 ms</th></tr></thead>
<tbody><tr><td>{{等 100 ms 再推|Wait 100 ms}}</td><td>2,890</td><td>2,420</td></tr>
<tr><td>{{直推|Straight}}</td><td>2,548</td><td>2,404</td></tr>
<tr><td>{{预测避让|Plan clearance}}</td><td>3,024</td><td>3,018</td></tr></tbody></table>
<p class="quick"><a href="#clock">{{改判定时刻|Change the clock}} ↓</a><a href="#replay">{{看 6 次失误|See the six misses}} ↓</a>
<a href="#video">{{看 30 段视频的结果|30 video sequences}} ↓</a></p>
<p class="sources"><a href="@ROOTmedia/pucks-@L.mp4">{{横版|Landscape}}</a> · <a href="@ROOTmedia/pucks-@L-vertical.mp4">{{竖版|Portrait}}</a> ·
<a href="@CODEresults/pointing">{{数据|Records}}</a> · <a href="@CODEexperiments/pointing">{{代码|Code}}</a></p>
</div></div>
<section class="pt" id="clock">
<div class="eyebrow"><b></b> {{探索性分析 · 7 种推法|Exploratory analysis · 7 controllers}}</div>
<h2>{{从哪一刻开始计时？|When does the clock start?}}</h2>
<p class="leadtext">{{从收到指令起算 850 毫秒，晚出手比直推多通过 342 次。从推杆首次接触目标起各看 200 毫秒，晚出手反而少通过 32 次。等待也会改变碰撞时的位置。|At 850 ms from command receipt, waiting beats a straight push by 342 passes. At 200 ms after each controller first contacts the target, waiting trails by 32. Waiting also changes where the pucks meet.}}</p>
<div class="pTools" hidden id="clockTools">
<label>{{计时起点|Start}}<select id="clockMode"><option value="dispatch">{{收到指令|Command receipt}}</option><option value="contact">{{首次接触目标|First target contact}}</option></select></label>
<label>{{再过多久检查|Check after}}<select id="offset"></select></label>
<label>{{每项算一次|Count each}}<select id="weight"><option value="assignment">{{指令条件|Command condition}}</option>
<option value="history_target">{{观测历史与目标组合|History and target once}}</option></select></label>
<button class="testTime" data-time="dispatch/850">850 ms</button><button class="testTime" data-time="dispatch/1050">1,050 ms</button>
<button class="testTime" data-time="contact/200">{{接触后 200 ms|200 ms after contact}}</button></div>
<p class="clockOutcome" id="takeaway" aria-live="polite">{{晚出手比直推多通过 342 次。|Waiting passes 342 more cases than pushing straight.}}</p>
<div class="scrollboard"><table id="timeGrid"><thead><tr><th>{{推法|Motion}}</th><th>{{严格通过|Strict passes}}</th><th>{{改对|Gains}}</th><th>{{改错|Losses}}</th></tr></thead><tbody>@CROWS</tbody></table></div>
<p class="sources">{{与相同起点的直推配对。每一行只改推法。保留九组语音时序时有 3,024 条，观测历史和目标相同的只算一次则有 1,848 条。两种统计方式都复用了起始状态。|Gains and losses compare each rule with a straight push from the same start. Keeping nine timing records yields 3,024 assignments. Counting each history and target once gives 1,848. Both views reuse starting states.}}</p>
<details><summary>{{动作怎么判分？|What counts as a pass?}}</summary>
<p>{{三块圆盘可自由滑动。每次从同一状态分出一条不推的轨迹。要求推杆对黄盘累计冲量至少 0.0005 N·s，对各白盘均低于此值，黄盘向前多走至少 25 毫米，任一白盘偏移都小于 25 毫米。动作持续 850 毫秒，此后保持最后一条位置指令。接触时刻按首次达到目标冲量的 2 毫秒仿真步计算。未在动作时段内接触的算失败。|The three pucks slide freely. A twin starts from the same state with no push. The tip must impart at least 0.0005 N·s to the target and less to each neighbor. The target must advance at least 25 mm farther than its twin, and both neighbors must stay within 25 mm of theirs, strictly below the limit. The last position command is held after 850 ms. Contact starts on the first 2 ms simulation step reaching the target impulse threshold. No contact by 850 ms means failure.}}</p>
<p>{{先完成固定的目标跟踪测试，看到动作失败后，才加测推法和观察时长。避让法在 54 个角度、行程、出发时刻组合中估算与旁边圆盘的间距。未测真机。|The motion and clock comparisons followed the fixed target-tracking tests. The clearance controller estimates the space available for 54 combinations of angle, stroke and launch time. All pushes use simulation.}}</p></details>
</section>
<section class="pt" id="replay">
<div class="eyebrow"><b></b> {{5 组记录 · 轨迹回放|5 records · Trajectory replay}}</div>
<h2>{{选对目标，还会碰错吗？|Can the right target still lead to a bad push?}}</h2>
<p class="leadtext">{{避让法的 6 次晚失败来自两种物理起始状态。两种观测间隔产生四组记录，部分记录被两条指令复用。第一段是对照，其余四段覆盖全部 6 次。|The six late failures under clearance come from two physical starts. Two sampling intervals produce four histories. Some are used by two commands. The first replay is a contrast. The next four cover all six late failures.}}</p>
<div class="pTools" id="replayTools" hidden>
<label>{{轨迹|History}}<select id="history">@OPTIONS</select></label>
<label class="seek">{{从收到指令开始|Time since receipt}} <input type="range" id="step" min="0" max="1050" step="10" value="1050"></label>
<output id="ms" for="step">1,050 ms</output>
<button id="run">{{播放|Play}}</button><button class="jump" data-ms="850">850 ms</button><button class="jump" data-ms="1050">1,050 ms</button>
</div>
<div id="twins" hidden>@PANES</div>
<p class="sources" id="historyNote"></p>
<p class="sources">{{俯视图每 10 毫秒取样。虚线圆标出不推时的位置。按 850 和 1,050 毫秒两个时刻判分。|Top view sampled every 10 ms. Outlines show the undriven positions. Verdicts use 850 and 1,050 ms.}} <a href="@ROOTdata/puck-paths.json">JSON ↓</a></p>
<details><summary>{{每组记录分别偏了多少？|Inspect all five records}}</summary>
<div class="scrollboard"><table><thead><tr><th>{{轨迹|History}}</th><th>{{推法|Motion}}</th><th>850 ms</th><th>1,050 ms</th><th>{{权重|Weight}}</th></tr></thead><tbody>@HROWS</tbody></table></div></details>
</section>
<section class="pt" id="video">
<div class="eyebrow"><b></b> DAVIS 2017 · {{预先固定的测试|Frozen test}}</div>
<h2>{{用户指的是哪一帧里的目标？|Which object did the user point at?}}</h2>
<p class="leadtext">{{在 电脑上说“推这个”，指尖落下时看到的画面可能已经旧了。按画面时刻追踪，在 30 段视频的 2,858 个脚本指点中把 143 次改对，也把 31 次改错。|A user says “push this” while watching a delayed feed. Starting the velocity tracker on the displayed frame fixes 143 selections and breaks 31 across 2,858 scripted points on 30 videos.}}</p>
<div class="pTools" hidden id="vTools">
<label>{{片段|Videos}}<select id="cohort"><option value="holdout">{{全部 30 段|All 30}}</option><option value="sensitivity">{{排除三段|Exclude three}}</option></select></label>
<label>{{显示延迟|Display delay}}<select id="lag"><option value="6">250 ms</option><option value="0">0 ms</option></select></label>
<label>{{收到指令时|At receipt}}<select id="subset"><option value="all">{{所有起点|All starts}}</option><option value="visible">{{目标仍可见|Visible target}}</option>
<option value="multi">{{目标可见且有干扰项|Visible with distractors}}</option></select></label>
</div>
<p class="clockOutcome" id="vOutput" aria-live="polite">{{按片等权，速度跟踪从 90.90% 提高到 94.58%，增加 3.67 个百分点。|Averaging clips equally, velocity tracking rises from 90.90% to 94.58%, a gain of 3.67 points.}}</p>
<div class="scrollboard"><table id="videoGrid"><thead><tr><th>{{方法|Tracker}}</th><th>{{选对次数|Correct}}</th><th>{{片均|Clip mean}}</th></tr></thead><tbody>@VROWS</tbody></table></div>
<p class="sources">{{保留全部起点时，从显示画面逐帧就近跟踪的片均最高，达到 95.04%。预先选中的速度法没有拿第一。其相对手势时刻的提升分布在 12 段，1 段退步，17 段持平。|Under the primary settings, nearest updates from the displayed frame lead at 95.04%, above the preselected velocity rule. Compared with starting velocity tracking at the gesture, 12 clips improve, one declines and 17 tie.}}</p>
<details><summary>{{为什么预先选了速度跟踪？|Why preselect velocity updates?}}</summary>
<p>{{开发时，手势和显示同时发生。两种速度跟踪在 504 例中都选对 484 例，固定顺序先选手势时刻。加两道相同类型的题仍是平局。改用一对只换显示帧的题，显示时刻胜出。这一选择在保留测试前已公开。|On 504 development cases where gesture and display coincide, both velocity trackers score 484. A fixed tie order picks gesture time. Two more ordinary cases leave them tied. One pair changes only which frame was displayed, selecting display time. We published the choice before the held-out tests.}}</p>
<p>{{用 DAVIS 验证集可见框中心作匿名观测，以 24 帧每秒重放，指点由标注生成。收到指令在显示之后 18 帧，手势发生在第 6 帧或第 0 帧。目标消失的 48 个起点计为未选对。敏感性分析另排除两个已知同源片段以及一段影视素材。无真人点击，不衡量从原图找物体的能力。|We use anonymous visible box centers from DAVIS validation annotations at a controlled 24 fps. A scripted point is received 18 frames after display. The gesture occurs at frame 6 or 0. The primary score includes 48 invisible endpoints as unsuccessful. The sensitivity view omits two known shared-source videos and a film sequence. The test uses ideal detections and no human gestures.}}</p>
</details>
</section>
<section class="pt" id="limits">
<h2>{{为什么选对目标还不够？|Where does the improvement stop?}}</h2>
<p class="leadtext">{{换到 3,024 条非零显示延迟、最终回调的仿真条件，两种速度方法都 3,024 次选对，直推时都只通过 2,548 次。真正拉开差距的是怎么推、什么时候验收。|On the 3,024 simulated assignments with display delay and final callbacks, both velocity trackers choose correctly every time. With a straight stroke both pass just 2,548 times. Motion and the evaluation deadline change the outcome.}}</p>
<p>{{只用一段 Windows 普通话合成语音记录里九条可识别提示的延迟。目标、指点和推送方向由程序设定。实验没有让模型开机器人，也没有复现官方产品。三个圆盘与配送工作台是分开的场景。|Nine cue delays come from one Windows synthesized Mandarin recording. Targets, gestures and push directions are scripted. This study does not run an AI model, a real robot or an official product. The three-puck scene is separate from the delivery workbench.}}</p>
<p class="quick"><a href="https://github.com/cyanseek/RoboShift/tree/c469b68e265ab90456c280cd8906536adc2f1ed9/experiments/pointing">{{冻结协议|Frozen protocol}} ↗</a>
<a href="https://davischallenge.org/davis2017/code.html">{{视频标注来源|DAVIS annotations}} ↗</a>
<a href="@ROOTdata/pointing-clocks.csv">{{全部时钟|All clocks}} ↓</a><a href="@ROOTdata/pointing-video.csv">{{视频汇总|Video results}} ↓</a>
<a href="@CODEexperiments/pointing">{{复算|Reproduce}} ↗</a>
<a href="../watch/voice/index.html">{{Windows 语音操作|Windows voice demo}} →</a></p>
</section>
"""


def page(zh, data):
    def t(a,b):
        return a if zh else b
    lang, short = t("zh-CN","en"), t("zh","en")
    title = t("多看 0.2 秒，470 次成功变成失败 · RoboShift","470 robot pushes fail 200 ms later | RoboShift")
    desc = t("对比 7 种推法，逐帧看动作结束后发生的碰撞。另测 30 段标注视频中的脚本指点。附 MuJoCo 轨迹、代码和两套独立验算。",
             "Replay two robot pushes side by side. Compare seven controllers under two clocks and track delayed pointers on 30 annotated DAVIS videos. MuJoCo trajectories, code and independent checks.")
    url = URL+t("zh/","")+"pointing/"
    film = URL+"media/pucks-"+short
    metadata = {"@context":"https://schema.org","@type":"VideoObject","url":url,
                "name":title,"description":desc,"thumbnailUrl":film+".jpg","contentUrl":film+".mp4",
                "duration":"PT12.92S","inLanguage":lang,"uploadDate":"2026-12-16"}
    base = data["clocks"]["assignment/dispatch/850"]
    crows = ""
    for name in CONTROLS:
        n,ok,gain,loss = base[name]
        crows += (f'<tr data-name="{name}"><th scope="row">{t(*RULES[name])}</th>'
                  f'<td>{ok:,} / {n:,}</td><td>{gain}</td><td>{loss}</td></tr>\n')
    vrows = ""
    for name in NAMES:
        _,n,ok,_,rate = data["video"]["holdout/6/all"][name]
        vrows += (f'<tr data-name="{name}"><th scope="row">{t(*SELECT[name])}</th>'
                  f'<td>{ok:,} / {n:,}</td><td>{rate:.2%}</td></tr>\n')
    history,opts,panes = "","",""
    for item in data["examples"]:
        i = item["history"]
        opts += f'<option value="{i}">#{i} · {item["scene"][3]} ms</option>'
        for name,record in item["results"].items():
            pair = "".join(f'<td>{record[x]["neighbor_mm"]:.1f} mm</td>' for x in ("850","1050"))
            history += f'<tr><td>#{i}</td><td>{t(*RULES[name])}</td>{pair}<td>{len(item["cues"])}</td></tr>\n'
    for key in ("straight","delay100","clearance"):
        label = t(*RULES[key])
        panes += (f'<figure data-key="{key}"><strong>{label}</strong><canvas width="480" height="540" '
                  f'aria-label="{label}"></canvas><figcaption></figcaption></figure>\n')
    src = TEMPLATE.replace("@BODY",BODY).replace("study.js","pointing.js")
    src = src.replace("@POSTER-@L.png","pucks-@L.jpg").replace(
        "</head>",'<link rel="stylesheet" href="@ROOTpointing.css"></head>')
    src = re.sub(r"\{\{([^{}|]+)\|([^{}]+)\}\}", lambda m:t(*m.groups()),src)
    for k,v in {"@META":compact(metadata),"@TITLE":title,"@DESC":desc,"@BASE":URL,"@URL":url,"@LANG":lang,
                "@ROOT":t("../../","../"),"@CODE":CODE,"@OTHER":t("../../","../zh/")+"pointing/index.html",
                "@NAME":"pointing","@L":short,"@NEXTLABEL":t("计算签收成本","Cost of verification"),
                "@NEXT":"budget","@CROWS":crows,"@OPTIONS":opts,"@PANES":panes,"@VROWS":vrows,"@HROWS":history}.items():
        src = src.replace(k,v)
    if re.search("@[A-Z]",src) or "{{" in src:
        raise ValueError("Unfilled template slot")
    return src


def build(check):
    data = records()
    out = Export(check)
    out.emit("data/pointing.js","window.PUCKS="+compact(data)+";\n")
    out.emit("data/puck-paths.json",(DATA/"replays.json").read_text(encoding="utf8"))
    out.emit("data/pointing-clocks.csv",(DATA/"clocks.csv").read_text(encoding="utf8"))
    out.emit("data/pointing-video.csv",(DATA/"video"/"summary.csv").read_text(encoding="utf8"))
    for zh in (True,False):
        out.emit(("zh/" if zh else "")+"pointing/index.html",page(zh,data))
    print(len(data["examples"]),"histories,",len(data["clocks"]),"clocks,",len(data["video"]),"video views")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    build(parser.parse_args().check)
