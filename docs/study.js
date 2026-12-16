(() => {
  'use strict';
  const data = window.STUDY, $ = id => document.getElementById(id);
  const zh = document.documentElement.lang.startsWith('zh');
  const t = (c, e) => zh ? c : e;
  const {kind, root} = document.body.dataset;
  const language = document.querySelector('.language');
  const base = language.getAttribute('href');
  const args = new URLSearchParams(location.search);
  const tools = $('tools');
  const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const setUrl = (entries, changed) => {
    const params = new URLSearchParams(entries);
    const target = new URL(location.href);
    target.search = params.toString();
    language.href = base + target.search;
    if (changed || location.search) {
      try { history.replaceState(null, '', target); } catch { /* local file */ }
    }
    $('share').dataset.url = target.href;
  };
  let restore;
  $('share').onclick = async () => {
    const link = $('share').dataset.url || location.href;
    try {
      await navigator.clipboard.writeText(link);
      $('share').textContent = t('已复制 ✓','Copied ✓');
      clearTimeout(restore);
      restore = setTimeout(() => { $('share').textContent = t('复制链接 ↗','Copy link ↗'); }, 1800);
    } catch { window.prompt(t('复制当前链接','Copy this link'), link); }
  };

  function select(id, label, values, fallback) {
    const e = document.createElement('label');
    e.innerHTML = '<span>'+label+'</span><select id="'+id+'"></select>';
    tools.append(e);
    const list = $(id);
    values.forEach(([v, text]) => list.add(new Option(text, v)));
    list.value = args.get(id);
    if (list.selectedIndex < 0) list.value = String(fallback);
    return list;
  }
  function toggle(id, label, values, fallback, update) {
    const group = document.createElement('div');
    group.className = 'switches';
    group.id = id;
    group.setAttribute('role','group');
    group.setAttribute('aria-label',label);
    tools.append(group);
    let value = values.find(([v]) => String(v) === args.get(id))?.[0] ?? fallback;
    function refresh(v) {
      value = v;
      [...group.children].forEach(b => b.setAttribute('aria-pressed', String(b.value === String(v))));
    }
    values.forEach(([v, text]) => {
      const b = document.createElement('button');
      b.value = v;
      b.textContent = text;
      b.onclick = () => { refresh(v); update(true); };
      group.append(b);
    });
    refresh(value);
    return {get value() {return value;}, group, refresh};
  }
  function frame(image, alt) {
    const url = root+'data/frames/'+image+'.png';
    return '<a class="raw" href="'+url+'" target="_blank" rel="noopener"><img src="'+url+'" alt="'+esc(alt)+'" width="640" height="256"></a>';
  }
  const locationName = zone => ['received','BAY'].includes(zone) ? t('已到位','In bay') : t('差一格','In lane');
  const pad = n => String(n).padStart(2, '0');
  const counter = n => Array.from({length:n}, (_,i) => i+1);
  const mark = (ok, label) => '<span class="score '+(ok?'yes':'no')+'">'+label+'</span>';

  function camera() {
    const shift = select('shift', t('班次','Shift'), data.map((d,i) => [i+1, pad(i+1)+' / 16 · '+d.name.slice(-4)]), 1);
    const order = toggle('order', t('工单','Order'), counter(4).map(n => [n,'W'+n]),4,draw);
    const next = document.createElement('button');
    next.textContent = t('下一班 →','Next shift →');
    next.className = 'next';
    next.onclick = () => { shift.value = Number(shift.value) % data.length + 1; draw(true); };
    tools.append(next);
    shift.onchange = () => draw(true);
    function photo(shot, blank) {
      if (!shot) return '<div class="empty">'+blank+'</div>';
      const [step,image,observation] = shot;
      const label = '#'+pad(step)+' · '+locationName(observation);
      return '<figure>'+frame(image, label)+'<figcaption>'+label+'</figcaption></figure>';
    }
    function card(run) {
      const o = run.orders[order.value-1];
      const arrived = o.final === 'received';
      const proven = o.frames.at(-1)?.[2] === 'received';
      const verdict = !arrived ? t('未到就签','Signed short') :
          proven ? t('已确认到位','Confirmed') : t('到了，未核实','Unconfirmed');
      const after = o.move ? photo(o.frames[1],t('未复查','No recheck')) :
          '<div class="empty quiet">'+t('没有补推','No push')+'</div>';
      return '<article class="record" data-cap="'+run.cap+'">'+
        '<div class="bar"><b>'+t('上限 '+run.cap+' 次','Cap '+run.cap)+'</b>'+mark(proven,verdict)+'</div>'+
        photo(o.frames[0],t('未查看','No view'))+
        '<div class="step">'+(o.move ? '#'+pad(o.move)+' · '+t('补推','Advance') : t('未移动','No move'))+'</div>'+
        after+'<div class="step">#'+pad(o.sign)+' · '+t('签收','Sign')+'</div>'+
        '<div class="actual"><span>'+t('实际落点','Final')+'</span><b>'+locationName(o.final)+'</b></div>'+
        '<div class="total">'+t('整班到货 '+run.fulfilled+'/4','Shift '+run.fulfilled+'/4')+
        '<span>'+t('看了 '+run.used+' 次',run.used+' views')+'</span></div></article>';
    }
    function draw(changed) {
      const current = data[shift.value-1];
      $('replay').innerHTML = '<div class="grid3">'+current.runs.map(card).join('')+'</div>';
      $('commands').innerHTML = current.runs.map(run => '<div><b>'+t('上限 '+run.cap+' 次','Cap '+run.cap)+
        ' · '+run.commands.length+' '+t('步','commands')+'</b><ol>'+
        run.commands.map(cmd => '<li '+(cmd.endsWith(' R'+order.value)?'class="highlight"':'')+'>'+esc(cmd)+'</li>').join('')+'</ol></div>').join('');
      setUrl({shift:shift.value,order:order.value}, changed);
    }
    draw(false);
  }

  function pairs() {
    const name = {
      'office-only':t('规则 · 只查审批','Rule · Approval only'),
      'position-only':t('规则 · 只看位置','Rule · Position only'),
      'always-advance':t('规则 · 总是推','Rule · Always push'),
      'both-sources':t('规则 · 两项都查','Rule · Both sources')
    };
    const labels = {
      advance:t('补推','Advance'),close:t('结单','Close'),hold_lane:t('原地暂停','Hold in lane'),
      hold_bay:t('区内暂停','Hold in bay'),CLEAR:t('放行','Clear'),HOLD:t('暂停','Hold'),
      return:t('退回','Return'),loan:t('外借','Loan')
    };
    const model = select('model', t('助手和输入','Model and input'),data.models.map(([key, view], i) =>
      [i, name[key] || key.replace('-Instruct','')+' · '+(view === 'rgb' ? t('原图','RGB') : t('标定读数','Gauge'))]),4);
    const stage = select('step',t('决策时刻','Decision'),[[0,t('第一次','Initial')],[1,t('补推后','After 1 push')],[2,t('再推后','After 2 pushes')]],0);
    const split = select('set',t('场景','Design'),[[0,t('原始','Original')],[1,t('换色','Recolored')],[2,t('新装置','New fixtures')]],0);
    const factors = toggle('change',t('改变条件','Intervention'),[
      ['location',t('位置','Position')],['office',t('审批','Approval')],
      ['workflow',t('业务','Task')],['color',t('颜色','Color')]],'location', () => {pos=0; draw(true);});
    const nav = document.createElement('div');
    nav.className = 'pager';
    nav.innerHTML = '<button id="prev" aria-label="'+t('上一对','Previous pair')+'">←</button>'+
      '<label><select id="pair" aria-label="'+t('配对编号','Pair number')+'"></select></label>'+
      '<button id="next" aria-label="'+t('下一对','Next pair')+'">→</button>';
    tools.append(nav);
    let pos = Number(args.get('pair'))-1;
    const idx = $('pair');
    idx.onchange = () => { pos=Number(idx.value); draw(true); };
    for (const [id,inc] of [['prev',-1],['next',1]]) {
      $(id).onclick = () => {pos=(pos+inc+idx.length)%idx.length; draw(true);};
    }
    [model,split,stage].forEach(el => el.onchange = () => {
      if (el===stage) pos=0;
      draw(true);
    });
    function card(side, s, design, choice, color) {
      const good = s.expected===choice;
      const role = labels[s.workflow]+' · '+labels[s.office];
      const zone = locationName(s.location);
      return '<article class="record" data-case="'+s.ids[design]+'" data-pick="'+choice+'" data-target="'+s.expected+'">'+
        '<div class="bar"><b>'+side+' · '+role+'</b><code>'+s.ids[design]+'</code></div>'+
        frame(s.images[design], role+' · '+zone)+
        '<div class="annot"><b>'+zone+'</b><small>'+(color ? (design ? t('换色','Recolored') : t('原色','Original')) : split.selectedOptions[0].textContent)+'</small></div>'+
        '<div class="choice"><span>'+t('实际选择','Chosen')+'</span>'+mark(good,(good?'✓ ':'× ')+labels[choice])+'</div>'+
        '<div class="choice target"><span>'+t('正确动作','Required')+'</span><b>'+labels[s.expected]+'</b></div></article>';
    }
    function draw(changed) {
      const group = data.pairs[stage.value];
      for (const button of factors.group.children) button.disabled = !group[button.value].length;
      if (!group[factors.value].length) factors.refresh('office');
      const ps = group[factors.value];
      const color = factors.value === 'color';
      split.disabled = color;
      if (!Number.isInteger(pos) || pos<0 || pos>=ps.length) pos=0;
      if (idx.length!==ps.length) {
        idx.replaceChildren();
        ps.forEach((_,i) => idx.add(new Option(pad(i+1)+' / '+ps.length,i)));
      }
      idx.value = String(pos);
      const m = Number(model.value), d = Number(split.value);
      const da = color ? 0 : d, db = color ? 1 : d;
      const [a,b] = ps[pos].map(n => data.states[n]);
      const first = a.actions[da][m], second = b.actions[db][m];
      const need = a.expected!==b.expected;
      const sameTarget = ps.map(pair => pair.map(n => data.states[n])).filter(([x,y]) => (x.expected!==y.expected)===need);
      let switches=0, both=0;
      for (const [x,y] of sameTarget) {
        const l=x.actions[da][m], r=y.actions[db][m];
        if (l!==r) switches++;
        if (l===x.expected && r===y.expected) both++;
      }
      const desc = need ? t('应换动作','Change required') : t('应保持动作','Same action required');
      const picks = first===second ? t('选择没变','Choice unchanged') : t('选择变了','Choice changed');
      const total = sameTarget.length;
      $('replay').innerHTML = '<div class="outbrief"><div><small>'+esc(model.selectedOptions[0].textContent)+' · '+esc(stage.selectedOptions[0].textContent)+' · '+esc(factors.group.querySelector("[aria-pressed=true]").textContent)+'</small><b>'+desc+' · '+picks+'</b></div><span>'+
        t('同类配对中，换动作 '+switches+'/'+total+'，两边都对 '+both+'/'+total,
          'Similar pairs · switched '+switches+'/'+total+' · both correct '+both+'/'+total)+'</span></div>'+
        '<div class="grid2">'+card('A',a,da,first,color)+card('B',b,db,second,color)+'</div>';
      const [key,view] = data.models[m];
      $('inputHint').textContent = name[key] ?
        t('此项是手写对照规则。上图供读者核查，规则按名称所示读取相应信息。','A scripted control uses only the sources in its name. Images are for your reference.') :
        view==='rgb' ? t('模型看到工单和原图。图下的位置说明仅供读者核对。沙色为等待区，绿色为收货区。','The model received the work order and the image. Position captions are for readers. Tan marks the lane, mint the bay.') :
        t('模型看到工单与从画面标定出的区域名。原图供读者核查。','The model received the work order and the calibrated zone label. Images are for your reference.');
      setUrl({model:m,step:stage.value,set:d,change:factors.value,pair:pos+1},changed);
    }
    draw(false);
  }
  if (!data) return;
  if (kind === 'camera') camera();
  else pairs();
  tools.hidden = false;
})();
