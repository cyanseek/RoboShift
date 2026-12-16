(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const db = window.SHIFTS;
  const t = (zh,en) => document.documentElement.lang === 'zh-CN' ? zh : en;
  const fmt = n => n.toLocaleString('en-US');
  const link = document.querySelector('a.language');
  const keys = ['target','part','robot'];
  const film = $('demo');
  const query = new URLSearchParams(location.search);
  const start = Number(query.get('t'));
  function save(second, jump=false) {
    const addr = new URL(location.href);
    addr.search = '';
    if (jump) addr.hash = '';
    keys.forEach(id => {
      if ($(id).selectedIndex) addr.searchParams.set(id,$(id).value);
    });
    if (second>0 && second<12) addr.searchParams.set('t',second.toFixed(1));
    const other = new URL(link.getAttribute('href'),addr);
    other.search = addr.search;
    other.hash = addr.hash;
    link.href = other.href;
    try {history.replaceState(null,'',addr);} catch {}
  }
  function report() {
    const key = $('part').value+'/'+$('target').value;
    const data = db.policies[key];
    const [n,eligible] = data.desk;
    const verified = $('target').value === 'verified';
    $('population').textContent = verified
      ? t(n+' 班中 '+eligible+' 班完成且签单时证据齐全。',eligible+' of '+n+' shifts finished with evidence at signing.')
      : t(n+' 班中 '+eligible+' 班通过终态验收。',eligible+' of '+n+' shifts passed the outcome audit.');
    document.querySelectorAll('tr[data-rule]').forEach(row=>{
      const [,,yes,,error,held,reads] = data[row.dataset.rule];
      [yes,error,held,reads].forEach((v,i)=>row.cells[i+1].textContent = fmt(v));
    });
    const r = db.robots[$('robot').value];
    for (const k of ['decided','any_full']) {
      const ratio = r.winner_full / r[k];
      $(k).querySelector('strong').textContent = (100*ratio).toFixed(2)+'%';
      $(k).querySelector('span').textContent = fmt(r.winner_full)+' / '+fmt(r[k]);
      $(k).querySelector('i').style.width = ratio*100+'%';
    }
    const a = fmt(r.cells.neither), b = fmt(r.cells.winner_only+r.cells.loser_only), c = fmt(r.cells.winner_only);
    $('neither').textContent = t(a+' 对双方都没完成。仅一方满分的 '+b+' 对里，满分方赢了 '+c+' 对。',
      'Neither finished in '+a+' pairs. Where only one finished, that robot won '+c+' of '+b+'.');
  }
  for (const k of keys) {
    if ([...$(k).options].some(o=>o.value===query.get(k))) $(k).value=query.get(k);
    $(k).onchange = () => {report(); save();};
  }
  report();
  ['controls','robots','jumps'].forEach(id=>$(id).hidden=false);
  document.querySelectorAll('#jumps button').forEach(b=>b.onclick=()=>{
    film.currentTime=Number(b.dataset.time);
    save(film.currentTime,true);
    film.play().catch(()=>{});
  });
  const set = start>0 && start<12;
  if(set) film.currentTime=start;
  const shareTime = () => location.hash ? 0 : Math.floor(film.currentTime*10)/10;
  save(set?start:0);
  window.addEventListener('hashchange',()=>save());
  film.addEventListener('play',()=>{
    if(location.hash) save(film.currentTime,true);
  });
  $('share').onclick=async()=>{
    film.pause(); save(shareTime());
    const button=$('share'), old=t('复制链接','Copy link')+' ↗';
    try {
      await navigator.clipboard.writeText(location.href);
      button.textContent=t('已复制','Copied');
      setTimeout(()=>button.textContent=old,1800);
    } catch { window.prompt(t('复制当前网址','Copy this page URL'),location.href); }
  };
  link.addEventListener('click',()=>save(shareTime()));
  if(!set && !location.hash && !matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData) {
    film.play().catch(()=>{});
  }
})();
