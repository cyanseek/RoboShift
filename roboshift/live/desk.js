'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const html = (id, text) => { $(id).innerHTML = text; };
  const e = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const slots = ['S1','S2','A','S3','S4','B'], colors = ['red','blue','green','yellow'];
  const stations = ['East','West'], bays = ['A','B'];
  const params = new URLSearchParams(location.search);
  let lang = params.get('lang') === 'en' ? 'en' : 'zh';
  const t = (zh, en) => lang === 'zh' ? zh : en;
  const names = {
    red:['红色','Red'], blue:['蓝色','Blue'], green:['绿色','Green'], yellow:['黄色','Yellow'],
    East:['东站','East'], West:['西站','West'], dock:['车库','Dock'], cancel:['取消工单','Cancel order'],
    pending:['待推进','Pending'], received:['已收到','Received'], unknown:['未确认','Unknown'],
    overrun:['已越位','Overrun'], lost:['丢失','Lost'], empty:['空位','Empty'],
    orders:['工单','Orders'], arm:['分拣','Arm'], cart:['配送','Courier'], ledger:['回执','Receipts'],
    round:['单件往返','Round trip'], dispatch:['双件配送','Dispatch'], swap:['货架换位','Swap kits'],
    stage:['备货','Staging'], mixed:['混合工单','Mixed'], 'second-shift':['交接班','Second shift']
  };
  const name = key => Object.hasOwn(names, key) ? t(...names[key]) : String(key ?? '—');
  const iconPaths = {
    arm:'M3 21h10M5 21v-4h6v4M8 17l-3-7m3-4 8-2 2 4-8 4m5-3 3 4m2-5 2 4-2 4M9 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
    cart:'M2 6h12v11H8m-4 0H2V6m12 4h5l3 4v3h-2m-4 0h-2M8 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0m12 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    orders:'M9 5H5v16h14V5h-4M9 3h6v4H9V3ZM8 12h8m-8 4h5',
    ledger:'M5 3h14v18l-3-2-4 2-4-2-3 2V3Zm4 5h6m-6 4h6m-6 4h3',
    camera:'M3 7h4l2-3h6l2 3h4v13H3V7ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    check:'M4 12l5 5L20 6', arrow:'M4 12h16m-6-6 6 6-6 6', edit:'M14 5l5 5m2-5-2-2-2 0L4 16l-1 5 5-1L21 7V5ZM13 21h8',
    help:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3 3 0 1 1 4 2.8c-.9.4-1 1.2-1 2.2m0 3v-.15',
    play:'M7 4l13 8-13 8V4Z', pause:'M8 5v14M16 5v14', step:'M4 5l11 7-11 7V5Zm15 0v14',
    info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.2',
    alert:'M12 3 2 21h20L12 3ZM12 9v5m0 3v.2',
    close:'M6 6l12 12M6 18 18 6', terminal:'M4 6l6 6-6 6m9 0h7',
    mic:'M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0V6Zm-4 5a7 7 0 0 0 14 0m-7 7v3m-4 0h8',
    send:'M3 4l18 8-18 8 3-8-3-8Zm3 8h15', refresh:'M20 6v5h-5M4 18v-5h5M5 9a8 8 0 0 1 15 2M4 13a8 8 0 0 0 15 2',
    pin:'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 0 1 14 0ZM14 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    scan:'M8 4H4v5m12-5h4v5M8 20H4v-5m12 5h4v-5M4 12h16',
    finish:'M5 21V3m0 1c5-4 9 4 15 0v10c-6 4-10-4-15 0',
    expand:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
    box:'M12 2 3 7v10l9 5 9-5V7L12 2Zm-9 5 9 5 9-5m-9 5v10M7.5 4.5l9 5'
  };
  const icon = id => `<svg class="i" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${iconPaths[id] || iconPaths.info}"/></svg>`;
  const kit = key => colors.includes(key)
    ? `<span class="kitLabel"><i class="swatch ${key}"></i>${name(key)}</span>`
    : `<span class="kitLabel muted">${key == null ? name('empty') : name('unknown')}</span>`;
  const pill = (text, tone='') => `<span class="pill ${tone}">${e(text)}</span>`;
  const btn = (key, value, text, cls='', disabled=false) =>
    `<button type="button" class="${cls}" data-${key}="${e(value)}"${disabled ? ' disabled' : ''}>${text}</button>`;
  const action = (cmd, text, cls='', disabled=false) => btn('cmd',cmd,text,cls,disabled || locked());
  let packet = null, selected = '', focused = '', panel = 'arm', online = false;
  let busy = false, polling = false, generation = 0, auto = false, timer = 0, lastImages = {};
  let note = null, pendingInput = null, inputSelection='', dialogAction = null, changeDraft = null;
  let micAllowed = false, recognizer = null, listening = false;
  let localTake = null;
  const localVoice = () => packet?.windows_voice;
  const state = () => packet?.state;
  const locked = () => !online || busy || !state() || state().ended;
  const signed = code => state().signed.find(row => row.code === code);
  const order = code => state().orders.find(row => row.code === code);
  const lockedSlot = id => state().loaded?.bay === id;
  const known = () => Array.isArray(packet.known) ? packet.known.filter(r=>r && typeof r === 'object') : [];
  const history = () => Array.isArray(packet.history) ? packet.history : [];
  const checks = () => Array.isArray(packet.checks) ? packet.checks : [];
  const lastCheck = ref => [...checks()].reverse().find(c => c.ref === ref);
  const recovered = ref => history().some(r => r.action?.toUpperCase() === 'RECOVER '+ref && r.status === 'actuated');
  const staleCheck = ref => history().some(r => r.action?.toUpperCase() === 'RECOVER '+ref && r.status === 'actuated' && r.step > (lastCheck(ref)?.at_step || 0));
  const matching = r => state().orders.find(o => !signed(o.code) && !o.cancelled && o.kit === r.kit &&
    o.to === r.site && r.at_step > o.since && !state().signed.some(s=>s.ref === r.ref));
  const verified = r => !stations.includes(r.site) || (lastCheck(r.ref)?.observation === 'received' && !staleCheck(r.ref));
  const readTimeout = () => {
    const row = [...history()].reverse().find(h=>h.status === 'timeout' || h.status === 'journal');
    return row?.status === 'timeout' || state().last?.status === 'timeout';
  };


  function statusText(item) {
    const status = item?.status;
    const dict = {
      ready:t('就绪。点选分拣台上的套件，或让助手执行下一步。','Ready. Pick a kit on the arm camera or let the assistant take a step.'),
      unconfirmed:t('没有动作确认，请检查格位后再决定是否重试。','No motion confirmation. Check the slots before retrying.'),
      arm:t('机械臂已完成搬运','Arm transfer complete'),
      cart:t('配送车已到站','Courier arrived'),
      loaded:t('套件已装车','Kit loaded'), unloaded:t('套件已卸回出货格','Kit unloaded'),
      inspection:t('收货台已检查','Receiver checked'), actuated:t('已补推，需再次检查收货台。','Recovery actuated. Inspect the receiver again.'),
      timeout:t('站点没有应答。请先查回执，避免重复发件。','No acknowledgement. Read receipts before retrying.'),
      journal:t('回执台账已更新','Receipt log refreshed'),
      receipt:t('已生成回执','Receipt issued'), posted:t('签单已入账','Signature posted'),
      stale:t('工作台已变化。请按最新画面重新选择。','State changed. Check the new view and choose again.'),
      rejected:t('操作未执行，请核对位置、套件与回执。','Rejected. Check the kit, location and receipt.'),
      finished:t('本班已结束','Shift complete')
    };
    if (item?.ok === false) return t('动作未通过核验。请检查画面。','Action unverified. Check the camera.');
    const extra = [item?.station ? name(item.station) : '', item?.ref, item?.view ? name(item.view) : ''].filter(Boolean);
    return [dict[status] || status || '—', ...extra].join(' · ');
  }

  function notify(zh,en,tone='warn') {
    note = {zh,en,tone};
    renderTop();
  }

  function renderTop() {
    const s = state();
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    document.querySelector('[data-label=workbench]').textContent = t('协作工作台','Operations desk');
    $('shiftTitle').textContent = t('班次工作台','Shift control');
    $('language').textContent = t('EN','中文');
    $('language').setAttribute('aria-label',t('Switch to English','切换到中文'));
    html('help', icon('help')+'<span class="hideMobile">'+t('操作指南','Guide')+'</span>');
    $('help').setAttribute('aria-label',t('操作指南','Guide'));
    $('online').classList.toggle('good',online);
    $('online').textContent = online ? (packet.mode === 'physics' ? t('物理仿真','Physics') : t('逻辑模拟','Logic')) :
      (note ? t('已断开','Offline') : t('连接中','Connecting'));
    $('mode').textContent = s?.ended ? t('已结束','Ended') : auto ? t('自动执行','Auto') : t('手动','Manual');
    $('mode').classList.toggle('auto',auto);
    html('budget',s ? `${t('第','Step ')} <b>${s.step}</b> ${t('步','')} / ${s.step+s.remaining}` : '');
    html('single',icon('step')+t('执行一步','One step'));
    html('autoplay',icon(auto?'pause':'play')+(auto?t('立即接管','Take over'):t('自动执行','Run auto')));
    $('autoplay').className = auto ? 'warning' : 'primary';
    html('finish',icon(s?.ended?'refresh':'finish')+(s?.ended?t('新班次','New shift'):t('结束班次','Finish')));
    $('single').disabled = locked() || auto;
    $('autoplay').disabled = !auto && locked();
    $('finish').disabled = !online || busy || !s;
    const last = s?.last;
    const urgent = last?.ok === false || ['stale','timeout','rejected','unconfirmed','actuated'].includes(last?.status);
    const tone = note?.tone || (urgent ? 'warn' : '');
    const text = note ? t(note.zh,note.en) : busy ? t('正在执行当前动作…','Executing the current action…') :
      s ? statusText(last) : t('正在连接本机模拟器…','Connecting to the local simulator…');
    $('feedback').className = tone;
    const end = online ? (auto ? t('按 Esc 接管','Esc to take over') :
      (s?.ended ? '' : t('按 / 输入指令','Press / for commands'))) : '';
    html('feedback', icon(tone ? 'alert':'info') + '<span>'+e(text)+'</span>' +
      (!online && note ? btn('ui','refresh',t('重新连接','Reconnect'),'inline') : '') +
      `<span class="end">${e(end)}</span>`);
    for (const id of ['orders','ledger','arm','cart','receive']) {
      const title = {orders:t('当前工单','Orders'), ledger:t('回执台账','Receipts'), arm:t('机械臂分拣台','Arm station'),
        cart:t('配送车','Courier'), receive:t('收货台','Receiver')}[id];
      html(id+'Heading',icon(id==='receive'?'camera':id)+title);
    }
    html('dismiss',icon('close'));
    $('dismiss').setAttribute('aria-label',t('关闭','Close'));
    html('prompt',icon('terminal'));
    $('command').placeholder = selected ? t('如「把这个改到西站」','Try “send this to West”') :
      t('输入指令，如「把第一单改到西站」','Type a command, e.g. “W1 to West”');
    $('command').setAttribute('aria-label',t('指令','Command'));
    $('command').disabled = !!s?.ended;
    $('send').disabled = locked() || listening;
    html('send',icon('send')+'<span>'+t('执行','Send')+'</span>');
    $('send').setAttribute('aria-label',t('执行指令','Send command'));
    html('mic', icon('mic')+'<span>'+(listening ? t('松开结束','Release') : micAllowed ? t('按住说话','Hold to talk') : t('语音','Voice'))+'</span>');
    $('mic').classList.toggle('recording',listening);
    $('mic').disabled = !!s?.ended || !s;
    $('mic').setAttribute('aria-label',t('语音输入','Voice input'));
    html('commandNote', listening ? t('正在听取指令，松开后核对文字。','Listening. Review the text after releasing.') :
      s?.ended ? t('可查看本班记录，或开始新班次。','Review this shift or start a new one.') :
      t('试试','Try') + [t('把第一单改到西站','W1 to West'),t('查回执','receipts'),t('回车库','drive dock')]
        .map(sample=>btn('example',sample,e(sample))).join('') + (micAllowed ? t('长按 V 说话','Hold V for voice'):''));
    if (localVoice() && !s.ended) renderLocalVoice();
    html('mobileTabs',['orders','arm','cart','ledger'].map(key =>
      btn('tab',key,icon(key)+name(key),panel===key?'current':'')).join(''));
  }

  function renderOrders() {
    const s=state();
    const qty = s.orders.filter(o=>!o.cancelled && !signed(o.code)).length;
    $('orderCount').textContent = t('待处理 ','Open ')+qty;
    html('orders',s.orders.map(o=>{
      const sign = signed(o.code);
      const evidence = known().find(r=>matching(r)?.code===o.code && verified(r));
      const spot = slots.find(k=>s.slots[k]===o.kit);
      const where = spot || (s.loaded?.kit===o.kit ? t('车上','On cart') : name('unknown'));
      const home = slots.find(k=>s.initial?.[k]===o.kit);
      const origin = home && home!==where ? ' · '+t('原位 ','Home ')+home : '';
      const label = sign ? pill(t('已签 ','Signed ')+sign.ref,'good') : o.cancelled ? pill(t('已取消','Cancelled')) :
        evidence ? pill(t('可签单','Ready to sign'),'good') : pill(t('待处理','Open'));
      return `<article class="ticket ${sign?'done':''} ${o.cancelled?'cancelled':''} ${focused===o.code?'focused':''}">
        <div class="row top"><span class="line"><b class="ref">${e(o.code)}</b><span class="muted">v${e(o.rev)}</span></span>${label}</div>
        <div class="primaryLine">${kit(o.kit)}${icon('arrow')}<strong>${e(name(o.to))}</strong></div>
        <div class="row bottom"><span>${t('当前位置','Location')} · ${e(where+origin)}</span>
          ${sign ? '<span>'+t('第 ','Step ')+sign.at_step+t(' 步','')+'</span>' :
            btn('edit',o.code,icon('edit')+t('改派','Edit'),'inline',locked())}</div>
        ${evidence ? action(`sign ${o.code} ${o.rev} ${evidence.ref}`,icon('check')+t('签单 ','Sign ')+e(evidence.ref),'inline') : ''}
      </article>`;
    }).join(''));
    html('changes',s.changes.slice(-3).reverse().map(c=>`<div><b>${e(c.code)} v${e(c.rev)}</b> · ${t('第 ','Step ')}${c.at_step}${t(' 步','')} · ${c.cancelled?t('取消','Cancelled'):e(name(c.kit))+' → '+e(name(c.dest))}</div>`).join(''));
    html('query',icon('refresh')+t('查回执','Read log'));
    $('query').disabled = locked();
    const rows=known().slice().reverse();
    html('ledger',rows.length ? rows.map(r=>{
      const receipt=s.signed.find(x=>x.ref===r.ref);
      const view=lastCheck(r.ref);
      const site=stations.includes(r.site);
      const at=s.cart.station===r.site;
      const candidate=matching(r);
      const rec = site && view ? `<div class="meta">${t('最近检查','Last check')} · ${e(name(view.observation))} · #${view.at_step}${staleCheck(r.ref)?t(' · 待复核',' · Recheck'):''}</div>`:'';
      return `<article class="receipt"><div class="row"><span class="line"><b class="ref">${e(r.ref)}</b>${kit(r.kit)}${e(name(r.site))}</span><small class="muted">#${r.at_step}</small></div>
        ${rec}<div class="line">${receipt?pill(t('已签 ','Signed ')+receipt.code,'good') :
          (site ? action('inspect '+r.ref,t('检查','Inspect'),'inline',!at) : '') +
          (candidate && verified(r) ? action(`sign ${candidate.code} ${candidate.rev} ${r.ref}`,t('签单 ','Sign ')+e(candidate.code),'primary') : '')}</div></article>`;
    }).join('') : `<div class="empty">${icon('ledger')}<strong>${t('还没有回执','No receipts yet')}</strong>${t('扫码或发件后在这里核对。','Scan or release a sample to get a receipt.')}</div>`);
  }


  function camera(id,url,key,fallback) {
    if (lastImages[id] === key) return;
    lastImages[id] = key;
    const node=$(id);
    node.hidden=true;
    node.removeAttribute('src');
    if (!url) { fallback(false); return; }
    // Replace the old node so an out-of-order event cannot label a different frame.
    const source = node.cloneNode(false);
    node.replaceWith(source);
    source.onload=()=>{
      if (lastImages[id] !== key || !source.isConnected) return;
      source.hidden=false;
      fallback(true);
    };
    source.onerror=()=>{ if (lastImages[id]===key && source.isConnected) fallback(false); };
    source.src = url+'?revision='+state().revision+'&frame='+encodeURIComponent(key);
  }

  function renderRack() {
    const s=state(), phys=packet.mode==='physics', points=packet.points || s.points || {};
    if (selected && (!colors.includes(s.slots[selected]) || lockedSlot(selected))) selected='';
    $('armHint').textContent = s.ended ? t('最终格位','Final slots') :
      selected ? t('已选 ','Selected ')+selected+t('，点空位搬运',' · Choose an empty cell') : t('点套件，再点空位','Pick a kit, then an empty cell');
    $('armFrame').alt=t('分拣台俯视画面','Overhead arm camera');
    $('armFallback').textContent = phys ? t('相机画面暂不可用','Camera unavailable'):'';
    camera('armFrame',phys?'/api/arm.jpg':null,viewEpoch+'-'+packet.mode+'-'+s.revision,ok=>{
      $('armFallback').hidden=ok;
      $('tableView').classList.toggle('schematic',!ok);
      drawPins();
    });
    $('cameraStamp').textContent = phys ? t('俯视','Overhead')+' · #'+s.step : t('格位示意','Slot diagram');
    function cellState(k) {
      const val=s.slots[k];
      const reserved=lockedSlot(k);
      const disabled=locked() || reserved || (!selected && val==null) || (val!=null && !colors.includes(val));
      const style=k===selected?'picked':selected && val==null && !reserved?'ready':'';
      const label=k+' '+(reserved?t('已预留','Reserved'):name(val??'empty'));
      return {val,reserved,disabled,style,label};
    }
    function drawPins(){
      const schematic=$('tableView').classList.contains('schematic');
      $('pins').replaceChildren();
      slots.forEach((k,i)=>{
        const coords=schematic ? [.184 + i%3*.315,.32+Math.floor(i/3)*.405] : points[k];
        if (!coords || !coords.every(Number.isFinite)) return;
        const {val,reserved,disabled,style,label}=cellState(k);
        const pin=document.createElement('button');
        pin.type='button';
        pin.className='pin '+style;
        pin.dataset.slot=k;
        pin.disabled=disabled;
        pin.style.left=coords[0]*100+'%';
        pin.style.top=coords[1]*100+'%';
        pin.title=label;
        pin.setAttribute('aria-label',label);
        pin.setAttribute('aria-pressed',String(k===selected));
        pin.innerHTML=schematic ? `${k}<b>${reserved?t('预留','Held'):kit(val)}</b>` :
          '<span>'+(reserved?t('预留','Held'):style==='picked'?icon('check'):style==='ready'?k:'')+'</span>';
        $('pins').append(pin);
      });
    }
    drawPins();
    html('rack',slots.map(k=>{
      const {val,reserved,disabled,style}=cellState(k);
      return btn('slot',k,`<b>${k}</b>${reserved?pill(t('预留','Held')):kit(val)}`,'cell '+(style==='picked'?'active':style),disabled);
    }).join(''));
    const ready=selected && bays.includes(selected) && !s.loaded && s.cart.station==='dock';
    const goal = s.orders.find(o=>!o.cancelled && !signed(o.code) && slots.includes(o.to) && s.slots[o.to]===o.kit);
    const spot = selected || goal?.to;
    html('armTools',`<span class="small">${selected?t('已选 ','Selected ')+selected:
      t('货架 S1–S4 · 出货格 A / B','Shelf S1–S4 · Bays A / B')}</span><div class="line">${selected?btn('ui','clear',t('取消选择','Clear'),'inline'):''}
      ${spot?action('scan '+spot,icon('scan')+t('扫码 ','Scan ')+spot):''}
      ${ready?action('load '+selected,t('装车 ','Load ')+selected,'primary'):''}</div>`);
  }

  function renderCart() {
    const s=state(), cart=s.cart, cargo=s.loaded, phys=packet.mode==='physics';
    $('cartFrame').alt=t('配送车视图','Courier camera');
    html('cartLocation',pill(name(cart.station),cart.fault?'warn':'good'));
    html('cartFallback',phys?t('配送相机暂不可用','Courier camera unavailable'):
      '<div class="route">'+['West','dock','East'].map(k=>pill(name(k),cart.station===k?'good':'')).join('<span></span>')+'</div>');
    camera('cartFrame',phys?'/api/courier.jpg':null,viewEpoch+'-'+packet.mode+'-'+s.revision,ok=>{ $('cartFallback').hidden=ok; });
    const canLoad=bays.filter(k=>colors.includes(s.slots[k]));
    const atDock=cart.station==='dock';
    const load = cargo ? kit(cargo.kit)+' · '+e(cargo.bay)+' '+action('unload',t('卸货','Unload'),'inline',!atDock) :
      t('空车','Empty cart')+'<span class="line">'+(canLoad.length ?
        canLoad.map(k=>action('load '+k,t('装车 ','Load ')+k,'inline',!atDock)).join(''):
        '<span class="muted">'+t('等待装车','Awaiting kit')+'</span>')+'</span>';
    const moved = Array.isArray(cart.reroutes)?cart.reroutes.length:Number(cart.reroutes)||0;
    html('cart',`<div class="meta"><span>${Number(cart.distance_m??0).toFixed(1)} m</span>
      <span>${t('绕行 ','Reroutes ')}${moved}</span><span>${t('碰撞 ','Contacts ')}${cart.collisions??0}</span></div>
      ${cart.fault?'<div class="alert">'+t('车辆报告异常。请核对位置。','Cart fault. Check its position.')+'</div>':''}
      <div class="loadInfo">${icon('box')}${load}</div>
      <div class="line">${['West','dock','East'].map(k=>action('drive '+k,k==='dock'?t('回车库','To dock'):t('去','To ')+name(k),'',cart.station===k)).join('')}</div>
      ${cargo && stations.includes(cart.station)?action('visit',t('发出一件样品','Release one sample'),'primary',readTimeout()):''}`);
    const visits=known().filter(r=>stations.includes(r.site)).reverse();
    const next=visits.find(r=>r.site===cart.station && !verified(r)) || visits.find(r=>!verified(r)) || visits[0];
    const latest=checks().at(-1);
    const hasView = phys && latest && !staleCheck(latest.ref);
    $('receiverFrame').alt=t('最近一次收货台检查','Most recent receiver inspection');
    $('expandView').setAttribute('aria-label',t('放大画面','Expand image'));
    html('expandView',icon('expand'));
    $('receiverView').hidden=!hasView || $('receiverFrame').hidden;
    camera('receiverFrame',hasView?'/api/receiver.jpg':null,hasView?viewEpoch+'-'+latest.ref+'-'+latest.at_step:'none',ok=>{
      $('receiverView').hidden=!ok;
    });
    html('receiveStatus',latest ? pill(latest.ref+' · '+(staleCheck(latest.ref)?t('待复核','Recheck'):name(latest.observation)),
      !staleCheck(latest.ref) && latest.observation==='received'?'good':'warn') : pill(t('未检查','Unchecked')));
    const hint=latest?`<p>${t('最近检查','Last check')} · ${e(latest.ref)} · #${latest.at_step} · ${e(name(latest.observation))}</p>`:'';
    let content;
    if (readTimeout()) {
      content=`<p>${t('应答超时。先看发件记录，避免重复发出。','Acknowledgement missing. Check the log before retrying.')}</p>`+action('receipts',t('查回执','Read receipts'),'primary');
    } else if (!next) {
      content=`<p>${t('样品发出后，留在分站，凭回执检查收货台。','After releasing a sample, stay at the branch to inspect its receipt.')}</p>`;
    } else {
      const view=lastCheck(next.ref), stale=staleCheck(next.ref);
      const at=cart.station===next.site;
      const pending=!stale && view?.observation==='pending' && !recovered(next.ref);
      const description=verified(next)?t('已核对收货。','Receipt verified.'):pending?t('样品尚未到位，只补推一次。','Sample pending. Recover once.'):
        stale?t('已补推，请重新检查。','Recovery sent. Check again.'):t('发件回执不代表已收到。','Release alone does not confirm arrival.');
      content=`<p>${e(next.ref)} · ${e(name(next.site))} · ${description}</p><div class="line">
        ${at ? action('inspect '+next.ref,icon('camera')+t('检查 ','Inspect ')+e(next.ref),verified(next)?'':'primary') :
          !verified(next)?action('drive '+next.site,t('前往','Go to ')+e(name(next.site))):''}
        ${at && pending?action('recover '+next.ref,t('补推一次','Recover once'),'warning'):''}</div>`;
    }
    html('receiver',hint+content);
  }

  function closeoutReason(r) {
    const reasons = {
      no_actions:t('本班尚未开始。','No actions yet.'),
      signatures:t('还有工单缺签，或签单与当前版本不符。','Check for missing, repeated or outdated signatures.'),
      receipt_link:t('签单与当时可见的回执不符。','A signature lacks a matching receipt at signing.'),
      arrival_evidence:t('签单时缺少收货或补推依据。','Missing arrival or recovery evidence at signing.'),
      unused_receipt:t('有未关联的回执，请核对是否多发。','An unused receipt may mean a duplicate release.'),
      inventory:t('套件还没有全部放对。','Check the final kit locations.'),
      parking:t('请让空车停回车库。','Park the empty cart at dock.'),
      collision:t('本班有碰撞记录。','A collision was recorded.'),
      journal:r.remaining < 2
        ?t('超时未核对，步数不足以查账后结束。','An unresolved timeout remains. No time to read and finish.')
        :t('曾经超时，查一次回执，确认有没有多发。','A request timed out. Read the log to check for duplicates.')
    };
    const refs=[...new Set([...r.unused,...r.unconfirmed])];
    return r.decision==='ready'
      ?t('当前记录齐全，结束后核验实际结果。','The record is complete. Finish to check the physical outcome.')
      :r.blockers.map(k=>reasons[k]).join(' ')+(refs.length?' · '+refs.join(', '):'');
  }

  function renderReview() {
    const r=packet.review;
    const el=$('review');
    el.hidden=!r || r.revision!==state().revision || !r.rules.desk || state().ended;
    if (el.hidden) return;
    el.dataset.verdict=r.decision;
    html('review','<b>'+t('交班前核对','Before finishing')+'</b><span>'+e(closeoutReason(r))+'</span>'+
      (r.decision==='read_receipts'?action('receipts',t('查回执 · 1 步','Read log · 1 step'),'primary'):''));
  }

  function renderHistory() {
    const rows = history().slice().reverse();
    html('eventsHeading',t('操作记录','Activity')+' · '+rows.length+
      (rows[0] ? `<span class="small mono">#${e(rows[0].step)}  ${e(rows[0].action)}</span>`:''));
    html('history',rows.map(r=>`<li><span class="muted">#${e(r.step)}</span><code>${e(r.action)}</code><span>${e(statusText(r))}</span></li>`).join(''));
    const score=packet.score;
    $('summary').hidden=!(state().ended && score);
    if (!$('summary').hidden) {
      const keys={desk:t('签单','Desk'), finished:t('结束','Finish'),inventory:t('库存','Inventory'),
        links:t('回执匹配','Links'),no_cart_collision:t('无碰撞','No collision'),parked:t('停回车库','Parked'),
        received:t('收货','Received'),service:t('发件','Service'),updates:t('变更','Updates')};
      html('summary',`<div class="row wrapRow"><h2>${score.passed?t('班次通过','Shift passed'):t('班次未通过','Shift failed')}</h2>
        <span>${t('已履行 ','Fulfilled ')}${score.fulfilled} / ${score.requested}  ·  ${t('多发 ','Excess ')}${score.excess}  ·  ${t('缺少 ','Missing ')}${score.missing}</span>
        ${btn('ui','reset',t('开始新班次','New shift'),'primary')}</div><ul>${Object.entries(score.checks || {}).map(([k,v])=>'<li>'+pill((v?'✓ ':'× ')+(keys[k]||k),v?'good':'warn')+'</li>').join('')}</ul>`);
    }
  }

  function render(){
    renderTop();
    document.querySelector('.workspace').dataset.panel=panel;
    if (!state()) return;
    renderOrders(); renderRack(); renderCart(); renderReview(); renderHistory();
  }


  // Only one mutation can run at a time. Polls begun before it are discarded.
  let viewEpoch=0;
  async function request(path, body) {
    const opts = {mode:'same-origin',cache:'no-store',redirect:'error'};
    if (body !== undefined) {
      opts.method='POST';
      opts.headers={'Content-Type':'application/json'};
      opts.body=JSON.stringify(body);
    }
    const res=await fetch('/api/'+path,opts);
    if (!res.ok) {
      const err=new Error('HTTP '+res.status);
      err.status=res.status;
      throw err;
    }
    const data=await res.json();
    if (!data?.state || !Number.isInteger(data.state.revision)) throw new Error('Bad state');
    return data;
  }
  function pause() {
    clearTimeout(timer);
    if (!auto) return;
    auto=false;
    renderTop();
    if (busy) notify('已接管。当前一步完成后停止。','Taking over after the current action.','');
  }
  function dismiss() {
    dialogAction=null; changeDraft=null;
    if ($('modal').open) $('modal').close();
  }
  function stale() {
    pause(); dismiss(); selected=''; focused='';
    notify('工作台已更新。请先核对画面，再重新选择。','The desk changed. Review the current view and choose again.');
  }
  function update(data,source) {
    const prev=state();
    const s=data.state;
    const reset=source==='reset' || (prev && (prev.revision>s.revision || (prev.ended && !s.ended)));
    if (reset) {
      viewEpoch++; lastImages={}; pendingInput=null;
      selected=''; focused=''; panel='arm'; $('command').value='';
    }
    const changed=!!prev && (prev.revision!==s.revision || prev.ended!==s.ended || packet.mode!==data.mode);
    if (localTake && (changed || reset || packet.session!==data.session)) cancelLocal();
    const disconnected=!online;
    packet=data; online=true;
    if (source==='poll' && !changed && !disconnected) return;
    if (source==='poll' && changed) { clearMotion(); stale(); }
    else note=null;
    if (s.ended || ['stale','rejected'].includes(s.last?.status) || s.last?.ok===false) pause();
    if (!s.ended && prev && !reset && changed) {
      const status=s.last?.status;
      if (s.changes.length > prev.changes.length) {
        const c=s.changes.at(-1); focused=c.code;
        panel='orders';
        const to=c.cancelled?name('cancel'):name(c.kit)+' → '+name(c.dest);
        if (source!=='poll') notify(c.code+' 已更新到 v'+c.rev+' · '+to,c.code+' updated to v'+c.rev+' · '+to,'');
      } else if (source!=='poll') {
        if (['loaded','cart','actuated','inspection','timeout'].includes(status)) panel='cart';
        if (status==='receipt') panel=stations.includes(s.last.site)?'cart':'ledger';
        if (status==='journal') panel='ledger';
        if (['unloaded','arm','unconfirmed'].includes(status)) panel='arm';
        if (status==='posted') panel='orders';
      }
    }
    render();
  }
  function offline() {
    if (localTake) cancelLocal();
    online=false; pause(); dismiss();
    notify('无法连接本机模拟器。恢复后请核对最近一步，系统不会重发。','Connection lost. Verify the last step after reconnecting. Nothing will be resent.');
    render();
  }
  async function poll() {
    if (polling || busy || auto || document.hidden) return;
    const token=generation;
    polling=true;
    try {
      const data=await request('state');
      if (token===generation) update(data,'poll');
    } catch { if (token===generation) offline(); }
    finally { polling=false; }
  }
  async function post(path,fields={},revision=state()?.revision) {
    if (localTake) cancelLocal();
    if (busy || !online || !state() || (path==='reset')!==!!state().ended) return;
    if (revision!==state().revision) { stale(); render(); return; }
    busy=true; generation++; selected=''; note=null;
    render();
    const body=path==='reset'?fields:{revision,...fields};
    try {
      const data=await request(path,body);
      busy=false;
      update(data,path); showMotion(data);
    } catch (err) {
      busy=false; pause();
      if (err.status>=400 && err.status<500) {
        if (err.status===409 || err.status===412) stale();
        else notify('请求未执行。请检查格位冲突、工单版本和操作条件。','Request rejected. Check slots, order version and preconditions.');
        render();
        await poll();
      } else offline();
    }
    if (auto && !locked() && path==='auto') timer=setTimeout(()=>{ if (auto) post('auto'); },1350);
  }
  function startAuto() {
    if (locked() || auto) return;
    dismiss(); stopMic(true);
    auto=true; post('auto');
  }
  function dialog(title,content,confirm=null) {
    if (localTake) cancelLocal();
    pause();
    $('modalTitle').textContent=title;
    html('modalBody',content);
    dialogAction=confirm;
    if (!$('modal').open) $('modal').showModal();
  }
  function buttons(label,kind='primary',disabled=false) {
    return '<div class="modalActions">'+btn('ui','dismiss',t('返回','Back'))+
      btn('ui','confirm',label,kind,disabled)+'</div>';
  }
  function edit(code,kitKey,dest) {
    pause();
    const o=order(code);
    if (locked() || !o || signed(code)) {
      notify('只能改派尚未签单的工单。','Only unsigned orders may be edited.'); return;
    }
    changeDraft={revision:state().revision,code,kit:kitKey||o.kit,dest:dest||(o.cancelled?'cancel':o.to)};
    drawEdit();
  }
  function drawEdit() {
    const draft=changeDraft, o=order(draft.code);
    const changed=draft.kit!==o.kit || draft.dest!==(o.cancelled?'cancel':o.to);
    const destinations=[...stations,'A','B','S1','S2','S3','S4'];
    const caution=known().some(r=>matching(r)?.code===o.code) || readTimeout();
    dialog(t('改派工单 ','Edit order ')+o.code,
      `<div class="row"><span class="line"><b>v${o.rev}</b> ${kit(o.kit)}${icon('arrow')}${e(name(o.cancelled?'cancel':o.to))}</span>
        ${pill(t('未签单','Unsigned'))}</div>
        <section><h3>${t('套件','Kit')}</h3><div class="grid">${colors.map(k=>btn('kit',k,kit(k),'choice '+(k===draft.kit?'active':''))).join('')}</div></section>
        <section><h3>${t('送至','Destination')}</h3><div class="grid">${destinations.map(k=>btn('place',k,e(name(k)),'place '+(k===draft.dest?'active':''))).join('')}</div></section>
        ${btn('place','cancel',name('cancel'),draft.dest==='cancel'?'danger':'')}
        ${caution?'<div class="alert">'+t('可能已发出样品或生成回执。改派不会撤回已发生的动作。','A sample or receipt may already exist. Editing cannot undo a release.')+'</div>':''}
        ${buttons(t('确认改派','Apply edit'),draft.dest==='cancel'?'danger':'primary',!changed)}`,()=>{
        const {revision,code,kit,dest}=draft;
        post('revise',{code,kit,dest},revision);
      });
    for (const b of $('modalBody').querySelectorAll('[data-kit],[data-place]')) {
      b.setAttribute('aria-pressed', String(b.dataset.kit===draft.kit || b.dataset.place===draft.dest));
    }
  }
  function newShift() {
    if (!state()?.ended || busy) return;
    const tasks=['second-shift','dispatch','swap','stage','mixed','round'];
    dialog(t('选择新班次','Choose a shift'),
      '<p>'+t('开始后，当前页面将切换到新工单。','Starting a shift replaces this view with new orders.')+'</p><div class="tasks">'+
      tasks.map(k=>btn('task',k,icon('orders')+e(name(k)))).join('')+'</div>');
  }


  function guide() {
    const zh=[
      '选套件，再点空位。可在相机或格位表上操作。换位时先借用一处空格。',
      '外送时，先把套件搬到 A 或 B，装车后前往指定分站。随时查看工单是否改派。',
      '每单只发一件样品。如遇超时，先查回执。留在分站，凭回执检查收货台。若显示待推进，补推一次后再检查。',
      '核对收货、工单版本和回执再签单。回车库卸货，外送套件归位。货架和备货任务则在目标格扫码签单。',
      '所有任务完成后，确认空车已停回车库，结束班次查看核验结果。自动执行会包括签单和结束班次，按 Esc 可在当前一步后接管。'
    ];
    const en=[
      'Select a kit, then an empty slot on the camera or rack. Use a free slot to swap kits.',
      'For a delivery, move the kit to A or B, load it and drive to the branch on its order. Watch for edits.',
      'Release one sample per order. If a response times out, read the receipt log first. Inspect at the branch. If pending, recover once and inspect again.',
      'Sign after checking arrival, revision and receipt. Return to dock, unload and restore the kit. For shelf or staging orders, scan and sign at the target slot.',
      'Park empty at the dock. Finish to see the audit. Auto includes signatures and finishing. Press Esc to take over after the current step.'
    ];
    dialog(t('操作指南','Guide'),
      '<ol>'+t(zh,en).map(line=>'<li>'+line+'</li>').join('')+'</ol>'+
      '<p>'+t('按 / 输入指令。可点选套件后说「把这个改到西站」。语音转为文字后需按执行。','Press / to type. Pick a kit and say “send this to West”. Review the transcript before submitting.')+'</p>'+
      '<div class="code">'+t('第一单改到西站 · 第二单改成红色\n把蓝色搬到 A · 装车 A · 去东站\n发出样品 · 查回执 · 检查 R1 · 补推 R1\n回车库 · 卸货 · 扫码 B · 结束班次\n\n','')+
      'revise W1 blue West\nmove S2 A · load A · drive East\nvisit · receipts · inspect R1 · recover R1\nsign W1 2 R1 · drive dock · unload\nscan B · finish</div>'+
      (packet?.instructions?'<details><summary>'+t('完整英文说明','Full simulator instructions')+'</summary><div class="code">'+e(packet.instructions)+'</div></details>':''));
  }

  function chooseSlot(k) {
    if (localTake) cancelLocal();
    pause();
    if (locked() || !slots.includes(k) || lockedSlot(k)) return;
    note=null;
    if (state().slots[k] == null && selected) {
      act('move '+selected+' '+k); return;
    }
    if (!colors.includes(state().slots[k])) return;
    selected=selected===k?'':k;
    const candidates=state().orders.filter(o=>!signed(o.code)&&!o.cancelled && o.kit===state().slots[selected]);
    focused=candidates.length===1?candidates[0].code:'';
    render();
  }
  function act(cmd) {
    pause();
    if (locked()) return;
    const [op,a,b,c]=cmd.split(' '), s=state(), revision=s.revision;
    const send=()=>post('action',{command:cmd},revision);
    const bad=(zh,en)=>notify(zh,en);
    if (op==='sign') {
      const r=known().find(row=>row.ref===c);
      if (!r || matching(r)?.code!==a || String(order(a)?.rev)!==b || !verified(r)) {
        return bad('签单前请核对工单版本和已确认的回执。','Match the order version to a verified receipt before signing.');
      }
      return dialog(t('确认签单','Confirm signature'),
        `<div class="line"><b>${e(a)} v${e(b)}</b>${kit(r.kit)}${icon('arrow')}${e(name(r.site))}</div>
          <p>${e(c)} · ${t('签单后不能再修改这张工单。','A signature prevents further edits to this order.')}</p>`+
          buttons(t('签单','Sign')),send);
    }
    if (op==='finish') {
      const open=s.orders.filter(o=>!o.cancelled&&!signed(o.code)).length;
      return dialog(t('结束当前班次？','Finish this shift?'),
        (packet.review?'<p><b>'+e(closeoutReason(packet.review))+'</b></p>':'')+
        '<p>'+t('未签工单 ','Open orders ')+open+' · '+t('剩余步数 ','Remaining actions ')+s.remaining+'</p><p>'+
        t('结束后将核验本班结果，本轮无法继续操作。','The shift will be graded and no further actions will be possible.')+'</p>'+
        buttons(t('结束并核验','Finish & grade'),open || packet.review?.decision==='hold' ||
          packet.review?.decision==='read_receipts'?'warning':'primary'),send);
    }
    if (op==='move' && (!colors.includes(s.slots[a]) || s.slots[b]!==null || lockedSlot(a) || lockedSlot(b)))
      return bad('请选择有套件的格位和未预留的空位。','Choose an occupied source and a free destination.');
    if (op==='load' && (s.loaded || s.cart.station!=='dock' || !colors.includes(s.slots[a])))
      return bad('装车时需要空车停在车库，出货格有套件。','Load an occupied bay onto an empty cart at the dock.');
    if (op==='unload' && (!s.loaded || s.cart.station!=='dock'))
      return bad('请将载货车开回车库再卸货。','Return the loaded cart to the dock before unloading.');
    if (op==='inspect' || op==='recover') {
      const r=known().find(row=>row.ref===a);
      if (!r || !stations.includes(r.site) || s.cart.station!==r.site)
        return bad('请用已知回执，在对应的分站操作。','Use a known receipt at its branch.');
      if (op==='recover' && (lastCheck(a)?.observation!=='pending' || recovered(a)))
        return bad('先检查收货台。仅待推进时能补推一次。','Inspect first. Recover a pending sample only once.');
    }
    if (op==='visit' || op==='scan') {
      if (readTimeout()) return bad('上次应答超时。请先查回执。','Read the receipt log before retrying a timed-out request.');
      const site=op==='visit'?s.cart.station:a;
      const color=op==='visit'?s.loaded?.kit:s.slots[a];
      if (!colors.includes(color) || (op==='visit' && !stations.includes(site)) || lockedSlot(site))
        return bad('请先核对套件与站点。','Check the kit and location first.');
      const pending=s.orders.filter(o=>!o.cancelled&&!signed(o.code)&&o.to===site&&o.kit===color);
      const exists=known().some(r=>r.site===site && r.kit===color && matching(r));
      if (!pending.length || exists) {
        return dialog(t('确认额外操作','Review extra action'),
          '<div class="line">'+kit(color)+icon('arrow')+e(name(site))+'</div><p>'+
          t('未找到匹配的待办工单，或该任务已有回执。继续可能产生多余记录。','No matching open order was found, or a receipt already exists. Continuing may create an extra record.')+
          '</p>'+buttons(t('仍然执行','Continue'),'warning'),send);
      }
    }
    send();
  }

  const firstOnly = values => values.length===1 ? values[0]:null;
  // Parse a small, public vocabulary. Unknown or ambiguous phrases never issue commands.
  function interpret(raw) {
    const rawText=raw.normalize('NFKC').trim().toLowerCase()
      .replace(/[零一二两三四五六七八九]/g,n=>'01223456789'['零一二两三四五六七八九'.indexOf(n)])
      .replace(/[，。！?？、,.!]+/g,' ').replace(/\s+/g,' ').trim();
    if (!rawText || rawText.length>80) return;
    const words=rawText.split(' ');
    if (/^(?:move (?:s[1-4]|[ab]) (?:s[1-4]|[ab])|load [ab]|drive (?:dock|east|west)|visit|(?:inspect|recover) r\d{1,4}|unload|scan (?:s[1-4]|[ab])|receipts|sign w\d{1,4} \d{1,4} r\d{1,4}|finish)$/.test(rawText)) {
      const [cmd,...args]=words;
      return {cmd:[cmd,...args.map(str=>cmd==='drive'?(str==='dock'?'dock':str[0].toUpperCase()+str.slice(1)):str.toUpperCase())].join(' ')};
    }
    const text=rawText.replace(/\s/g,'').replace(/^请(?:帮我)?/,'')
      .replace(/艾斯/g,'s').replace(/(\d)号货架/g,'s$1').replace(/货架(\d)/g,'s$1')
      .replace(/([abs]\d?)(?:号)?[格台]/g,'$1').replace(/(?:工单|订单)(\d+)/g,'w$1')
      .replace(/第?(\d+)(?:号)?(?:工单|订单|单)/g,'w$1').replace(/(?:回执)(\d+)/g,'r$1');
    const fixed={
      '查回执':'receipts','查看回执':'receipts','查询回执':'receipts','核对回执':'receipts',
      '卸载':'unload','卸货':'unload','卸车':'unload','发件':'visit','发出样品':'visit','发出1件样品':'visit','配送样品':'visit',
      '回车库':'drive dock','返回车库':'drive dock','开回车库':'drive dock','返航':'drive dock',
      '结束班次':'finish','结束本班':'finish','结束工作':'finish'
    };
    if (Object.hasOwn(fixed,text)) return {cmd:fixed[text]};
    if (/^(?:自动执行|开始自动|auto)$/.test(text)) return {ui:'auto'};
    if (/^(?:暂停|接管|停止|pause|stop)$/.test(text)) return {ui:'pause'};
    if (/^(?:执行1步|下1步|step)$/.test(text)) return {ui:'step'};
    let result=text.match(/^(?:前往|去|开往|驶往|开到|开车去)(东|西)站$/);
    if (result) return {cmd:'drive '+(result[1]==='东'?'East':'West')};
    result=text.match(/^(检查|查看|核对|补推|推进)(?:收货台)?(?:1次)?(r\d{1,4})?$/);
    if (result) {
      const ref=result[2]?.toUpperCase()||firstOnly(known().filter(r=>stations.includes(r.site)&&r.site===state().cart.station&&!verified(r)))?.ref;
      if (ref) return {cmd:(['补推','推进'].includes(result[1])?'recover ':'inspect ')+ref};
      return;
    }
    result=text.match(/^(?:装车([ab])|(?:把)?([ab])装车|装车)$/);
    if (result) {
      const bay=(result[1]||result[2])?.toUpperCase()||selected||firstOnly(bays.filter(k=>colors.includes(state().slots[k])));
      if (bays.includes(bay)) return {cmd:'load '+bay};
      return;
    }
    result=text.match(/^(?:扫描|扫码)(s[1-4]|[ab])?$/);
    if (result && (result[1] || selected)) return {cmd:'scan '+(result[1]?.toUpperCase()||selected)};
    const colorToken=key=>({红:'red',蓝:'blue',绿:'green',黄:'yellow'})[key?.[0]]||key;
    result=text.match(/^(?:把|将|move)?(s[1-4]|[ab]|[蓝红绿黄]色?(?:套件)?|red|blue|green|yellow|这个|它|this)(?:搬到|移动到|移到|搬去|放到|放在|to)(s[1-4]|[ab])$/);
    if (result) {
      const k=colorToken(result[1]);
      const src=colors.includes(k) ? firstOnly(slots.filter(s=>state().slots[s]===k)) :
        ['这个','它','this'].includes(k)?selected:k.toUpperCase();
      return src ? {cmd:'move '+src+' '+result[2].toUpperCase()} : undefined;
    }
    const tail=text.replace(/^(?:把|将|revise|edit|send)/,'')
      .replace(/^取消(w\d+)$/,'$1取消').replace(/^cancel(w\d+)$/,'$1cancel');
    result=tail.match(/^(w\d{1,4}|这个|它|this|[蓝红绿黄]色?(?:套件)?|red|blue|green|yellow)(?:改派|改为|改成|改|换成|调整为)?([蓝红绿黄]色?(?:套件)?|red|blue|green|yellow)?(?:送至|送到|送往|送|发往|去|到|至|to)?(东站|西站|east|west|s[1-4]|[ab]|取消|cancel)?$/);
    if (!result || !(result[2] || result[3])) return;
    const subject=result[1], color=colorToken(result[2]), goal=result[3];
    const prevColor=['这个','它','this'].includes(subject)?state().slots[selected]:colorToken(subject);
    const id=subject.startsWith('w')?subject.toUpperCase():
      firstOnly(state().orders.filter(o=>!o.cancelled&&!signed(o.code)&&o.kit===prevColor))?.code;
    if (!id || !order(id)) return;
    const dest=goal && ({东站:'East',西站:'West',east:'East',west:'West',取消:'cancel',cancel:'cancel'}[goal]||goal.toUpperCase());
    return {id,color,dest};
  }


  function beginInput() {
    if (localTake) cancelLocal();
    pause();
    if (!$('command').value || pendingInput==null) {
      pendingInput=state()?.revision; inputSelection=selected;
    }
  }
  function submit(event) {
    event.preventDefault();
    const input=$('command');
    if (!state() || !input.value.trim()) return;
    pause();
    if (locked() || listening) return;
    const changedPoint=/(这个|它|\bthis\b)/i.test(input.value) && inputSelection!==selected;
    if ((pendingInput!=null && pendingInput!==state().revision) || changedPoint) {
      pendingInput=state().revision; inputSelection=selected;
      notify('输入期间工作台已变化。请核对内容和格位，再按执行。','The desk changed during entry. Review the text and slots before resubmitting.');
      return;
    }
    const parsed=interpret(input.value);
    if (!parsed) {
      notify('没能确定唯一操作。请指明工单、套件或回执编号，或查看操作指南。','Could not resolve a single action. Specify an order, kit or receipt, or see the guide.');
      return;
    }
    pendingInput=null; input.value=''; input.blur();
    if (parsed.cmd) return act(parsed.cmd);
    if (parsed.id) return edit(parsed.id,parsed.color,parsed.dest);
    if (parsed.ui==='step') return post('auto');
    if (parsed.ui==='auto') return startAuto();
    if (parsed.ui==='pause') return notify('已切换至手动。','Switched to manual.','');
  }
  const Speech=window.SpeechRecognition || window.webkitSpeechRecognition;
  function renderLocalVoice() {
    const local = localVoice();
    const phase = localTake?.phase;
    const available = local.languages.includes(lang);
    $('mic').disabled = !available || (!!phase && !['wait','hold'].includes(phase));
    $('mic').classList.toggle('recording', phase==='hold');
    $('mic').setAttribute('aria-label', t('Windows 本地语音输入','Windows local voice input'));
    html('mic',icon('mic')+'<span>'+(phase==='hold' ? t('松开结束','Release') :
      phase==='wait' ? t('稍候','Wait') : micAllowed ? t('按住说话','Hold to talk') : t('本地语音','Local voice'))+'</span>');
    const status = {
      wait:t('保持按住，允许麦克风，等待“正在听取”提示。','Keep holding. Allow the microphone and wait for “Listening”.'),
      hold:t('正在听取 · 最长 8 秒 · 松开识别 · Esc 取消','Listening · 8 s max · Release to transcribe · Esc cancels'),
      sample:t('正在播放本机合成示例 · 未使用麦克风 · Esc 取消','Playing a local synthetic example · No mic · Esc cancels'),
      decode:t('Windows 正在本机识别 · Esc 取消','Transcribing on this PC · Esc cancels')
    };
    if (phase) return html('commandNote', status[phase]);
    if (!available) return html('commandNote',t('未安装 Windows 中文桌面识别器，请切换语言或直接输入。',
      'Windows desktop speech is unavailable in English. Switch language or type.'));
    const examples = local.samples.includes(lang) ? t('选套件，试听合成示例','Pick a kit, try a synthetic voice')+
      btn('sample','west',t('▶ 送西站','▶ To West'))+btn('sample','east',t('▶ 送东站','▶ To East')) : '';
    html('commandNote',examples+t('OpenSkydive · 仅本机 · 核对后再执行',
      'OpenSkydive · On this PC · Review before sending')+(micAllowed?t(' · 按住 V',' · Hold V'):''));
  }
  function cancelLocal() {
    const job=localTake;
    if (!job) return;
    localTake=null; listening=false;
    clearTimeout(job.timer);
    job.controller.abort();
    if (job.ctx && job.ctx.state!=='closed') job.ctx.close().catch(()=>{});
    renderTop();
  }
  async function startLocal(key, source) {
    if (localTake || locked() || document.hidden || $('modal').open || !localVoice()?.languages.includes(lang)) return;
    if (key ? !localVoice().samples.includes(lang) : !micAllowed) return;
    pause();
    const job={controller:new AbortController(), phase:key?'sample':'wait', source,
      slot:selected, revision:state().revision, session:packet.session, draft:$('command').value};
    localTake=job; listening=true; note=null; renderTop();
    job.timer=setTimeout(()=>{ if (job===localTake) cancelLocal(); }, 35000);
    try {
      // The Web Audio graph performs hardware-rate to 16 kHz resampling before the worklet.
      job.ctx=new AudioContext({sampleRate:16000});
      await job.ctx.resume();
      const {transcribe}=await import('/windows-voice.js');
      const result=await transcribe(job.ctx,lang,key,job.controller.signal,release=>{
        job.phase='hold'; job.release=release; renderTop();
      },()=>{ job.phase='decode'; renderTop(); });
      if (job!==localTake || locked() || job.slot!==selected || job.revision!==state().revision ||
          job.session!==packet.session || job.draft!==$('command').value || $('modal').open) return;
      if (!result.text) return notify('没有识别出单条支持的指令，请重试或直接输入。',
        'No single supported command recognized. Retry or type.');
      pendingInput=job.revision; inputSelection=job.slot;
      $('command').value=result.text;
      notify('请核对识别文字和格位，再按执行。','Review the transcript and slot before submitting.','');
    } catch (err) {
      if (job!==localTake) return;
      if (err.name==='NotAllowedError' && !key) micAllowed=false;
      if (err.message==='limit' || err.message==='length')
        notify('请按住说出一句话，时长 0.2 到 8 秒。','Hold to speak one phrase, 0.2 to 8 seconds.');
      else notify('本地语音不可用。请检查授权或直接输入。','Local voice unavailable. Check permissions or type.');
    } finally {
      if (job===localTake) cancelLocal();
    }
  }
  function enableMic() {
    if (!packet) return;
    pause();
    const heading=t('语音输入','Voice input');
    if (localVoice()) {
      if (!localVoice().languages.includes(lang)) return;
      return dialog(t('Windows 本地语音','Windows local voice'),
        '<p>'+t('本页启用后，按住语音键或 V 并授权。看到“正在听取”后说一句，松开结束，最长 8 秒。',
          'After enabling, hold the mic button or V and allow access. Speak when “Listening” appears. Release within 8 seconds.')+
        '</p><p>'+t('录音只交给这台电脑的 OpenSkydive 识别，不保存。识别可能出错，文字将替换草稿，核对后再按执行。Esc 取消。',
          'OpenSkydive processes the audio on this PC without saving it. Speech can be misheard. Review the replacement draft before sending. Esc cancels.')+
        '</p>'+buttons(t('本页启用','Enable for this page')),()=>{
          micAllowed=true;
          notify('按住语音键或 V 说话，松开后核对文字。','Hold the mic or V. Review the draft after release.','');
        });
    }
    if (!Speech) return dialog(heading,'<p>'+t('此浏览器没有提供语音识别。可直接输入指令，或使用系统的听写功能。','Speech recognition is unavailable in this browser. Type a command or use system dictation.')+'</p>');
    dialog(heading,'<p>'+t('此功能使用浏览器的语音识别。浏览器可能将音频发送给在线语音服务。此页面不保存录音。','This uses browser speech recognition. Your browser may send audio to an online speech service. This page does not store recordings.')+
      '</p><p>'+t('允许后，按住语音键或 V 说话，松开结束。语音会替换输入框的内容，核对后再按执行。','After enabling, hold the mic button or V to speak. Release to stop. Speech replaces the draft. Review the text before submitting.')+'</p>'+
      buttons(t('本页启用','Enable for this page')),()=>{
        micAllowed=true;
        notify('语音已启用。按住语音键或 V 说话。','Voice enabled. Hold the mic button or V to talk.','');
      });
  }
  function startMic(source) {
    if (localVoice()) return startLocal('',source);
    if (!micAllowed || !Speech || recognizer || state()?.ended || $('modal').open || document.hidden) return;
    pause(); pendingInput=state()?.revision; inputSelection=selected;
    let speech;
    const done=()=>{
      if (recognizer!==speech) return;
      recognizer=null; listening=false; renderTop();
    };
    try {
      speech=new Speech(); recognizer=speech;
      speech.lang=lang==='zh'?'zh-CN':'en-US';
      speech.continuous=false; speech.interimResults=true; speech.maxAlternatives=1;
      speech.onresult=event=>{
        if (recognizer!==speech) return;
        const text=Array.from(event.results,entry=>entry[0].transcript).join(' ').trim();
        if (text) $('command').value=text.slice(0,120);
        if (event.results[event.results.length-1].isFinal) {
          notify('请核对识别文字，再按执行。','Review the transcript before submitting.','');
        }
      };
      speech.onerror=event=>{
        if (recognizer!==speech) return;
        done();
        if (event.error==='not-allowed' || event.error==='service-not-allowed') micAllowed=false;
        if (event.error!=='aborted') notify('无法使用本次语音识别。请检查网络与浏览器授权，或直接输入。','Speech recognition failed. Check permissions and connectivity, or type instead.');
      };
      speech.onend=done;
      note=null; listening=true; renderTop();
      speech.start();
    } catch {
      recognizer=null; listening=false;
      notify('语音启动失败，请直接输入。','Voice could not start. Type a command instead.');
    }
  }
  function stopMic(cancel=false,source) {
    if (localTake) {
      if (source!=null && localTake.source!==source) return;
      if (cancel || localTake.phase==='wait') return cancelLocal();
      if (localTake.phase==='hold') {
        localTake.phase='decode'; localTake.release(); renderTop();
      }
      return;
    }
    const speech=recognizer;
    if (!speech) return;
    if (cancel) { recognizer=null; listening=false; renderTop(); }
    try { if (cancel) speech.abort(); else speech.stop(); }
    catch { recognizer=null; listening=false; renderTop(); }
  }
  $('mic').addEventListener('pointerdown',event=>{
    if (!micAllowed || event.button!==0 || (localVoice() && (!event.isTrusted || !event.isPrimary || localTake))) return;
    event.preventDefault();
    $('mic').setPointerCapture(event.pointerId);
    startMic(event.pointerId);
  });
  $('mic').addEventListener('pointerup',event=>stopMic(false,event.pointerId));
  $('mic').addEventListener('pointercancel',event=>stopMic(true,event.pointerId));
  $('mic').addEventListener('lostpointercapture',event=>{
    if (localTake && ['hold','wait'].includes(localTake.phase)) stopMic(true,event.pointerId);
  });
  $('mic').addEventListener('contextmenu',event=>event.preventDefault());
  $('mic').addEventListener('click',event=>{
    if (!micAllowed) enableMic();
    else if (event.detail===0) notify('按住 V 说话，松开结束。','Hold V to speak and release to stop.','');
  });
  $('commandForm').addEventListener('submit',submit);
  $('command').addEventListener('focus',beginInput);
  $('command').addEventListener('input',beginInput);
  $('modal').addEventListener('cancel',()=>{ changeDraft=null; dialogAction=null; });
  $('dismiss').addEventListener('click',dismiss);
  $('help').addEventListener('click',guide);
  $('language').addEventListener('click',()=>{
    stopMic(true); lang=lang==='zh'?'en':'zh'; render();
  });
  $('autoplay').addEventListener('click',()=>auto?pause():startAuto());
  $('single').addEventListener('click',()=>{ pause(); post('auto'); });
  $('finish').addEventListener('click',()=>state()?.ended?newShift():act('finish'));
  $('query').addEventListener('click',()=>act('receipts'));
  $('expandView').addEventListener('click',()=>{
    if (!$('receiverView').hidden && $('receiverFrame').src) {
      dialog(t('收货台检查','Receiver inspection'),
        '<img class="receiverPhoto" alt="'+e($('receiverFrame').alt)+'" src="'+e($('receiverFrame').src)+'">');
    }
  });
  document.addEventListener('click',event=>{
    const b=event.target.closest('button');
    if (!b || b.disabled) return;
    const d=b.dataset;
    if (d.cmd) act(d.cmd);
    else if (d.tab) { panel=d.tab; render(); }
    else if (d.slot) chooseSlot(d.slot);
    else if (d.sample && event.isTrusted) startLocal(d.sample,'sample');
    else if (d.edit) edit(d.edit);
    else if (d.example) {
      pause();
      $('command').value=d.example; pendingInput=state()?.revision; inputSelection=selected; $('command').focus(); $('command').select();
    } else if (d.ui==='clear') { if (localTake) cancelLocal(); selected=''; focused=''; render(); }
    else if (d.ui==='refresh') poll();
    else if (d.ui==='reset') newShift();
    else if (d.ui==='dismiss') dismiss();
    else if (d.ui==='confirm' && dialogAction) {
      const callback=dialogAction; dismiss(); callback();
    } else if (changeDraft && (d.kit || d.place)) {
      if (d.kit) changeDraft.kit=d.kit; else changeDraft.dest=d.place;
      drawEdit();
      const key=d.kit?'kit':'place';
      $('modalBody').querySelector('[data-'+key+'="'+d[key]+'"]')?.focus();
    } else if (d.task && state()?.ended) {
      dismiss(); post('reset',{task:d.task});
    }
  });
  document.addEventListener('keydown',event=>{
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey || $('modal').open) return;
    if (event.key==='Escape') {
      pause(); stopMic(true); selected=''; focused=''; $('command').blur(); render(); return;
    }
    if (event.target===$('command') || event.repeat) return;
    if (event.key==='/') { event.preventDefault(); $('command').focus(); }
    if (event.code==='KeyV') {
      if (localVoice() && !event.isTrusted) return;
      event.preventDefault();
      if (micAllowed) startMic('key'); else enableMic();
    }
  });
  document.addEventListener('keyup',event=>{ if (event.code==='KeyV') stopMic(false,'key'); });
  window.addEventListener('pagehide',()=>{ if (localTake) cancelLocal(); });
  window.addEventListener('blur',()=>stopMic(true));
  document.addEventListener('visibilitychange',()=>{
    if (document.hidden) { stopMic(true); pause(); }
    else poll();
  });
  render(); poll();
  setInterval(poll,2200);
})();
