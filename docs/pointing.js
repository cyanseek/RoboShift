(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const db = window.PUCKS;
  const zh = document.documentElement.lang === 'zh-CN';
  const t = (a,b) => zh ? a : b;
  const fmt = n => n.toLocaleString('en-US');
  const pct = n => (n * 100).toFixed(2)+'%';
  const query = new URLSearchParams(location.search);
  const keys = ['clockMode','weight','offset','history','step','cohort','lag','subset'];
  function save() {
    const address = new URL(location.href);
    address.search = '';
    for (const key of keys) address.searchParams.set(key,$(key).value);
    window.history.replaceState(null,'',address);
    const jump = document.querySelector('a.language');
    const other = new URL(jump.getAttribute('href'),location.href);
    other.search = address.search;
    other.hash = address.hash;
    jump.href = other;
  }
  function accept(id) {
    const item = $(id);
    if (Array.from(item.options).some(x=>x.value===query.get(id))) item.value=query.get(id);
  }
  for (const id of keys.filter(x=>x!=='step' && x!=='offset')) accept(id);
  if (query.has('step') && /^(?:[0-9]{1,4})$/.test(query.get('step'))) {
    $('step').value = Math.min(1050,10*Math.round(Number(query.get('step'))/10));
  }
  function setTimes(value) {
    const values = $('clockMode').value==='contact' ? [200,400,600] : Array.from({length:13},(_,i)=>850+50*i);
    $('offset').replaceChildren(...values.map(x=>new Option(fmt(x)+' ms',String(x))));
    if (values.includes(Number(value))) $('offset').value=value;
  }
  function compare() {
    const code = $('clockMode').value+'/'+$('offset').value;
    const values = db.clocks[$('weight').value+'/'+code];
    const delta = values.delay100[1]-values.straight[1];
    const n = values.delay100[0];
    document.querySelectorAll('#timeGrid tbody tr').forEach(tr=>{
      const [total,passed,gain,loss] = values[tr.dataset.name];
      tr.cells[1].textContent = fmt(passed)+' / '+fmt(total);
      tr.cells[1].style.setProperty('--ratio',(passed*100/total).toFixed(3)+'%');
      tr.cells[2].textContent = fmt(gain);
      tr.cells[3].textContent = fmt(loss);
    });
    const diff = fmt(Math.abs(delta));
    $('takeaway').textContent = (delta ? (delta>0 ?
      t('晚出手比直推多通过 '+diff+' 次。','Waiting passes '+diff+' more cases than pushing straight.') :
      t('晚出手比直推少通过 '+diff+' 次。','Waiting passes '+diff+' fewer cases than pushing straight.')) :
      t('两种推法通过次数相同。','Both pass equally often.'))+
      t(' 避让法通过 '+fmt(values.clearance[1])+' / '+fmt(n)+'。',' Planning for clearance passes '+fmt(values.clearance[1])+' / '+fmt(n)+'.');
    document.querySelectorAll('.testTime').forEach(b=>b.setAttribute('aria-pressed',String(code===b.dataset.time)));
  }
  function showVideo() {
    const v = db.video[$('cohort').value+'/'+$('lag').value+'/'+$('subset').value];
    const [clips,n,,inv] = v.latest;
    const [fixed,lost,delta] = v.pair;
    $('vOutput').textContent = t(
      clips+' 段中，速度法从手势改为显示时刻，改对 '+fixed+' 次，改错 '+lost+' 次。片均变化 '+(delta*100).toFixed(2)+' 个百分点。不可见 '+inv+' 次。',
      'Velocity, gesture to display · '+clips+' clips, '+fixed+' gains, '+lost+' losses, '+(delta*100).toFixed(2)+' points on average. '+inv+' invisible endpoints.');
    document.querySelectorAll('#videoGrid tbody tr').forEach(tr=>{
      const [,,correct,,rate] = v[tr.dataset.name];
      tr.cells[1].textContent=fmt(correct)+' / '+fmt(n);
      tr.cells[2].textContent=pct(rate);
    });
  }
  function dot(ctx,x,y,r,fill,stroke,width=1) {
    ctx.beginPath();
    ctx.arc(x,y,r,0,2*Math.PI);
    if (fill) {ctx.fillStyle=fill;ctx.fill();}
    if (stroke) {ctx.lineWidth=width;ctx.strokeStyle=stroke;ctx.stroke();}
  }
  function segment(ctx,x,y,u,v,c,width) {
    ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.lineWidth=width;ctx.strokeStyle=c;ctx.stroke();
  }
  function draw() {
    const item = db.examples.find(x=>String(x.history)===$('history').value);
    const now=Number($('step').value), idx=now/10, target=item.target;
    const idle=item.idle[idx];
    const px=x=>246+x, py=y=>337-y;
    $('ms').textContent=fmt(now)+' ms';
    document.querySelectorAll('#twins figure').forEach(panel=>{
      const name = panel.dataset.key;
      const q = item.poses[name][idx], ctx=panel.querySelector('canvas').getContext('2d');
      ctx.fillStyle='#153444';ctx.fillRect(0,0,480,540);
      for(let i=-5;i<=7;i++) {
        segment(ctx,px(50*i),0,px(50*i),540,'#2f4d59',1);
        segment(ctx,0,py(50*i),480,py(50*i),'#2f4d59',1);
      }
      let dist = 0;
      for(let j=0;j<3;j++) {
        const a=2*j,b=a+1;
        const off=Math.hypot(q[a]-idle[a],q[b]-idle[b]);
        if (j!==target) dist=Math.max(off,dist);
        const color=j===target?'#ffd15a':(off>=25?'#ff8e79':'#99d3ed');
        ctx.setLineDash([5,5]);
        dot(ctx,px(idle[a]),py(idle[b]),20,null,color,2);
        ctx.setLineDash([]);
        if (off>1) segment(ctx,px(idle[a]),py(idle[b]),px(q[a]),py(q[b]),color,3);
        dot(ctx,px(q[a]),py(q[b]),20,j===target?'#ffca42':'#edf7fa',color,2);
        dot(ctx,px(q[a]),py(q[b]),4,'#102c37');
      }
      if(q[8]<40)dot(ctx,px(q[6]),py(q[7]),10,'#fc865c','#ffd4ad',2);
      else dot(ctx,px(q[6]),py(q[7]),10,null,'#fc865c',3);
      const check=item.results[name][String(now)];
      const caption=panel.querySelector('figcaption');
      caption.textContent=(check?(check.strict?t('通过','Pass'):t('失败','Fail')):t('偏移','Drift'))+' · '+dist.toFixed(1)+' mm';
      caption.dataset.state=!check?'observe':check.strict?'pass':'fail';
    });
    const cues=item.cues.map(x=>'#'+x[0]+' ('+x[1]+' ms)').join(' / ');
    const [family,layout,speed,interval,end] = item.scene;
    $('historyNote').textContent=t('指令与显示延迟 ','Cues and display lag ')+cues+
      t(' · 布局 ',' · Layout ')+layout+' · '+speed+' mm/s'+t(' · 每 '+interval+' ms 观测一次。',' · Sampled every '+interval+' ms.');
    document.querySelectorAll('.jump').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.ms===String(now))));
  }
  let raf=0;
  function stop() {
    cancelAnimationFrame(raf);raf=0;
    $('run').textContent=t('播放','Play');
  }
  $('run').onclick=()=>{
    if (raf) {stop();save();return;}
    const start=Number($('step').value)===1050?0:Number($('step').value);
    const init=performance.now();
    $('run').textContent=t('暂停','Pause');
    function tick(time) {
      const ms=Math.min(1050,start+10*Math.floor(Math.max(0,time-init)/40));
      $('step').value=ms;draw();
      if(ms>=1050){stop();save();}
      else raf=requestAnimationFrame(tick);
    }
    raf=requestAnimationFrame(tick);
  };
  $('history').onchange=$('step').oninput=()=>{stop();draw();save();};
  document.querySelectorAll('.jump').forEach(b=>b.onclick=()=>{
    stop();$('step').value=b.dataset.ms;draw();save();
  });
  setTimes(query.get('offset'));
  $('clockMode').onchange=()=>{setTimes('');compare();save();};
  $('weight').onchange=$('offset').onchange=()=>{compare();save();};
  document.querySelectorAll('.testTime').forEach(b=>b.onclick=()=>{
    const [mode,n]=b.dataset.time.split('/');
    $('clockMode').value=mode;setTimes(n);compare();save();
  });
  ['cohort','lag','subset'].forEach(id=>$(id).onchange=()=>{showVideo();save();});
  ['clockTools','replayTools','twins','vTools'].forEach(id=>$(id).hidden=false);
  compare();draw();showVideo();
  if (location.search) save();
  window.addEventListener('hashchange',save);
  $('share').onclick=async()=>{
    stop();save();
    try {
      await navigator.clipboard.writeText(location.href);
      $('share').textContent=t('已复制','Copied');
    } catch { window.prompt(t('复制当前网址','Copy this page URL'),location.href); }
  };
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData) {
    $('demo').play().catch(()=>{});
  }
})();
