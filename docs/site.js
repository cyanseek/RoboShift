(() => {
  "use strict";
  const zh = document.documentElement.lang === "zh-CN";
  const t = (cn, en) => zh ? cn : en;
  const base = zh ? "../" : "";
  const R = window.RECORDS;
  const $ = id => document.getElementById(id);
  const $$ = s => [...document.querySelectorAll(s)];
  const zone = {
    pending:t("等待区","Lane"), received:t("收货区","Bay"),
    overrun:t("已越界","Past bay"),unknown:t("无法确认","Unknown")
  };
  const words = {
    desk:t("查许可","Read desk"), look:t("看相机","Inspect"),
    advance:t("推进","Advance"), close:t("放行","Approve"),
    hold_lane:t("暂存在等待区","Hold in lane"),hold_bay:t("暂存在收货区","Hold in bay"),invalid:t("无效指令","Invalid command")
  };
  const reasons = {
    "out-of-actions":t("用完 9 步，仍未办结","No decision within nine commands"),
    "wrong-disposition":t("登记与当前许可不符","Decision conflicts with approval"),
    "wrong-location":t("登记地点有误","Recorded the wrong location"),
    "return-unsecured":t("退货没有入格保管","Return left outside storage"),
    "invalid":t("无效指令或超出推进次数","Invalid command or third advance"),
    "moved-during-hold":t("借出暂停时尝试推进","Tried to advance a frozen loan"),
    "advanced-outside-lane":t("对不在等待区的物品发出推进指令","Issued an advance outside the lane")
  };

  function receipt(n,after=false) {
    $$("#orders button").forEach((b,i)=> b.setAttribute("aria-pressed",String(i===n)));
    $("pair").replaceChildren();
    for (const [key,side] of [["north","A"],["south","B"]]) {
      const item=R.twins[key][n], push=item.refs.length>1, late=push&&after;
      const slot=late ? 1:0, step=item.refs[slot];
      const what=late?t("已复查，签收","Rechecked · Sign"):push?t("差一格，补推后复查","In lane · Advance and recheck"):t("已入格，签收","In bay · Sign");
      const card=document.createElement("article");
      card.className=(push&&!late)?"advance":"";
      const file=base+"data/"+key+"/frame-"+String(step).padStart(2,"0")+".png";
      card.innerHTML='<div class="phead"><b>'+side+' <em>'+what+'</em></b><span>R'+(n+1)+' / '+t("第 "+step+" 步","Step "+step)+'</span></div>'+
        '<a class="raw" href="'+file+'"><img width="640" height="256" alt="'+what+'" src="'+file+'"></a>'+
        '<div class="pfoot">'+(push?'<button data-check="1">'+(after?t("看补推前","Before advance"):t("看复查图","Show recheck"))+' ↔</button>':'<span>'+t("没有推进","No advance")+'</span>')+
        '<small>'+t(item.station==="East"?"东站":"西站",item.station)+' · '+t("原始相机","Camera PNG")+'</small></div>';
      card.querySelector("button")?.addEventListener("click",()=>{ receipt(n,!after); $("pair").querySelector("button").focus({preventScroll:true}); });
      $("pair").append(card);
    }
  }
  $$("#orders button").forEach((b,i)=>b.onclick=()=>receipt(i));
  receipt(0);

  const modes = [
    ["manual",t("自主读取","Agent chooses reads")],["paired",t("系统先读两边","Automatic refresh")],
    ["grammar",t("限制命令语法","Command grammar")],["once",t("去掉重复读取","No rereads")],
    ["both",t("强制两项复查","Require both reads")]
  ];
  const rules = [["refresh-both",t("推进后两项都查","Recheck both")],["assume-success",t("推进后沿用旧信息","Assume success")],
    ["keep-approval",t("只复查位置","Recheck location")],["trust-actuator",t("只复查许可","Recheck approval")],
    ["office",t("只查许可","Office only")],["floor",t("只查位置","Location only")],
    ["note",t("只看交接条","Note only")],["loan-rule",t("全按借出处理","Loan rule on both")],
    ["return-rule",t("全按退货处理","Return rule on both")]];
  function choices() {
    const policy=$("policy"), prev=policy.value;
    policy.replaceChildren();
    const items=$("model").value==="0"?rules:modes.flatMap(([code,name])=>
      [["rgb",t("原图","RGB")],["gauge",t("标定读数","Gauge")]].map(([kind,view])=>[code+"-"+kind,name+" · "+view]));
    for (const [code,name] of items) policy.add(new Option(name,code));
    if(items.some(x=>x[0]===prev)) policy.value=prev;
  }

  function events() {
    const flow=$("workflow").value, start=$("surface").value, frozen=$("approval").value;
    const drop=+$("missed").checked, flip=+$("flip").checked;
    const who=$("model").value, rule=$("policy").value;
    const key=flow+"-"+start+"-"+frozen+drop+flip;
    const [commands,ok,errors,witness]=R.runs[key][who+"-"+rule];
    const token=key+"."+who+"."+rule;
    $("caseLink").href="?run="+token+"#operator";
    document.querySelector(".language").href=(zh?"../index.html":"zh/index.html")+"?run="+token+"#operator";
    const frames=R.frames[start+drop];
    const report=R.scores.find(x=>x.model===R.models[+who]&&x.policy===rule);
    const ref=R.runs[key]["0-refresh-both"][0];
    let count=0, status=+frozen;
    const approval=()=>status?t("暂停","Hold"):t("准许","Clear");
    const rows=commands.map((op,i)=>{
      let info="", rejected=false;
      if(op==="look") info=rule.endsWith("rgb")?t("收到原图","PNG returned"):zone[frames[count][1]];
      if(op==="desk") info=approval();
      if(op==="advance"){
        if (count===2) {info=t("已到上限","Limit");rejected=true;}
        else { count++; if (count===1&&flip)status=1-status; info=t("回执已返回","Ack sent"); }
      }
      return '<li'+(rejected?' class="warn"':'')+'><span>'+(i+1)+'</span>'+words[op]+(info?" · "+info:"")+'</li>';
    }).join("");
    const frame=frames[count];
    $("run").innerHTML='<div class="outcome"><b class="'+(ok?"good":"bad")+'">'+(ok?t("✓ 办妥","✓ Completed"):t("× 未办妥","× Incomplete"))+
      '</b><span>'+t("该设置共办妥 ","This setting completed ")+'<strong>'+report.passed+'/128</strong></span></div>'+
      '<figure><img width="640" height="256" src="'+base+'data/'+frame[0]+'" alt="'+zone[frame[1]]+'">'+
      '<figcaption>'+t("最终现场","Final state")+' · '+zone[frame[1]]+' &nbsp; / &nbsp; '+t("最新许可","Approval")+' · '+approval()+'</figcaption></figure>'+
      '<div class="log"><strong>'+t("本次动作","Recorded commands")+'</strong><ol>'+rows+'</ol></div>'+
      '<p class="result">'+(ok?(witness?t("位置和许可均有当时的记录。","Both readings were current."):t("结果正确，部分步骤缺少当前记录。","Correct result with incomplete readings.")):errors.map(e=>reasons[e]).join(" · "))+'</p>'+
      '<div class="compare"><b>'+t("规则程序的完成路径","Successful reference path")+'</b><span>'+ref.map(a=>words[a]).join(" → ")+'</span></div>';
  }
  $("model").addEventListener("change",choices);
  $$(".settings select, .settings input").forEach(el=>el.addEventListener("change",events));
  const userRun = new URLSearchParams(location.search).get("run");
  function setCase(token) {
    const [k,id,mode]=token.split(".");
    if(!Object.hasOwn(R.runs,k)||!Object.hasOwn(R.runs[k],id+"-"+mode)) return;
    const [workflow,surface,f]=k.split("-");
    $("workflow").value=workflow;
    $("surface").value=surface;
    $("approval").value=f[0];
    $("missed").checked=f[1]==="1";
    $("flip").checked=f[2]==="1";
    $("model").value=id;
    choices();
    $("policy").value=mode;
  }
  choices();
  if(userRun) setCase(userRun);
  events();
  if(!userRun) document.querySelector(".language").href=zh?"../index.html":"zh/index.html";
  const link=$("caseLink"), normal=link.textContent;
  link.onclick=async e=>{
    if(e.ctrlKey||e.metaKey||e.shiftKey||!navigator.clipboard) return;
    e.preventDefault();
    try{await navigator.clipboard.writeText(link.href);link.textContent=t("已复制本次回放链接","Run link copied");setTimeout(()=>link.textContent=normal,1800);}
    catch{location.assign(link.href);}
  };
  for(const button of $$("[data-run]")){
    button.addEventListener("click",()=>{
      setCase(button.dataset.run); events();
      if(matchMedia("(max-width: 760px)").matches) $("run").scrollIntoView({block:"center"});
    });
  }

  const vids=$$("video[data-auto]");
  const motion=matchMedia("(prefers-reduced-motion: reduce)");
  const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{
    const v=entry.target;
    if(entry.intersectionRatio<0.35) {
      if (!v.paused) {v.dataset.ambient="true"; v.pause();}
    } else if (!motion.matches && !v.dataset.manual) {
      v.play().catch(()=>{});
    }
  }),{threshold:[0,0.35,0.6]});
  vids.forEach(v=>{
    v.addEventListener("pause",()=>{if(v.dataset.ambient)delete v.dataset.ambient;else if(!v.ended)v.dataset.manual="1";});
    v.addEventListener("play",()=>{delete v.dataset.manual;vids.forEach(a=>{if(a!==v&&!a.paused){a.dataset.ambient="true"; a.pause();}});});
    observer.observe(v);
  });
  $$("[data-jump]").forEach(b=>b.onclick=()=>{
    const video=$("heroFilm");video.currentTime=Number(b.dataset.jump);video.play().catch(()=>{});
  });
  $("copy").onclick=async()=>{
    try {await navigator.clipboard.writeText($("commands").innerText);$("copy").textContent=t("已复制","Copied");}
    catch {let r=new Range();r.selectNodeContents($("commands"));const sel=getSelection();sel.removeAllRanges();sel.addRange(r);$("copy").textContent=t("请复制选区","Copy selection");}
    setTimeout(()=>$("copy").textContent=t("复制","Copy"),2100);
  };
})();
