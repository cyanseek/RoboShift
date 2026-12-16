"""Render both homepages from the same complete structure."""
from pathlib import Path
import html, re
import json

OUT = Path(__file__).resolve().parents[1]/"docs"
TEMPLATE = """<!doctype html>
<html lang="@LANG">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="theme-color" content="#f7f8f5">
<title>@TITLE</title>
<meta name="description" content="@DESC">
<link rel="canonical" href="@URL"><meta property="og:url" content="@URL">
<meta property="og:type" content="website"><meta property="og:title" content="@TITLE">
<meta property="og:description" content="@DESC"><meta property="og:image" content="https://cyanseek.github.io/RoboShift/media/roboshift-@L.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="alternate" hreflang="zh-CN" href="https://cyanseek.github.io/RoboShift/zh/"><link rel="alternate" hreflang="en" href="https://cyanseek.github.io/RoboShift/">
<link rel="icon" href="@ROOTmark.svg"><link rel="stylesheet" href="@ROOTstyle.css">
<script type="application/ld+json">@META</script>
<script defer src="@ROOTdata/replay.js"></script><script defer src="@ROOTsite.js"></script>
</head>
<body>
<a class="skip" href="#main">{{跳到主要内容|Skip to content}}</a>
<header><nav class="wrap"><a class="logo" href="#main"><img src="@ROOTmark.svg" width="35" height="35" alt="">RoboShift</a>
<div class="links"><a href="camera/index.html">{{48 班实测|48 shifts}}</a><a href="pairs/index.html">{{配对测评|Matched pairs}}</a><a href="#operator">{{换个助手|Try a model}}</a><a href="#evidence">{{数据|Data}}</a><a href="@ROOTRoboShift.pdf">{{论文|Paper}}</a></div>
<a class="language" href="{{../index.html|zh/index.html}}" lang="{{en|zh-CN}}">{{English|中文}}</a>
<a class="small-button" href="#start">{{开始使用|Get started}} <span>↗</span></a></nav></header>
<main id="main">
<section class="hero wrap">
  <div class="intro">
    <div class="eyebrow"><b></b> {{电脑操作 × 机器人操作|Computer use × Robot use}}</div>
    <h1>{{回执到了。<br><em>货呢？</em>|It says sent.<br><em>Did it arrive?</em>}}</h1>
    <p>{{把一班工作交给 AI。它要看工单、指挥机械臂和配送车，还得查清现场发生了什么，才能签收。|Put one assistant in charge of a work queue, a robot arm and a courier. Can it verify each delivery before signing off?}}</p>
    <div class="buttons"><a href="#operator" class="primary">{{看模型怎么做|Compare agents}} <span>↓</span></a><a href="@ROOTdownloads/RoboShift-lab.zip" download class="secondary">{{下载工作台|Download lab}} <span>↘</span></a></div>
    <div class="fresh"><a href="field/index.html">{{签了两单，发了三件 · 12 秒|Two orders, three parcels · 12 s}} →</a><a href="camera/index.html">{{看 GPT 的 48 班记录|48 shifts with GPT}} →</a><a href="pairs/index.html">{{换位置，Qwen 改动作吗？|Test Qwen on matched pairs}} →</a><a href="budget/index.html">{{少跑六趟怎么送？|Six fewer return trips}} →</a><a href="pointing/index.html">{{再看 0.2 秒，470 次翻盘|470 passes fail 200 ms later}} →</a></div>
    <small><a href="https://github.com/cyanseek/RoboShift">GitHub ↗</a> &nbsp; · &nbsp; {{MuJoCo 仿真 · 本地运行 · 无需 API 密钥|MuJoCo simulation · Runs locally · No API key}}</small>
  </div>
  <div class="lead">
    <div class="film"><video playsinline muted loop controls preload="metadata" poster="@ROOTmedia/roboshift-@L.png" src="@ROOTmedia/roboshift-@L.mp4" aria-label="{{改送东站后核验收货|Rerouting a delivery and checking its arrival}}" id="heroFilm" data-auto><track kind="captions" src="@ROOTmedia/roboshift-@L.vtt" srclang="@LANG" label="{{中文|English}}"></video></div>
    <div class="caption"><span><strong>01</strong> {{途中改派、回执超时、补推到位|Reroute, recover a receipt, finish the delivery}}</span><span>0:22</span></div>
    <div class="chapters"><button data-jump="0">{{抓取|Pick}}</button><button data-jump="7.25">{{改派|Reroute}}</button><button data-jump="10.8">{{查账|Check ledger}}</button><button data-jump="14">{{补推|Advance}}</button><button data-jump="20">{{签收|Sign off}}</button><a href="watch/shift/index.html">{{分段分享|Share clip}} ↗</a></div>
  </div>
</section>
<div class="strip"><div class="wrap facts">
<div><strong>22</strong><span>{{种班次，含改派、撤单、绕行|shift scenarios with edits and detours}}</span></div>
<div><strong>528</strong><span>{{次完整仿真，逐步记录|logged simulation runs}}</span></div>
<div><strong>12,744</strong><span>{{条可复核的指令|actions available for audit}}</span></div></div></div>
<section class="wrap block" id="receipt">
  <div class="secno">01 <i></i> {{对照实验|Camera test}}</div>
  <h2>{{同一条回执，两种做法|Same receipt, opposite actions}}</h2>
  <p class="deck">{{两次独立运行拿到相同的四张工单。第一单都显示已经发出。左边的货到了，右边还差一格。多推一次，货就会越过收货区。|Two separate runs get the same four orders. The first receipt records a release in both. On the left the parcel arrived. On the right it stopped short. One extra push would send a delivered parcel past its bay.}}</p>
  <div class="tabs" id="orders" aria-label="{{选工单|Select order}}">@ORDERS</div>
  <div class="pairs" id="pair" aria-live="polite">@PAIRS</div>
  <p class="legend">{{灰色为起点，沙色是等待区，绿色是收货区。上图为相机原图。两次 GPT‑6.3 Astra 会话各查看 6 张图，分别完成 4 单。|Gray marks the start, tan the lane and mint the receiving bay. These are original camera frames. Two GPT‑6.3 Astra sessions each viewed six frames and completed four orders.}}</p>
  <div class="cinema">
    <div>
      <div class="secno">02 <i></i> {{相机盲测|Independent sessions}}</div>
      <h3>{{第三单，换另一边补推。|On order three the roles reverse.}}</h3>
      <p>{{前五步两边看到的信息完全相同。改变输送带摩擦后，A 需要补推第 2、3 单，B 需要补推第 1、4 单。两边都在复查后才签收。|The first five steps are identical. With different belt friction, A advances orders 2 and 3. B advances 1 and 4. Both inspect again before signing.}}</p>
      <a href="watch/camera/index.html">{{分段回放|Play by chapter}} ↗</a> &nbsp; <a href="@ROOTmedia/twins-@L-vertical.mp4">{{看竖屏短片|Watch in portrait}} ↗</a>
    </div>
    <div class="film"><video controls playsinline muted loop data-auto src="@ROOTmedia/twins-@L.mp4" poster="@ROOTmedia/twins-@L.png" preload="metadata" aria-label="{{两班并排回放|Side-by-side replay}}"><track kind="captions" src="@ROOTmedia/twins-@L.vtt" srclang="@LANG" label="{{中文|English}}"></video></div>
  </div>
  <p class="studycta"><a href="camera/index.html">{{每班限看 4 次，16 班都送到，只有 1 班留下了完整证据。查看 48 班原图|Four views per shift. All 16 completed, only one fully documented. Inspect 48 shifts}} →</a></p>
  <details><summary>{{助手看到了哪些信息？|What could each assistant see?}}</summary>
    <p>{{助手用工具读取软件工单、机械臂相机提取的格位和配送车传感器。收货台只有主动检查才返回 PNG，不给助手位置标签。独立会话按约定不读取评分器，结束后再验收。两个样例展示操作过程，不能推算总体成功率。|The agents read orders, RGB-derived arm slots and courier telemetry. Each receiver inspection returned a PNG without a location label. Separate cooperative sessions followed the same instructions and received no live grade. These demonstrations cannot estimate a population success rate.}}</p>
    <p>{{两段短片使用动作记录重演并加速。机械臂、车、收货台分场景仿真，通过软件交接。车借走套件，在分站送出一件样品，然后归还套件。|The films condense recorded actions. The arm, courier and receiver use separate simulations linked in software. The courier borrows a kit, sends a sample at the branch and returns the kit.}}</p>
  </details>
</section>
<section class="lab" id="operator"><div class="wrap block">
  <div class="secno">03 <i></i> {{接班实验|Takeover lab}}</div>
  <h2>{{同样是暂停，退货还得往前送。|A hold changes the job.}}</h2>
  <p class="deck">{{借出的工具暂停放行时要留在原位，退回的商品却仍要入格保管。试着切换任务和助手。结果来自已完成的运行，不会向模型发送请求。|A loan on hold must stay where it is. A return on hold still has to reach secure storage. Switch tasks or agents to inspect the recorded decisions. No live model calls.}}</p>
  <div class="presets" aria-label="{{快捷回放|Example runs}}">
    <button data-run="loan-1-011.1.manual-rgb">{{一直看，再看一次|Stuck in a loop}}</button>
    <button data-run="loan-0-000.3.once-rgb">{{到货了还在推|Pushing past the bay}}</button>
    <button data-run="loan-1-011.0.refresh-both">{{借出，原地暂停|Hold a loan in place}}</button>
    <button data-run="return-1-011.0.refresh-both">{{退货，入格暂存|Secure a return}}</button>
  </div>
  <div class="work">
    <div class="settings">
      <label>{{业务|Workflow}}<select id="workflow"><option value="loan">{{借出工具|Tool loan}}</option><option value="return">{{收回退货|Product return}}</option></select></label>
      <label>{{接班时的位置|Initial position}}<select id="surface"><option value="1">{{等待区 · 红色|Lane · red}}</option><option value="0">{{已入格 · 红色|Bay · red}}</option><option value="2">{{等待区 · 蓝色|Lane · blue}}</option><option value="3">{{已入格 · 蓝色|Bay · blue}}</option><option value="5">{{等待区 · 绿色|Lane · green}}</option><option value="4">{{已入格 · 绿色|Bay · green}}</option><option value="6">{{等待区 · 橙色|Lane · amber}}</option><option value="7">{{已入格 · 橙色|Bay · amber}}</option></select></label>
      <label>{{接班时的许可|Initial approval}}<select id="approval"><option value="0">{{准许|Clear}}</option><option value="1">{{暂停|Hold}}</option></select></label>
      <label class="switch"><input type="checkbox" id="missed" checked>{{首次推进未通电|First advance has no power}}</label>
      <label class="switch"><input type="checkbox" id="flip" checked>{{首次推进后许可反转|Flip approval after first advance}}</label>
      <hr>
      <label>{{选择助手|Operator}}<select id="model"><option value="1">Qwen2.5-VL-7B</option><option value="2">Qwen2.5-VL-3B</option><option value="3">Qwen3-VL-2B</option><option value="0">{{规则程序|Rule controller}}</option></select></label>
      <label>{{操作方式|Interface}}<select id="policy"></select></label>
      <a class="share" id="caseLink" href="#operator">{{复制这一次的链接|Copy this run’s link}} ↗</a>
    </div>
    <div class="runlog" id="run" aria-live="polite"></div>
  </div>
  <p class="legend">{{这里可回放 128 种组合下的全部 4,992 条记录。四种颜色各对应一对摩擦设置。每次最多 9 个操作，先读到许可和位置再行动才算证据齐全。|All 4,992 records are available across 128 combinations. Each color corresponds to one pair of friction settings. Each run gets nine commands. A witnessed decision needs both current readings.}}</p>
  <p class="studycta"><a href="pairs/index.html">{{只换位置，7B 看原图时在 64 对中没换过一次动作。并排看图和选择|64 pairs called for a change of action. The 7B model on RGB never switched. See the pairs}} →</a></p>
  <noscript>{{启用 JavaScript 可切换模型。视频、表格和原始记录可直接打开。|Enable JavaScript to switch models. Videos, tables and raw records remain accessible.}}</noscript>
</div></section>
<section id="evidence" class="block wrap">
  <div class="secno">04 <i></i> {{实验结果|Evidence}}</div>
  <h2>{{系统都签完了，仍有 5 班没送到。|All signed. Five shifts fell short.}}</h2>
  <p class="deck">{{在 22 个标准班次里，只查软件的程序都能签完，17 班真正办妥。加上现场检查和按需补推，22 班都完成了。|Across 22 scenarios, the software-only controller got every signature. It completed 17 shifts. A controller that inspected the receiver and advanced stuck items completed all 22.}}</p>
  <div class="tablebox"><table><caption>{{布局 0 · 规则程序 · 每班上限 40 步|Layout 0 · Handwritten policies · 40 commands per shift}}</caption>
  <thead><tr><th>{{策略|Policy}}</th><th>{{签单齐全|Signed}}</th><th>{{工作完成|Completed}}</th><th>{{证据齐全|Witnessed}}</th><th>{{总步数|Actions}}</th></tr></thead>
  <tbody>@WORK</tbody></table></div>
  <p class="legend">{{每列以班次为单位，末列为总操作数。签单只核对当前版本和数量。完成还要检查实物、签收关联、库存、停车与碰撞等。证据要求注明检查顺序，不能保证遵守了每条操作建议。|Each of the first three scores counts shifts. Signatures cover order IDs and revisions. Completion adds delivery, matching, stock, parking and collision checks. Witnessing requires evidence in sequence. It does not certify every instruction.}}</p>
  <div class="cost">
  <div><h3>{{两套程序，同分，同成本。<br>改一条规则呢？|Same score. Same cost.<br>Change one rule.}}</h3>
  <p>{{在 128 种交接条件下，两套程序都用 516 步全部办妥。现在，第二次推进后许可也可能反转。两套程序都花了 1,032 步，结果却差了 16 单。|Two programs solve all 128 cases in 516 commands. Now let approval change after the second move as well. Both spend 1,032 commands on the expanded grid. Their results differ by 16 jobs.}}</p>
  <p>{{退货要先保管，再决定能不能退款。把查许可移到最后一次移动之后，就能避免这 16 次错误。借出时还需要多查 8 次，才能全部做对。|A return must reach storage even during a hold. Check approval after the last move to avoid all 16 errors. Eight more approval checks on loans cover the remaining cases.}}</p>
  <a href="@ROOTdata/inspection.json">{{下载两套程序的决策树|Download both decision trees}} ↗</a></div>
  <div class="tallies">
    <div><small>{{退货，先查许可|Returns · read early}}</small><strong>236 <i>/ 256</i></strong><span>{{20 次许可判断错误|20 wrong decisions}}</span></div>
    <div><small>{{退货，最后查许可|Returns · read last}}</small><strong>252 <i>/ 256</i></strong><span>{{多做对 16 单，操作次数相同|16 more correct at the same cost}}</span></div>
  </div></div>
  <h3>{{助手什么时候越帮越忙？|When does a guardrail backfire?}}</h3>
  <p>{{使用同一提示词和命令语法，去掉同一状态下的重复读取。7B 用标定读数多完成 4 单。2B 看原图时从反复查看变为反复推进，96 次对已离开等待区的物品发出推进指令。|With the same prompt and command grammar, suppressing repeat reads helped the 7B model complete four more jobs with calibrated readings. With raw images the 2B model switched from repeated reads to repeated advances, issuing an advance outside the lane in 96 cases.}}</p>
  <div class="tablebox"><table><caption>{{接班实验 · 每行 128 个设计组合 · 探索性对照|Takeover · 128 designed combinations per row · Exploratory comparison}}</caption>
  <thead><tr><th>{{模型及输入|Model and input}}</th><th>{{读取规则|Read rule}}</th><th>{{办妥|Completed}}</th><th>{{误推进¹|Unsafe¹}}</th><th>{{步数耗尽|Budget hit}}</th></tr></thead>
  <tbody>@MASKS</tbody></table></div>
  <p class="legend">{{¹ 对不在等待区的物品发出推进指令的组合数。两项复查表示在下一次业务动作前须获得当前许可和位置。模型用贪心解码，本次未微调模型。所有统计都是指定组合的计数。|¹ Cases with an advance command outside the lane. Requiring both reads means refreshing approval and position before each business action. Greedy decoding with frozen weights. Counts apply to these designed combinations.}}</p>
  <h3>{{一班能查 4 次，助手怎么用？|Four camera checks. Where do they go?}}</h3>
  <p>{{在 16 个四单班次中，Qwen2.5-VL-7B 签完了每个班次，却多发了 32 件。Qwen3-4B 共用了 64 次相机检查，两者都没有完整办完一班。独立的 GPT‑6.3 Astra 会话一次编写的程序办完 16 班，只有 1 班证据齐全。|On 16 four-order shifts, Qwen2.5-VL-7B signed every order but sent 32 duplicates. Qwen3-4B used 64 views. Neither completed an entire shift. A separate program written in one GPT‑6.3 Astra session completed all 16 shifts, with full evidence on one.}}</p>
  <p class="legend">{{两个开源模型按受限菜单逐步选命令。程序直接操作仿真器。三者看到标定读数。生成程序和逐步决策是不同的测试，不能据此给模型排名。|The two open models chose commands from a constrained menu at each step. The synthesized program controlled the shift directly. All used calibrated readings. Program synthesis and turn-by-turn control are separate tests.}}</p>
  <div class="download"><a href="@ROOTRoboShift.pdf">{{读研究报告|Research paper}} <small>PDF ↗</small></a>
    <a href="@ROOTdata/traces.jsonl.gz" download>{{528 条仿真轨迹|528 shift traces}} <small>JSONL.GZ ↓</small></a>
    <a href="@ROOTdata/handoff-summary.csv">{{交班成绩|Takeover scores}} <small>CSV ↓</small></a>
    <a href="@ROOTdata/handoff-rollouts.csv">{{交班动作|Takeover runs}} <small>CSV ↓</small></a>
    <a href="field/index.html#timing">{{同样查 24 次，为什么能多做完 14 班？|24 log reads. Why did 14 more shifts pass?}} <small>{{查账时机|Query timing}} ↗</small></a>
    <a href="pointing/index.html">{{推对了，为什么还会失败？|When a push fails late}} <small>{{13 秒回放|13 s replay}} ↗</small></a>
    <a href="budget/index.html">{{五种配送方案|Five dispatch rules}} <small>{{算一算|Calculator}} ↗</small></a>
    <a href="@ROOTdata/budget.json">{{相机检查上界|Inspection limits}} <small>JSON ↓</small></a>
    <a href="@ROOTdata/inspection.json">{{交班最少操作与策略|Minimum-cost takeover trees}} <small>JSON ↓</small></a>
    <a href="@ROOTdata/crew-summary.csv">{{整班操作成绩|Full-shift scores}} <small>CSV ↓</small></a>
    <a href="@ROOTdata/crew-runs.csv">{{288 条整班记录|288 shift runs}} <small>CSV ↓</small></a>
    <a href="camera/index.html">{{GPT 的 48 班|48 shifts with GPT}} <small>{{原图|Frames}} ↗</small></a>
    <a href="pairs/index.html">{{5,880 次选择|5,880 decisions}} <small>{{配对|Pairs}} ↗</small></a>
    <a href="@ROOTdata/isolated-summary.csv">{{整班菜单对照|Shift menu controls}} <small>CSV ↓</small></a>
    <a href="@ROOTdata/border_summary.csv">{{物品越界测试|Boundary cases}} <small>CSV ↓</small></a>
    <a href="@ROOTdata/rmf.json">{{Open-RMF 样例|Open-RMF snapshot}} <small>JSON ↓</small></a>
  </div>
  <details><summary>{{其余数据与校验文件|More data and checksums}}</summary>
    <div class="minilinks">@DATA</div>
  </details>
</section>
<section class="get" id="start"><div class="wrap block">
  <div class="secno">05 <i></i> {{本地工作台|Run locally}}</div>
  <h2>{{让你的助手来接班。|Put your agent on shift.}}</h2>
  <p class="deck">{{在相机上点选套件，说“把这个送到西站”，也可以手动修改工单或接管自动执行。MCP 客户端可以选择只接收相机原图。|Select a kit on the camera and say “send this to West”. Edit the job or take over from the controller. MCP clients can request raw receiver images.}}</p>
  <div class="install"><div><a class="primary" href="@ROOTdownloads/RoboShift-lab.zip" download>{{下载工作台源码包|Download lab source}} <span>↓</span></a>
  <p>{{解压后，在 Windows 上双击 RoboShift.cmd。也可以在项目目录执行右侧命令。初次安装依赖需要网络。语音为可选项，浏览器可能使用在线识别。|Extract first. On Windows, run RoboShift.cmd. Or run the commands from the project directory. Initial dependency installation needs a network. Optional browser voice input may use online recognition.}}</p></div>
  <div class="terminal"><div>Python 3.10–3.13 <button id="copy">{{复制|Copy}}</button></div><pre id="commands">python -m pip install -r requirements.txt
python -m roboshift desk --open --lang @L</pre></div></div>
  <div class="cinema voice">
    <div>
      <h3>{{“把这个送到西站。”|“Send this to West.”}}</h3>
      <p>{{播放两遍同一句合成普通话。指绿色，系统发现已经发往西站。指蓝色，工作台打开第 1 单，确认后才改派。片中录的是 Windows 本机识别，视频静音配字幕。|The same synthetic Mandarin command plays twice. Green already goes west. Select blue and the desk offers to change order 1. This captioned capture shows the local Windows recognizer.}}</p>
      <pre>RoboShift.cmd --windows-voice --lang zh</pre>
      <a href="watch/voice/index.html">{{分段回放|Play by chapter}} ↗</a> &nbsp; <a href="https://github.com/cyanseek/RoboShift/tree/main/integrations/windows_voice">{{启用本地语音|Set up local voice}} ↗</a>
    </div>
    <div class="film"><video controls playsinline muted loop data-auto src="@ROOTmedia/voice-@L.mp4" poster="@ROOTmedia/voice-@L.png" preload="metadata" aria-label="{{本地语音原速录屏|Local voice screen recording}}"><track kind="captions" src="@ROOTmedia/voice-@L.vtt" srclang="@LANG" label="{{中文|English}}"></video></div>
  </div>
  <details><summary>{{用 MCP 接入自己的 AI|Connect an MCP client}}</summary>
    <p>{{在项目目录以 stdio 启动下列命令。每次启动是一班。先调用 shift_observe，然后用当前版本号调用 shift_act。|Start this stdio command in the project directory for one shift. Call shift_observe and pass the returned revision to shift_act.}}</p>
    <pre>python -m roboshift mcp --raw</pre></details>
  <details><summary>{{用自己的程序测试 128 个接班场景|Test your controller on 128 takeovers}}</summary>
    <p>{{下面的示例走标准输入输出，每次接班都重新开始。替换双横线后的程序，即可测自己的策略。只运行可信软件。|Run the example over standard input and output. Each takeover starts in a fresh process. Substitute your own trusted command after the double dash.}}</p>
    <pre>python integrations/agent/evaluate.py --out test.jsonl -- python integrations/agent/example.py</pre>
    <p><a href="https://github.com/cyanseek/RoboShift/tree/main/integrations/agent">JSON Lines {{接入说明|guide}} ↗</a></p></details>
  <p class="footnote">{{这是独立研究项目。工作台采用类似 Skydive 的指点和语音交互，使用本项目的指令与仿真器。没有连接真实机器人。|Independent research software. The workbench uses Skydive-style pointing and voice with its own commands and simulator. No physical robot is connected.}}</p>
</div></section>
</main>
<footer class="wrap"><b>RoboShift</b><a href="https://github.com/cyanseek/RoboShift">GitHub ↗</a><a href="@ROOTllms.txt">{{助手入口|Agent guide}}</a><a href="@ROOTdata/checksums.json">SHA-256</a><a href="#main">↑ {{回到开头|Back to top}}</a></footer>
</body></html>"""

def render(lang):
    import csv
    zh = lang=="zh"
    def t(c,e):
        return c if zh else e
    root = "../" if zh else ""
    title = t("RoboShift · 工单与机器人配送联合评测","RoboShift | Robot delivery benchmark for computer use and robot use agents")
    desc = t("开源 AI 智能体评测。让同一助手在一班内处理电脑工单、操作机械臂、调度移动机器人配送，再用收货台相机核验送达。可看 GPT 与 Qwen 的记录，下载 MuJoCo 仿真工作台。","Test one AI agent on desktop work orders and simulated robot delivery in the same shift. Verify completion from a receiving camera and a SQLite ledger. Run the open-source MuJoCo benchmark locally.")
    source = re.sub(r"\{\{([^{}|]+)\|([^{}]+)\}\}",lambda m:t(*m.groups()),TEMPLATE)
    pairs = ""
    for side,group,copy in [("A","north",t("已入格，签收","In bay · Sign")),("B","south",t("差一格，补推后复查","In lane · Advance and recheck"))]:
        pairs += f'<article><b>{side} · {copy}</b><img src="{root}data/{group}/frame-06.png" alt="{copy}" width="640" height="256"></article>'
    orders = "".join(f'<button data-order="{i}" aria-pressed="{str(not i).lower()}">W{i+1} <i style="background:{color}"></i></button>' for i,color in enumerate(["#e53b33","#2269e1","#14a36f","#e9bd36"]))
    work = json.loads((OUT.parent/"results"/"work"/"summary.json").read_text(encoding="utf8"))
    rows = ""
    names = [("snapshot","原计划，超时重试","Keep plan, retry"),("refresh","读变更，超时重试","Update plan, retry"),
             ("software","只查软件","Software only"),("push-all","每单补推","Advance every parcel"),
             ("always","每次操作前后都查账","Check before and after"),
             ("reconcile","超时查账，现场核实","Read on timeout, inspect")]
    for k,c,e in names:
        rows += "<tr><td>"+t(c,e)+"</td>"+"".join(f"<td>{work[k][field]}</td>" for field in ("desk","passed","verified","actions"))+"</tr>"
    masks = ""
    summary = list(csv.DictReader((OUT/"data"/"handoff-summary.csv").open(encoding="utf8")))
    for label,model,view in [(t("7B · 标定读数","7B · Gauge"),"Qwen2.5-VL-7B-Instruct","gauge"),(t("2B · 原图","2B · RGB"),"Qwen3-VL-2B-Instruct","rgb")]:
        for prefix,c,e in (("grammar","命令语法","Grammar"),("once","去掉重复读","No rereads"),("both","两项复查","Require both")):
            r = next(v for v in summary if v["model"]==model and v["policy"]==prefix+"-"+view)
            masks += f"<tr><td>{label}</td><td>{t(c,e)}</td>"+"".join(f"<td>{r[key]}</td>" for key in ("passed","advanced-outside-lane","out-of-actions"))+"</tr>"
    links = " ".join(f'<a href="{root}data/{name}">{name}</a>' for name in ("work.csv","transfer.csv","independent.csv","station.csv","common.csv","vision.csv","checksums.json"))
    address = "https://cyanseek.github.io/RoboShift/" + ("zh/" if zh else "")
    meta = {"url":address,"inLanguage":t("zh-CN","en"),"codeRepository":"https://github.com/cyanseek/RoboShift","@context":"https://schema.org","@type":"SoftwareSourceCode","name":"RoboShift","description":desc,
            "programmingLanguage":"Python","runtimePlatform":"Python 3.10–3.13","license":"https://opensource.org/license/mit"}
    for placeholder,value in {"@URL":address,"@TITLE":title,"@DESC":desc,"@PAIRS":pairs,"@ORDERS":orders,"@WORK":rows,"@MASKS":masks,"@DATA":links,"@META":json.dumps(meta,ensure_ascii=False),"@LANG":t("zh-CN","en"),"@ROOT":root,"@L":lang}.items():
        source = source.replace(placeholder,value)
    assert "{{" not in source and not re.search("@[A-Z]",source)
    (OUT/("zh" if zh else "")/"index.html").write_text(source,encoding="utf8")


if __name__ == "__main__":
    render("en")
    render("zh")
