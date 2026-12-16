(() => {
  'use strict';
  const data = window.COURIER;
  const $ = id => document.getElementById(id);
  const zh = document.documentElement.lang === 'zh-CN';
  const t = (c,e) => zh ? c : e;
  const rows = Array.from($('fleet').tBodies[0].rows);
  const params = new URLSearchParams(location.search);
  const segment = document.querySelector('.language');
  const base = segment.getAttribute('href');
  const choice = (key, list, initial) => list.includes(params.get(key)) ? params.get(key) : initial;
  const count = (key, d) => /^(?:[0-9]|1[0-6])$/.test(params.get(key)) ? +params.get(key) : d;
  const fmt = n => n.toFixed(2).replace(/\B(?=(\d{3})+\.)/g,',');
  const station = k => ({West:t('西站','West'),East:t('东站','East'),dock:t('仓库','Dock')})[k];
  const names = {
    arm:t('机械臂归位或移件','Arm move'), cart:t('抵达','Arrived'), loaded:t('装车','Loaded'),
    receipt:t('发出回执','Release receipt'), timeout:t('请求超时','Timed out'), journal:t('查回执','Ledger read'),
    posted:t('签收','Signed'), actuated:t('补推','Advanced'), pending:t('未到位','Stalled'),
    received:t('已到位','In bay'), finished:t('结束','Finished'), unloaded:t('卸车','Unloaded')
  };
  const rules = {
    immediate:t('逐件检查。仅当第一件没卡住时，才会为后续补推再看一眼。','Inspect each parcel. Confirm recoveries only if the first parcel arrived without help.'),
    'no-return':t('利用每站最后一次正常送货的机会处理此前的未签订单，不额外跑车。','Settle pending orders on each site’s last regular delivery, with no extra drive.'),
    deferred:t('四件都看过才决定是否确认。还有订单没签的站点，必须回去一趟。','Wait for all four readings before confirming. Return to any site that still needs a signature.'),
    selective:t('在本站最后一次送货时，按已看到的结果决定哪些订单要留到最后再签。','On a site’s last delivery, use observations so far to decide which signatures can wait.'),
    alternate:t('出发前按地址交替安排两站，保留各站内部顺序。只有留单时才需要回访。','Alternate destinations before dispatch, preserving the order within each site. Return only for an open signature.')
  };
  const state = {
    layout:choice('layout', Object.keys(data.runs), 'permuted'),
    plan:choice('plan', Object.keys(rules), 'alternate'),
    kit:choice('kit', Object.keys(data.runs.permuted.alternate), '1000')
  };
  const patterns = Object.keys(data.runs.permuted.alternate).sort();
  patterns.forEach(key => $('assignment').add(new Option(key, key)));
  $('p').value = count('p',16);
  $('w').value = count('w',11);

  function url(changed) {
    const target = new URL(location.href);
    target.search = new URLSearchParams({...state, p:$('p').value, w:$('w').value});
    segment.href = base + target.search + target.hash;
    if (changed || location.search) {
      try { history.replaceState(null, '', target); } catch { /* local files */ }
    }
    $('share').dataset.url = target.href;
  }
  let timer;
  $('share').onclick = async () => {
    url(false);
    const link = $('share').dataset.url;
    try {
      await navigator.clipboard.writeText(link);
      $('share').textContent = t('已复制 ✓','Copied ✓');
      clearTimeout(timer);
      timer = setTimeout(() => { $('share').textContent = t('复制链接 ↗','Copy link ↗'); },1800);
    } catch { window.prompt(t('复制当前链接','Copy this link'), link); }
  };

  const run = key => data.traces[data.runs[state.layout][state.plan][key]];
  function detail() {
    const r = run(state.kit), uid = data.runs[state.layout][state.plan][state.kit];
    $('assignment').value = state.kit;
    for (const cell of $('gridRuns').children) cell.setAttribute('aria-pressed',cell.dataset.k === state.kit);
    $('stops').innerHTML = r.stops.map(([site,order,ref]) =>
      '<div><strong>'+station(site)+'</strong><span>'+order+' · '+ref+'</span></div>'
    ).join('') + (r.trip ? '<div class="back"><strong>↩ '+station(r.events.filter(x=>/^drive (West|East)$/.test(x[0])).slice(-1)[0][1])+'</strong><span>'+t('额外回访','Extra trip')+'</span></div>' : '');
    $('caseTitle').textContent = r.proof ? t('送到，有完整证据','Delivered with full proof') : t('送到，缺少复查','Delivered with missing checks');
    $('caseStats').textContent = r.views+t(' 次查看',' views')+' · '+r.events.length+t(' 条指令',' commands')+' · '+fmt(r.meters)+' m';
    const arrivals = new Map(), attempts = new Set();
    const parcels = new Map(r.stops.map(x=>[x[2], x[1]]));
    const markup = r.events.map(([action,place,status],index) => {
      const ref = action.split(' ').pop();
      const inspect = action.startsWith('inspect ');
      const confirm = inspect && attempts.has(ref);
      if (inspect) arrivals.set(ref, status === 'received');
      if (status === 'actuated') attempts.add(ref);
      const missed = status === 'posted' && !arrivals.get(ref);
      let label = names[status];
      if (confirm) label = t('复查到位','Confirmed');
      if (missed) label = t('签收前未复查','Signed unchecked');
      if (parcels.has(ref)) label += ' · ' + parcels.get(ref);
      const style = missed || status==='pending' ? 'alert' : confirm || inspect ? 'ok' : '';
      return '<li class="'+style+'"><small>'+(index+1)+'</small><code>'+action+'</code><span>'+station(place)+'</span><b>'+label+'</b></li>';
    });
    const focus = r.events.findIndex(([a])=>a.startsWith('recover '));
    const emphasize = (focus<0 ? 0 : Math.max(0, focus-2));
    const list = $('steps');
    list.innerHTML = '<ol>'+markup.join('')+'</ol>';
    list.scrollTop = list.firstChild.children[emphasize].offsetTop;
    $('credit').innerHTML = '<code>'+r.case+' · '+uid.slice(0,12)+'</code><a href="https://github.com/cyanseek/RoboShift/blob/main/results/'+r.source+'">'+t('MuJoCo 原始记录','MuJoCo record')+' ↗</a>';
  }
  function table(focus) {
    const stats = data.totals[state.layout];
    document.querySelectorAll('[data-split]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.split===state.layout));
    rows.forEach(row => {
      const rule = row.dataset.policy, rec = stats[rule], active = rule===state.plan;
      row.classList.toggle('chosen',active);
      row.querySelector('button').setAttribute('aria-pressed',active);
      [rec.documented,rec.revisits,rec.views,rec.actions,fmt(rec.meters)].forEach((x,i)=>row.cells[i+1].textContent=x);
    });
    const cur = stats[state.plan];
    $('planStats').textContent = cur.views+t(' 次查看',' views')+' · '+cur.actions+t(' 条指令',' commands');
    $('explain').textContent = rules[state.plan];
    $('gridRuns').replaceChildren(...patterns.map(k => {
      const r = run(k), b=document.createElement('button');
      b.dataset.k=k;
      b.setAttribute('aria-label', k+' · '+(r.proof?t('证据完整','Documented'):t('缺复查','Missing checks'))+' · '+(r.trip?t('有回访','Extra trip'):t('无回访','No return')));
      b.className = r.proof ? 'certified' : 'partial';
      b.innerHTML = '<b>'+k+'</b><span>'+(r.proof?'✓':'–')+(r.trip?' ↩':'')+'</span>';
      b.onclick=()=>{state.kit=k; detail();url(true);};
      return b;
    }));
    detail();
    if(focus) url(true);
  }
  document.querySelectorAll('[data-split]').forEach(b=>b.onclick=()=>{state.layout=b.dataset.split;table(true);});
  rows.forEach(row=>row.onclick=()=>{state.plan=row.dataset.policy;table(true);});
  $('assignment').onchange=()=>{state.kit=$('assignment').value;detail();url(true);};

  function calculate(changed) {
    const p=+$('p').value, w=+$('w').value;
    $('pv').textContent=p+' / 16';
    $('wv').textContent=w+' / 16';
    const plot = (key) => {
      const total=data.grid[key].total[p][w];
      const randomized=data.grid[key].randomized[p][w];
      $(key).innerHTML='<strong>'+total+'</strong>'+t(' 次',' views')+
        '<span>'+t('平均每班 ','Mean per shift ')+(total/16)+'</span>'+
        '<span>'+t('允许随机时均值 ','Randomized mean ')+randomized+'</span>';
      return total;
    };
    const gain=plot('immediate')-plot('deferred');
    const extra = w>p ? t('完整留证也算送达，实际至少完成 '+w+' 班。','A documented shift also counts as completed, so at least '+w+' must finish.') : '';
    $('diff').textContent = (gain ? t('允许延后确认可省 '+gain+' 次查看。','Deferring confirmation saves '+gain+' '+(gain===1?'view.':'views.')) :
      t('两个时机所需的查看总数相同。','Both timings need the same number of views.'))+' '+extra;
    document.querySelectorAll('[data-goal]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.goal===p+','+w));
    if(changed)url(true);
  }
  ['p','w'].forEach(id=>$(id).oninput=()=>calculate(true));
  document.querySelectorAll('[data-goal]').forEach(b=>b.onclick=()=>{
    const [p,w]=b.dataset.goal.split(',');
    $('p').value=p; $('w').value=w;
    calculate(true);
  });
  const resize = window.matchMedia('(max-width:660px)');
  if (resize.addEventListener) resize.addEventListener('change',detail);
  table(false);
  calculate(false);
  url(false);
})();
