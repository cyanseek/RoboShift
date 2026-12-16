// Run from the checkout with Node 20+, playwright-core and its headless Chromium.
// This test never asks for a real device. It passes a Windows TTS WAV to Chromium's fake device.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {once} = require('node:events');
const {chromium} = require('playwright-core');
const root = path.resolve(__dirname, '../..');
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'roboshift-check-'));
const python = process.env.DESK_PYTHON || 'python';
const mode = process.env.VOICE_MODE || 'logic';
const headers = {'Content-Type':'application/octet-stream', 'X-Voice-Language':'zh'};
const report = {mode, layout:0, task:'second-shift', microphone:'Chromium fake device, Windows TTS only',
  drafts:[], guards:{}, audioRequests:[], otherPOST:[], browserErrors:[], external:[]};
const shot = async name => {
  if (process.env.VOICE_SHOTS) await page.screenshot({path:path.join(process.env.VOICE_SHOTS,name+'.png')});
};
const services = [];
let browser, page;
const sleep = ms => new Promise(r=>setTimeout(r,ms));

async function server(enabled) {
  const child = spawn(python, ['-B','-X','utf8','-m','roboshift','desk','--mode',mode,'--lang','zh',
    '--layout','0','--task','second-shift',...(enabled?['--windows-voice']:[])],
    {cwd:root, stdio:['ignore','pipe','inherit'], windowsHide:true,
     env:{...process.env, TEMP:temp, TMP:temp, OMP_NUM_THREADS:'1', OPENBLAS_NUM_THREADS:'1', MKL_NUM_THREADS:'1'}});
  const lines = createInterface({input:child.stdout});
  const item = {child};
  services.push(item);
  const [line] = await Promise.race([
    once(lines,'line'), once(child,'exit').then(()=>{throw new Error('desk startup failed');}),
    new Promise((_,reject)=>setTimeout(()=>reject(new Error('desk startup timed out')),45000).unref())
  ]);
  lines.close();
  const url = new URL(line);
  assert.equal(url.hostname,'127.0.0.1');
  assert.equal(url.protocol,'http:');
  item.origin=url.origin;
  return url.origin;
}

async function stop({child,origin}) {
  if (child.exitCode!==null) return;
  const exited = once(child,'exit');
  if (origin) {
    try {
      await fetch(origin+'/api/quit', {method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},
        body:'{}', signal:AbortSignal.timeout(3000)});
    } catch {}
  }
  if (!origin || !await Promise.race([exited, sleep(2500).then(()=>false)])) child.kill();
  await exited;
}

function wave(pcm) {
  // Only this synthetic fixture is written, inside an isolated temporary test folder.
  const data = Buffer.concat([Buffer.alloc(12800), pcm, Buffer.alloc(288000)]);
  const wav=Buffer.alloc(44);
  wav.write('RIFF'); wav.writeUInt32LE(data.length+36,4); wav.write('WAVEfmt ',8);
  wav.writeUInt32LE(16,16); wav.writeUInt16LE(1,20); wav.writeUInt16LE(1,22);
  wav.writeUInt32LE(16000,24); wav.writeUInt32LE(32000,28);
  wav.writeUInt16LE(2,32); wav.writeUInt16LE(16,34);
  wav.write('data',36); wav.writeUInt32LE(data.length,40);
  const file = path.join(temp,'synthetic.wav');
  fs.writeFileSync(file,Buffer.concat([wav,data]));
  return file;
}

function checkPost(origin, pathname, overrides={}, body=Buffer.alloc(0)) {
  const h={...headers,Origin:origin,'Content-Length':String(body.length),...overrides};
  for (const k of Object.keys(h)) if (h[k]===null) delete h[k];
  return new Promise((resolve,reject)=>{
    const req=http.request(origin+pathname,{method:'POST',headers:h,timeout:15000},res=>{
      const parts=[];
      res.on('data',b=>parts.push(b));
      res.on('end',()=>resolve({status:res.statusCode, body:Buffer.concat(parts)}));
    });
    req.on('error',reject);
    req.on('timeout',()=>req.destroy(new Error('request timeout')));
    req.end(body);
  });
}

async function main() {
  const origin=await server(true);
  const ordinary=await server(false);
  const state=async base=>(await fetch(base+'/api/state')).json();
  const first=await state(origin);
  report.voice=first.windows_voice;
  assert(report.voice.samples.includes('zh'), 'Chinese desktop recognition and TTS are required by this test');
  assert(!('windows_voice' in await state(ordinary)));
  const samplePath='/api/voice/sample', voicePath='/api/voice';
  const sample=async key=>checkPost(origin,samplePath,{'X-Voice-Sample':key});
  const pcm=await sample('west');
  assert.equal(pcm.status,200);
  assert(pcm.body.length>=6400 && pcm.body.length<=256000);
  const fake=wave(pcm.body);
  for (const [id,base,route,params,expected] of [
    ['disabled',ordinary,voicePath,{},404],
    ['foreignOrigin',origin,voicePath,{Origin:'http://untrusted.invalid'},403],
    ['missingOrigin',origin,voicePath,{Origin:null},403],
    ['badHost',origin,voicePath,{Host:'localhost'},403],
    ['badType',origin,voicePath,{'Content-Type':'audio/wav'},415],
    ['encoded',origin,voicePath,{'Content-Encoding':'gzip'},415],
    ['badLanguage',origin,voicePath,{'X-Voice-Language':'bad'},400],
    ['badSample',origin,samplePath,{'X-Voice-Sample':'other'},400],
    ['empty',origin,voicePath,{},413],
    ['short',origin,voicePath,{'Content-Length':'6398'},413],
    ['odd',origin,voicePath,{'Content-Length':'6401'},413],
    ['oversize',origin,voicePath,{'Content-Length':'256002'},413],
    ['notPCM',origin,voicePath,{'X-Voice-Sample':'east'},413]
  ]) {
    const res=await checkPost(base,route,params);
    assert.equal(res.status,expected,id);
    report.guards[id]=res.status;
  }
  const silence=await checkPost(origin,voicePath,{},Buffer.alloc(256000));
  assert.equal(silence.status,200);
  assert.deepEqual(JSON.parse(silence.body), {text:'',confidence:0});
  report.guards.silence='no draft';

  browser=await chromium.launch({headless:true,executablePath:process.env.TEST_HEADLESS||undefined,
    env:{...process.env, TEMP:temp, TMP:temp},args:[
      '--mute-audio','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream',
      '--use-file-for-fake-audio-capture='+fake,'--disable-background-networking','--disable-component-update',
      '--disable-gpu','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'
    ]});
  const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});
  await context.route('**/*',route=>{
    const req=route.request(), url=new URL(req.url());
    if (![origin,ordinary].includes(url.origin)) {
      report.external.push(url.origin);
      return route.abort();
    }
    if (req.method()==='POST') {
      if (url.pathname===voicePath || url.pathname===samplePath)
        report.audioRequests.push({path:url.pathname,bytes:req.postDataBuffer()?.length||0});
      else report.otherPOST.push(url.pathname);
    }
    return route.continue();
  });
  await context.addInitScript(()=>{
    // Observe calls and track lifetime, preserving Chromium's real media pipeline.
    const native=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    window.micCalls=0;
    window.audioTracks=[];
    navigator.mediaDevices.getUserMedia=async constraints=>{
      window.micCalls++;
      if (window.deferPermission) await new Promise(resolve=>window.grantPermission=resolve);
      const stream=await native(constraints);
      window.audioTracks.push(...stream.getAudioTracks());
      return stream;
    };
    const fetchResponse=window.fetch.bind(window);
    window.fetch=async (...args)=>{
      const response=await fetchResponse(...args);
      // Delay delivery of one genuine response to test corrections in flight.
      if (window.deferResult && args[0]==='/api/voice') {
        const body=response.clone();
        await body.arrayBuffer();
        await new Promise(resolve=>window.deliverResult=resolve);
      }
      return response;
    };
  });
  page=await context.newPage();
  page.setDefaultTimeout(12000);
  page.on('pageerror',err=>report.browserErrors.push(err.message));
  const count=()=>page.evaluate(()=>window.micCalls);
  const stopped=()=>page.evaluate(()=>window.audioTracks.every(x=>x.readyState==='ended'));
  const load=async base=>{
    await page.goto(base+'/?lang=zh');
    await page.waitForSelector('button.cell[data-slot="S2"]');
  };
  await load(ordinary);
  assert.equal(await page.locator('[data-sample]').count(),0);
  await page.click('#mic');
  assert.match(await page.innerText('#modalBody'),/浏览器/);
  assert.equal(await count(),0);
  report.guards.defaultBrowser='consent only';
  await load(origin);
  if (mode==='physics') {
    await page.waitForFunction(()=>document.getElementById('armFrame').naturalWidth>0);
    report.guards.camera='arm frame loaded';
  }
  const kit=id=>page.click('button.pin[data-slot="'+id+'"]');
  const draft=()=>page.inputValue('#command');
  const expectResult=()=>page.waitForResponse(r=>r.url()===origin+voicePath && r.request().method()==='POST');
  const read=async pending=>{
    const res=await pending;
    assert.equal(res.status(),200);
    const result=await res.json();
    await page.waitForSelector('[data-sample=west]');
    assert.equal(await draft(),result.text);
    return {text:result.text, confidence:result.confidence, bytes:res.request().postDataBuffer().length};
  };
  for (const [slot,order,kitColor] of [['S2','W1','blue'],['S3','W2','green']]) {
    await kit(slot);
    const generated=page.waitForResponse(r=>r.url()===origin+samplePath);
    const pending=expectResult();
    await page.click('[data-sample=west]');
    const result=await read(pending);
    assert((await (await generated).body()).equals((await pending).request().postDataBuffer()));
    assert.equal(result.text,'把这个送到西站');
    assert.equal(await count(),0);
    assert(!await page.locator('#modal').evaluate(el=>el.open));
    assert.deepEqual(report.otherPOST,[]);
    await shot(slot+'-draft');
    await page.click('#send');
    await page.waitForSelector('#modal[open]');
    assert((await page.innerText('#modalTitle')).includes(order));
    assert.equal(await page.getAttribute('[data-place="West"]','aria-pressed'),'true');
    assert.equal(await page.getAttribute('[data-kit="'+kitColor+'"]','aria-pressed'),'true');
    const disabled=await page.isDisabled('[data-ui="confirm"]');
    assert.equal(disabled,slot==='S3');
    report.drafts.push({...result,slot,order,kit:kitColor,destination:'West',noChange:disabled});
    await shot(slot+'-review');
    await page.click('#dismiss');
  }
  const east=expectResult();
  await page.click('[data-sample=east]');
  report.east=await read(east);
  assert.equal(report.east.text,'把这个送到东站');
  await kit('S2');
  await page.click('#send');
  assert.match(await page.innerText('#feedback'),/已变化/);
  assert(!await page.locator('#modal').evaluate(el=>el.open));
  report.guards.changedSlot='resubmit required';
  const before=report.audioRequests.length;
  const playing=page.waitForResponse(r=>r.url()===origin+samplePath);
  await page.click('[data-sample=west]');
  await playing;
  await kit('S3');
  await page.waitForSelector('[data-sample=west]');
  assert.equal(report.audioRequests.length,before+1);
  assert.equal(await draft(),'把这个送到东站');
  assert.equal(await count(),0);
  report.guards.changeWhilePlaying='cancelled';
  await page.fill('#command','');
  await page.click('#mic');
  assert.match(await page.innerText('#modalBody'),/OpenSkydive/);
  await shot('local-consent');
  await page.click('[data-ui=confirm]');
  assert.equal(await count(),0);
  const mic=await page.locator('#mic').boundingBox();
  await page.mouse.move(mic.x+mic.width/2, mic.y+mic.height/2);
  await page.mouse.down();
  await page.waitForSelector('#mic.recording');
  assert.equal(await count(),1);
  assert(!await stopped());
  await shot('fake-device');
  await sleep(3300);
  const pending=expectResult();
  await page.mouse.up();
  report.held=await read(pending);
  assert.equal(report.held.text,'把这个送到西站');
  assert(await stopped());
  assert(report.held.bytes>6400 && report.held.bytes<=256000 && !(report.held.bytes%2));
  const n=report.audioRequests.length;
  await page.keyboard.down('v');
  await page.waitForSelector('#mic.recording');
  await page.keyboard.press('Escape');
  await page.keyboard.up('v');
  await page.waitForSelector('[data-sample=west]');
  assert(await stopped());
  assert.equal(await draft(),report.held.text);
  assert.equal(report.audioRequests.length,n);
  report.guards.escape='no transmission';
  await page.evaluate(()=>window.deferPermission=true);
  await page.keyboard.down('v');
  await page.waitForFunction(()=>!!window.grantPermission);
  await page.keyboard.up('v');
  await page.evaluate(()=>{window.deferPermission=false;window.grantPermission();});
  await page.waitForFunction(()=>window.audioTracks.length===3 && window.audioTracks.every(t=>t.readyState==='ended'));
  assert.equal(report.audioRequests.length,n);
  report.guards.releaseBeforePermission='late stream stopped, no transmission';
  await page.keyboard.down('v');
  await page.waitForSelector('#mic.recording');
  await page.waitForSelector('[data-sample=west]',{timeout:10500});
  await page.keyboard.up('v');
  assert(await stopped());
  assert.equal(report.audioRequests.length,n);
  assert.match(await page.innerText('#feedback'),/0.2/);
  report.guards.limit='stopped without transmission';
  await page.evaluate(()=>window.deferResult=true);
  await page.click('[data-sample=east]');
  await page.waitForFunction(()=>!!window.deliverResult);
  await page.fill('#command','查回执');
  await page.evaluate(()=>{window.deferResult=false;window.deliverResult();});
  await page.waitForSelector('[data-sample=west]');
  assert.equal(await draft(),'查回执');
  report.guards.changedDraft='kept manual correction';
  await page.click('#language');
  if (!report.voice.languages.includes('en')) {
    assert(await page.isDisabled('#mic'));
    assert.match(await page.innerText('#commandNote'),/unavailable/);
    report.guards.missingEnglish='unavailable, no fallback';
  }
  assert.deepEqual((await state(origin)).state,first.state);
  assert.deepEqual(report.external,[]);
  assert.deepEqual(report.otherPOST,[]);
  assert.deepEqual(report.browserErrors,[]);
  report.fakeMicCalls=await count();
  report.passed=true;
}

main().catch(async err=>{
  console.error(err);
  if (page) console.error(await page.locator('#feedback,#commandNote').allTextContents());
  process.exitCode=1;
}).finally(async()=>{
  if (browser) await browser.close();
  await Promise.all(services.map(stop));
  const fixture=path.join(temp,'synthetic.wav');
  if (fs.existsSync(fixture)) fs.unlinkSync(fixture);
  fs.rmdirSync(temp);
  assert(!fs.existsSync(temp));
  report.guards.fixture='temporary WAV and test directory removed';
  console.log(JSON.stringify(report,null,2));
});
