"""Build the six watch pages with Python 3.10+ and the published media."""

import argparse
import json
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
SITE = "https://cyanseek.github.io/RoboShift/"
REPO = "https://github.com/cyanseek/RoboShift"
RECORDS = REPO + "/blob/main/results/operators/"
PUBLISHED = "2026-12-16"


def films(zh):
    """Chapter numbers refer to the numbered cues in the published WebVTT."""
    def t(cn, en):
        return cn if zh else en

    voice = REPO + "/blob/main/integrations/windows_voice/"
    return {
        "shift": {
            "file": "roboshift", "duration": 22, "width": 1920,
            "label": t("MuJoCo 仿真回放", "MuJoCo replay"),
            "title": t("回执到了，", "It says sent."),
            "accent": t("货呢？", "Did it arrive?"),
            "description": t(
                "配送车中途改送东站。发件确认超时后，助手查到回执 R1，收货台相机却拍到样品还差一格。",
                "The courier changes course. East times out after sending the sample. The ledger shows receipt R1, but the camera shows the sample one bay short."),
            "chapters": [
                (1, t("机械臂把套件放上托盘", "Load the yellow kit")),
                (5, t("从西站改送东站", "Reroute from West to East")),
                (7, t("先查发件台账，再看相机", "Check the ledger and camera")),
                (9, t("补送一格，复查收货台", "Advance one bay and recheck")),
                (11, t("归还套件，签收 W1", "Return the kit and sign W1")),
            ],
            "cta": (t("比较不同策略的结果", "Compare shift policies"), "#evidence"),
            "note": t(
                "短片加速回放了这一班的第一张工单 W1。机械臂、配送车和收货台分别在 MuJoCo 中仿真，通过软件交接。原记录包含两张工单和 24 条指令。",
                "This condensed replay follows W1, the first of two orders. Software links separate MuJoCo simulations of the arm, courier and receiver. The full shift took 24 commands."),
            "sources": [(t("完整操作记录", "Full shift log"), RECORDS + "desk-a/shift-03.json")],
        },
        "camera": {
            "file": "twins", "duration": 17.28, "width": 1920,
            "label": t("收货相机对照", "Camera comparison"),
            "title": t("回执号相同，", "Same receipt."),
            "accent": t("哪边要补送？", "Which belt moves?"),
            "description": t(
                "两个助手分别处理相同的四张工单。第一单，A 已送达，B 还差一格。第三单，轮到 A 补送。",
                "Two agents handle the same four orders in separate runs. On the first order, B needs one more push. On the third, A does."),
            "chapters": [
                (1, t("对照第一单的相机画面", "Compare the first camera views")),
                (2, t("A 签收，B 补送后复查", "A signs while B advances")),
                (5, t("第三单都查到回执 R3", "Both find receipt R3")),
                (7, t("B 签收，A 补送后复查", "B signs while A advances")),
                (10, t("核对两次运行的八张工单", "Review all eight deliveries")),
            ],
            "cta": (t("逐单对照相机原图", "Compare the camera frames"), "#receipt"),
            "note": t(
                "两次独立的 GPT‑6.3 Astra 会话各看了 6 张收货台原图。分屏按工单和决策点对齐，加速回放 MuJoCo 仿真。两次运行的传送带摩擦不同。",
                "Each of two independent GPT‑6.3 Astra sessions requested six receiver images. The split screen aligns decisions across two condensed MuJoCo replays with different belt friction."),
            "sources": [
                (t("A 的操作记录", "Run A log"), RECORDS + "north/shift.json"),
                (t("B 的操作记录", "Run B log"), RECORDS + "south/shift.json"),
            ],
        },
        "voice": {
            "file": "voice", "duration": 17.76, "width": 1728,
            "label": t("Windows 本地语音", "Windows voice input"),
            "title": t("把这个送到西站。", "Send this to West."),
            "accent": t("“这个”是哪单？", "Which order?"),
            "description": t(
                "先点绿色套件，再点蓝色套件。Windows 在本机两次识别同一句合成普通话。绿色本来就去西站，只有蓝色需要改派。录屏为静音字幕版。",
                "Windows recognizes the same synthetic Mandarin command locally twice. Green is already going west. Only blue needs a change. Silent screen recording with English captions."),
            "chapters": [
                (1, t("选绿色套件，输入语音", "Select green and play the sample")),
                (3, t("第 2 单已去西站，保持原样", "Order 2 already goes west")),
                (4, t("选蓝色套件，重放同一句话", "Select blue and repeat the phrase")),
                (6, t("核对第 1 单，确认改派", "Review and reroute order 1")),
            ],
            "cta": (t("在本机试用工作台", "Try the local workbench"), "#start"),
            "note": t(
                "录屏使用 Windows 本地识别器和内置合成示例。指针选定工单，识别结果先进入草稿，确认后才改目的地。用示例复现时无需麦克风。",
                "The pointer selects the order. The Windows recognizer fills a draft. Only confirmation changes the destination. You can repeat this with the built-in sample and no microphone."),
            "sources": [(t("本地语音设置", "Windows voice setup"), voice + t("README.zh-CN.md", "README.md"))],
        },
    }


def cues(path):
    """Read the numbered, plain-text cues used in these recordings."""
    def timestamp(value):
        h, m, s = value.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    header, *blocks = path.read_text(encoding="utf-8-sig").strip().split("\n\n")
    if header != "WEBVTT":
        raise ValueError(f"Invalid WebVTT header in {path}")
    for block in blocks:
        number, times, *lines = block.splitlines()
        start, end = map(timestamp, times.split(" --> "))
        yield int(number), (start, end, "\n".join(lines))


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


STYLE = """
.screen{display:grid;grid-template-columns:minmax(0,1.82fr) minmax(330px,1fr);
 grid-template-areas:"video title" "video story";grid-template-rows:auto 1fr;
 column-gap:4%;padding-block:clamp(32px,4vw,60px)}
.heading{grid-area:title}.story{grid-area:story}.player{grid-area:video;min-width:0}
h1,:lang(zh-CN) h1{font-size:clamp(34px,3.25vw,47px);letter-spacing:-.046em;line-height:1.08;margin:14px 0}
:lang(zh-CN) h1{line-height:1.2}
h1 em,:lang(en) h1 em{display:block;margin:0}
.story p,.notes p{color:var(--muted);line-height:1.6}
.times{display:grid;gap:2px;margin-block:18px}
.jump{display:flex;align-items:center;gap:12px;color:var(--ink);font-size:15px;
 font-weight:600;line-height:1.35;min-height:41px;padding:8px 12px;border-radius:8px}
.jump:hover,.jump[aria-current]{background:#e0f4eb;color:#075e48;text-decoration:none}
.jump[aria-current]{box-shadow:inset 3px 0 var(--green)}
.jump time{font:600 14px ui-monospace,Consolas,monospace;color:var(--green);flex:none}
.player figure{margin:0}.subtitle{display:none}.player figcaption,.options,.refs{display:flex;gap:7px 18px;
 align-items:center;flex-wrap:wrap;font-size:14px}
.player figcaption{margin:12px 0;justify-content:space-between}
.options button{color:var(--green);font-weight:650;line-height:2;font-variant-numeric:tabular-nums}
.options button:hover{text-decoration:underline}.options [readonly]{width:100%;cursor:text}
.player details{margin-top:0;padding:11px 0;border-bottom:1px solid var(--line)}
.player summary{font-size:15px}.player details[open] summary{margin-bottom:12px}
.player .jump{font-weight:450}
.more{border-block:1px solid var(--line);display:grid;grid-template-columns:1fr 1fr;gap:6%;
 padding-block:clamp(24px,3vw,42px)}
.more h2,:lang(zh-CN) .more h2{font-size:23px;margin:0 0 14px;letter-spacing:-.03em}
.refs{margin-top:16px}.next{display:flex;align-items:center;gap:15px;margin-top:13px;
 color:var(--ink);line-height:1.32}
.next img{width:110px;height:auto;aspect-ratio:16/9;border-radius:7px;background:var(--ink)}
.next small{display:block;font-weight:500;margin-bottom:3px}
@media(max-width:960px){
 .screen{grid-template-columns:minmax(0,1fr) 320px;column-gap:3%}
 .jump{font-size:14px}.times{margin-block:12px}
}
@media(max-width:840px){
 .screen{display:flex;flex-direction:column;padding-block:25px 34px}
 h1,:lang(zh-CN) h1{font-size:clamp(30px,5.8vw,42px);margin:10px 0 18px}
 h1 em,:lang(en) h1 em{display:inline-block}.player{margin-bottom:18px}
 .story .jump{min-height:44px}.story .primary{min-height:44px}
 .more{gap:4%}.next{font-size:15px;gap:10px}.next img{width:90px}
}
@media(max-width:650px){
 .more{grid-template-columns:1fr;gap:28px}.story p,.notes p{font-size:15px}
 .subtitle:not(:empty){display:block;font-size:15px;font-weight:600;line-height:1.5;
  min-height:3em;margin-top:10px;text-align:center;text-wrap:balance;white-space:pre-line}
 :lang(en) .voice .subtitle:not(:empty){min-height:4.5em}
 .player figcaption,.options{gap:3px 14px;font-size:13px}
 .options{margin-top:2px}.player .jump{padding:8px 4px 8px 9px}
 .story .primary{width:100%}.film{border-radius:11px}
 .player summary{padding-block:3px}.next img{width:102px}
}
@media(max-width:374px){.logo{gap:5px}nav{gap:8px}.small-button{padding:9px}}
"""

SCRIPT = """
(() => {
  const video = document.querySelector("video");
  const language = document.querySelector(".language");
  const chapters = [...document.querySelectorAll(".times .jump")];
  const cues = [...document.querySelectorAll("details .jump")];
  const subtitle = document.querySelector(".subtitle");
  const at = Number(new URLSearchParams(location.search).get("t"));
  const withTime = (url, t) => url + "?t=" + Number(t.toFixed(3));
  const current = () => video.ended ? 0 : video.currentTime;
  const mark = () => {
    const cue = cues.filter(a => +a.dataset.start <= video.currentTime).pop();
    if (cue && subtitle.textContent !== cue.lastChild.textContent)
      subtitle.textContent = cue.lastChild.textContent;
    const active = chapters.filter(a => +a.dataset.start <= video.currentTime).pop();
    for (const a of chapters) {
      if (a === active) a.setAttribute("aria-current", "true");
      else a.removeAttribute("aria-current");
    }
  };
  video.addEventListener("timeupdate", mark);
  video.addEventListener("seeked", mark);
  function begin() {
    if (at > 0 && at < video.duration && Number.isFinite(at)) video.currentTime = at;
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches && !navigator.connection?.saveData)
      video.play().catch(() => {});
    mark();
  }
  if (video.readyState) begin();
  else video.addEventListener("loadedmetadata", begin, {once:true});

  // Keep the media-fragment links usable when scripting is disabled.
  for (const a of document.querySelectorAll(".jump")) {
    const t = Number(a.dataset.start);
    a.href = "?t=" + t;
    a.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      video.currentTime = t;
      video.play().catch(() => {});
      if (location.protocol !== "file:") history.replaceState(null, "", a.href);
      const bounds = video.getBoundingClientRect();
      if (bounds.top < 0 || bounds.bottom > innerHeight) video.scrollIntoView({block:"center"});
    });
  }
  const translated = language.href;
  language.addEventListener("click", () => { language.href = withTime(translated, current()); });

  const canonical = document.querySelector('link[rel="canonical"]').href;
  const field = document.querySelector("[readonly]");
  for (const button of document.querySelectorAll("[data-copy]")) {
    button.hidden = false;
    const label = button.textContent;
    let reset;
    button.addEventListener("click", async () => {
      const url = button.dataset.copy === "time" ? withTime(canonical, current()) : canonical;
      field.hidden = true;
      try {
        await navigator.clipboard.writeText(url);
        button.textContent = button.dataset.done;
      } catch {
        field.hidden = false;
        field.value = url;
        field.select();
        button.textContent = field.getAttribute("aria-label");
      }
      clearTimeout(reset);
      reset = setTimeout(() => {button.textContent = label;}, 2200);
    });
  }
})();
"""


def render(docs, slug, lang):
    zh = lang == "zh"

    def t(cn, en):
        return cn if zh else en

    movies = films(zh)
    movie = movies[slug]
    lang_tag = t("zh-CN", "en")
    root = t("../../../", "../../")
    prefix = t("zh/", "")
    route = f"watch/{slug}/"
    url = SITE + prefix + route
    stem = f'media/{movie["file"]}-{lang}'
    for suffix in (".png", ".mp4", ".srt", ".vtt"):
        if not (docs / (stem + suffix)).is_file():
            raise FileNotFoundError(stem + suffix)
    lines = dict(cues(docs / (stem + ".vtt")))
    duration = movie["duration"]
    if abs(list(lines.values())[-1][1] - duration) > 0.04:
        raise ValueError(f"Check duration against the last cue for {stem}")
    chapters = [(lines[n][0], name) for n, name in movie["chapters"]]
    starts = [start for start, name in chapters]
    if starts[0] != 0 or starts != sorted(set(starts)) or starts[-1] >= duration:
        raise ValueError(f"Invalid chapter order for {stem}")

    def title(item):
        return item["title"] + t("", " ") + item["accent"]

    def jump(start, name):
        return (f'<a class="jump" data-start="{start:g}" href="{root}{stem}.mp4#t={start:g}">'
                f'<time datetime="PT{start:g}S">{clock(start)}</time>{escape(name)}</a>')

    parts = [
        {"@type": "Clip", "name": name, "startOffset": start, "endOffset": end,
         "url": f"{url}?t={start:g}"}
        for (start, name), end in zip(chapters, starts[1:] + [duration])
    ]
    metadata = {
        "@context": "https://schema.org", "@type": "VideoObject",
        "name": title(movie), "description": movie["description"], "url": url,
        "inLanguage": lang_tag, "uploadDate": PUBLISHED, "duration": f"PT{duration}S",
        "contentUrl": SITE + stem + ".mp4", "thumbnailUrl": SITE + stem + ".png",
        "encodingFormat": "video/mp4", "isAccessibleForFree": True,
        "caption": {"@type": "MediaObject", "contentUrl": SITE + stem + ".vtt",
                    "inLanguage": lang_tag, "encodingFormat": "text/vtt"},
        "transcript": "\n".join(line for _, _, line in lines.values()),
        "isBasedOn": [href for label, href in movie["sources"]], "hasPart": parts,
    }
    ld = json.dumps(metadata, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    name = escape(title(movie))
    description = escape(movie["description"])
    width = movie["width"]
    height = width * 9 // 16
    poster_width = 1152 if slug == "voice" else width
    cta, target = movie["cta"]
    sources = " ".join(f'<a href="{href}">{escape(label)} ↗</a>' for label, href in movie["sources"])
    related = ""
    for other, item in movies.items():
        if other != slug:
            related += f"""
    <a class="next" href="../{other}/">
      <img loading="lazy" alt="" width="160" height="90" src="{root}media/{item['file']}-{lang}.png">
      <span><small>{item['label']} · {item['duration']}{t(' 秒', 's')}</small>{escape(title(item))}</span>
    </a>"""
    portrait = ""
    if slug == "camera":
        portrait = f'<a href="{root}{stem}-vertical.mp4">{t("竖屏版", "Portrait")} ↗</a>'

    return f"""<!doctype html>
<html lang="{lang_tag}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="theme-color" content="#f7f8f5">
<title>{name} | {movie['label']} · RoboShift</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{SITE}{route}">
<link rel="alternate" hreflang="zh-CN" href="{SITE}zh/{route}">
<link rel="alternate" hreflang="x-default" href="{SITE}{route}">
<meta property="og:type" content="video.other"><meta property="og:site_name" content="RoboShift">
<meta property="og:url" content="{url}"><meta property="og:title" content="{name} · RoboShift">
<meta property="og:description" content="{description}">
<meta property="og:image" content="{SITE}{stem}.png"><meta property="og:image:alt" content="{name}">
<meta property="og:image:width" content="{poster_width}"><meta property="og:image:height" content="{poster_width * 9 // 16}">
<meta property="og:video" content="{SITE}{stem}.mp4"><meta property="og:video:type" content="video/mp4">
<meta property="og:video:width" content="{width}"><meta property="og:video:height" content="{height}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{root}mark.svg"><link rel="stylesheet" href="{root}style.css">
<script type="application/ld+json">{ld}</script>
<style>{STYLE}</style>
</head>
<body>
<a class="skip" href="#main">{t("跳到主要内容", "Skip to content")}</a>
<header><nav class="wrap">
  <a class="logo" href="../../"><img src="{root}mark.svg" width="35" height="35" alt="">RoboShift</a>
  <div class="links"><a href="../../">{t("首页", "Home")}</a><a href="../../#operator">{t("接班实验", "Takeover lab")}</a><a href="{root}RoboShift.pdf">{t("论文", "Paper")}</a></div>
  <a class="language" lang="{t("en", "zh-CN")}" href="{root}{t("", "zh/")}{route}">{t("English", "中文")}</a>
  <a class="small-button" href="{REPO}">GitHub <span>↗</span></a>
</nav></header>
<main class="wrap" id="main">
<section class="screen" aria-labelledby="title">
  <div class="heading">
    <div class="eyebrow"><b></b>{movie['label']}</div>
    <h1 id="title">{escape(movie['title'])}{t("", " ")}<em>{escape(movie['accent'])}</em></h1>
  </div>
  <div class="player">
    <figure class="{slug}">
      <div class="film">
        <video width="{width}" height="{height}" playsinline muted controls preload="metadata"
               aria-labelledby="title" poster="{root}{stem}.png" src="{root}{stem}.mp4">
          <track kind="captions" src="{root}{stem}.vtt" srclang="{lang_tag}" label="{t("中文", "English")}">
          <a href="{root}{stem}.mp4">{name} · MP4</a>
        </video>
      </div>
      <div class="subtitle" aria-hidden="true"></div>
      <figcaption>
        <span>{duration}{t(" 秒 · 静音字幕版", "s · Silent with captions")}</span>
        <div class="options">
          <a href="{root}{stem}.mp4">MP4 ↗</a>{portrait}
          <button type="button" hidden data-copy="page" data-done="{t('已复制', 'Copied')}" aria-live="polite">{t('复制链接', 'Copy link')}</button>
          <button type="button" hidden data-copy="time" data-done="{t('已复制', 'Copied')}" aria-live="polite">{t('分享当前时刻', 'Copy at this time')}</button>
          <input type="text" hidden readonly aria-label="{t('请复制选区', 'Copy selection')}">
        </div>
      </figcaption>
    </figure>
    <details>
      <summary>{t("逐句字幕", "Read the transcript")}</summary>
      {''.join(jump(start, line) for start, _, line in lines.values())}
      <div class="refs"><a download href="{root}{stem}.vtt">WebVTT ↓</a><a download href="{root}{stem}.srt">SRT ↓</a></div>
    </details>
  </div>
  <div class="story">
    <p>{description}</p>
    <div class="times" role="navigation" aria-label="{t('视频章节', 'Video chapters')}">
      {''.join(jump(start, label) for start, label in chapters)}
    </div>
    <a class="primary" href="../../{target}">{cta} <span>↗</span></a>
  </div>
</section>
<div class="more">
  <section class="notes">
    <h2>{t("录制说明与来源", "How it was recorded")}</h2>
    <p>{movie['note']}</p>
    <div class="refs">{sources} <a href="{root}RoboShift.pdf">{t("技术报告", "Research paper")} ↗</a></div>
  </section>
  <section>
    <h2>{t("继续观看", "More replays")}</h2>{related}
  </section>
</div>
</main>
<footer class="wrap"><b>RoboShift</b><a href="../../">{t("返回首页", "Home")}</a><a href="{root}llms.txt">{t("智能体指南", "Agent guide")}</a><a href="#main">{t("回到顶部", "Back to top")} ↑</a></footer>
<script>{SCRIPT}</script>
</body>
</html>
"""


def build(docs=DOCS, check=False):
    pages = {}
    for lang in ("en", "zh"):
        home = docs / "zh" if lang == "zh" else docs
        for slug in films(lang == "zh"):
            pages[home / "watch" / slug / "index.html"] = render(docs, slug, lang)
    for path, page in pages.items():
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != page:
                raise SystemExit(f"Missing or outdated page: {path}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, default=DOCS, help="site directory containing media/")
    parser.add_argument("--check", action="store_true", help="verify generated pages without writing")
    args = parser.parse_args()
    build(args.docs, args.check)
