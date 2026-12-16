// Snapshot results appear immediately. Short optional previews never gate input.
let motionTicket = 0;
function clearMotion(){
  ++motionTicket;
  document.querySelectorAll('.actionReplay').forEach(x=>x.remove());
}
async function showMotion(data) {
  clearMotion();
  if (!data.motion || document.hidden || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const key = motionTicket;
  try {
    const x = await (await fetch('/api/motion?revision='+data.state.revision,{cache:'no-store'})).json();
    if (!x.frames?.length || key!==motionTicket || x.revision!==data.state.revision) return;
    const frames=x.frames.map(src=>{const img=new Image();img.src='data:image/jpeg;base64,'+src;return img;});
    await Promise.all(frames.map(i=>i.decode()));
    if (key!==motionTicket) return;
    const pane=document.createElement('div'), title=document.createElement('span');
    pane.className='actionReplay';pane.setAttribute('aria-hidden','true');
    const lang=document.documentElement.lang;
    title.textContent=(lang.startsWith('zh')?'加速回放':'Accelerated replay')+' · '+x.step;
    const target=x.view==='arm'?document.querySelector('#tableView'):document.querySelector('.travelFrame');
    target.appendChild(pane);pane.append(frames[0],title);
    const started=performance.now();
    let idx=0;
    function tick(now){
      const next=Math.max(0,Math.floor((now-started)/55));
      if (key!==motionTicket || next>=frames.length || document.hidden){
        pane.remove();return;
      }
      if (idx!==next){frames[idx].replaceWith(frames[next]);idx=next;}
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }catch{ /* Keep the live camera and controls usable without a preview. */ }
}
document.querySelector('#tableView').addEventListener('pointerdown',clearMotion,{capture:true});
