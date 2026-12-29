// 在项目目录执行，需 Edge 和 Playwright。camera 使用物理镜头，upload 会保存一份示例。
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const base='http://127.0.0.1:7865';
const out='docs/验收/',shots=out+'截图/';
const errors=[];
async function main(){
  const browser=await chromium.launch({channel:'msedge',headless:true});
  console.log('Edge',browser.version());
  const page=await browser.newPage({viewport:{width:1440,height:960},acceptDownloads:true});
  const $=sel=>page.locator(sel), click=sel=>$(sel).click(), wait=sel=>$(sel).first().waitFor();
  const shot=async name=>{
    await page.evaluate(()=>document.fonts.ready);
    await page.waitForTimeout(480);
    await page.screenshot({path:shots+name+'.png',animations:'disabled'});
  };
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
  page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url())});
  page.on('requestfailed',r=>{if(!r.failure().errorText.includes('ABORTED'))errors.push(r.url()+' '+r.failure().errorText)});
  async function home(){
    await page.goto(base);await wait('.seq-item');
    await page.waitForFunction(()=>document.querySelector('#video').readyState>=1);
  }
  async function tab(t){
    await click('[data-tab="'+t+'"]');await wait('#tab-'+t);
  }
  async function mediaReady(id){
    await page.waitForFunction(id=>document.getElementById(id).currentTime>.1,id,{timeout:100000});
  }
  async function analyze(force=false){
    const res=page.waitForResponse(r=>r.url().endsWith('/api/analyze'));
    await click(force?'#forceBtn':'#runBtn');
    const response=await res;
    const {cached,job_id}=await response.json();
    if(force)assert.equal(cached,false);
    await page.waitForFunction(()=>!document.getElementById('runBtn').disabled,null,{timeout:150000});
    console.log('分析',await $('#status').textContent(),cached?'cache':job_id);
    if(!cached){
      const data=await (await page.request.get(base+'/api/job/'+job_id)).json();
      assert.equal(data.status,'done',data.error);
      console.log(data.result.video,data.result.frames.length,'frames',data.result.people.length,'people');
      assert.ok(data.result.frames.some(f=>f.people.length));
    }
    assert.match(await $('#status').textContent(),/分析完成/);
    return cached;
  }
  async function download(button,name){
    const got=page.waitForEvent('download');await click(button);
    const dl=await got;const file=out+'下载/'+name+'.png';
    await dl.saveAs(file);
    const buf=fs.readFileSync(file);
    assert.equal(buf.toString('ascii',1,4),'PNG');
    console.log(name,buf.length,buf.readUInt32BE(16),buf.readUInt32BE(20));
  }
  async function layout(){
    const issues=[];
    for(const w of [1920,1440,1280,1024,768,390,360]){
      await page.setViewportSize({width:w,height:w>1440?1080:w===1440?960:w===768?1024:w<500?844:768});
      await home();
      for(const t of ['教学','graph','roles','ar','human','qa','craft']){
        if(t==='graph'){await click('nav a[href="/culture"]');await wait('#nodeList button')}
        else if(t!=='教学')await tab(t);
        if(t==='craft') {await click('#craftBtn');await wait('#craftCanvas')}
        await page.evaluate(()=>new Promise(res=>requestAnimationFrame(()=>requestAnimationFrame(res))));
        const sizes=await page.evaluate(()=>{
          const bad=[...document.querySelectorAll('button,a,select,h1,h2,h3,input,textarea,canvas,.panel,.row')].filter(e=>{
            const r=e.getBoundingClientRect();
            return r.width&&(r.left < -1||r.right>innerWidth+1|| (e.tagName!=='SELECT' && e.scrollWidth>e.clientWidth+2 && e.clientWidth>0));
          }).map(e=>e.id||e.className||e.innerText.slice(0,20));
          return [document.documentElement.scrollWidth,bad];
        });
        if(sizes[0]>w||sizes[1].length)issues.push([w,t,...sizes]);
        if(['教学','graph'].includes(t)||[1440,390].includes(w))await shot('新版-'+(t==='graph'?'展陈':t)+w);
      }
      console.log(w,'7 views checked');
    }
    console.log(JSON.stringify(issues));
    assert.equal(issues.length,0);
  }
  async function lesson(){
    let release;
    const blocked=new Promise(resolve=>{release=resolve});
    await page.route('**/api/meta',async route=>{await blocked;await route.continue()},{times:1});
    await page.goto(base,{waitUntil:'domcontentloaded'});
    assert.ok(await $('#importBtn').isDisabled()&&await $('#camBtn').isDisabled());
    release();await wait('.seq-item');
    await home();
    await click('#guide');await wait('dialog[open]');await page.keyboard.press('Escape');
    await click('#centerPlay');await mediaReady('video');await click('#playBtn');
    await page.selectOption('#speed','1.5');assert.equal(await $('#video').evaluate(v=>v.playbackRate),1.5);
    await click('#full');await page.waitForFunction(()=>!!document.fullscreenElement);await click('#full');
    const points=[4,11.6,18,32,36.4,120,90,224.4,180];
    for(const [i,sec] of points.entries()){
      await $('.seq-item').nth(i).click();
      await page.waitForFunction(time=>{const v=document.querySelector('#video');return !v.seeking&&Math.abs(v.currentTime-time)<.12},sec);
      assert.equal(await $('.seq-item').nth(i).getAttribute('aria-pressed'),'true');
    }
    console.log('seek 9/9');
    await page.selectOption('#roleSelect','role_likui');await wait('#rolePhoto[src*="likui"]');
    await click('details summary');assert.ok((await $('#story').innerText()).length>10);
    await page.selectOption('#videoSelect','sample:3.mp4');await analyze();
    for(const [id,name] of [[2,'胸前击槌'],[6,'收势并立']]){
      await click('#peopleList [data-id="'+id+'"]');
      assert.equal(await $('#actionName').textContent(),name);
    }
    await $('#peopleList button').first().click();
    const next=$('#peopleList button').nth(1);
    const person=await next.getAttribute('data-id');await next.click();
    assert.equal(await $('#peopleList [aria-pressed=true]').getAttribute('data-id'),person);
    assert.ok((await $('.scoreHead').textContent()).includes(person+' 号'));
    assert.equal(await $('.meter').count(),5);assert.ok(await $('#scoreDetail li').count());
    await $('#peopleList button').first().click();
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    await shot('竖屏骨架');
    const pixels=()=>$('#overlay').evaluate(el=>el.getContext('2d').getImageData(0,0,el.width,el.height).data.some(v=>v>0));
    assert.ok(await pixels());await click('#boneBtn');assert.ok(!await pixels());await click('#boneBtn');
    await page.selectOption('#videoSelect','sample:1.mp4');await analyze();
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    await shot('多人反馈');
    await page.setViewportSize({width:1024,height:768});
    assert.ok(await $('#volume').isVisible());
    await page.setViewportSize({width:360,height:800});
    await click('#sound');assert.ok(await $('#volume').isVisible());
    await click('#sound');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
    await page.emulateMedia({reducedMotion:'reduce'});
    await click('#steps');
    assert.equal(await page.evaluate(()=>document.getAnimations().length),0);
    console.log('switch, role, scoring, bones, motion OK');
  }
  async function upload(){
    await home();
    const chooser=page.waitForEvent('filechooser');await click('#importBtn');
    await (await chooser).setFiles(path.resolve('media/2.mp4'));
    await page.waitForFunction(()=>document.querySelector('#videoSelect').value.startsWith('upload:'));
    console.log('import',await $('#videoSelect').inputValue());
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    assert.equal(await analyze(),false);await analyze(true);assert.equal(await analyze(),true);
  }

  async function camera(){
    await page.context().grantPermissions(['camera'],{origin:base});
    await home();await page.selectOption('#videoSelect','sample:3.mp4');await analyze();
    const id=await $('#peopleList [aria-pressed=true]').getAttribute('data-id');
    const frames=[];
    page.on('response',async r=>{
      if(r.url().endsWith('/api/live/frame')){
        const data=await r.json().catch(()=>null);
        if(data)frames.push([data.frames,data.width,data.height,data.people?.length]);
      }
    });
    await click('#camBtn');
    await page.waitForFunction(()=>/已识别|不可用|中断/.test(document.querySelector('#status').innerText),null,{timeout:18000});
    console.log('Camera status',await $('#status').innerText());
    await page.waitForFunction(()=>!document.getElementById('badge').hidden,null,{timeout:4000});
    const track=await page.evaluateHandle(()=>document.querySelector('video').srcObject.getVideoTracks()[0]);
    await page.waitForTimeout(1250);
    console.log('Live first and last',frames[0],frames.at(-1));
    await click('#camBtn');
    assert.equal(await track.evaluate(t=>t.readyState),'ended');
    await page.waitForFunction(()=>!document.getElementById('camBtn').disabled,null,{timeout:5000});
    assert.equal(await $('#peopleList [aria-pressed=true]').getAttribute('data-id'),id);
    assert.ok((await $('#video').evaluate(v=>v.currentSrc)).endsWith('3.mp4'));
    assert.equal(await $('#video').evaluate(v=>v.muted),false);
    await $('#peopleList button').nth(1).click();await analyze();
    await click('nav a[href="/culture"]');await tab('ar');await click('#arCamBtn');
    await page.waitForFunction(()=>!document.querySelector('#arScanBtn').disabled,null,{timeout:12000});
    const arTrack=await page.evaluateHandle(()=>document.querySelector('#arVideo').srcObject.getVideoTracks()[0]);
    const resp=page.waitForResponse(r=>r.url().endsWith('/api/culture/scan'));
    await click('#arScanBtn');console.log('AR scan', (await (await resp).json()).ok);
    await tab('qa');assert.equal(await arTrack.evaluate(t=>t.readyState),'ended');
    console.log('both tracks ended, film restored');
  }
  async function culture(){
    await home();await click('nav a[href="/culture"]');await wait('#nodeList button');
    const count=await $('#nodeList button').count();
    console.log('nodes',count);
    for(const b of await $('#cats button').all()){
      await b.click();assert.ok(await $('#nodeList button').count());assert.ok(await $('#nodeDetail h2').isVisible());
    }
    await $('#cats button').first().click();
    await $('#find').fill('头槌');await click('[data-node="role_touchui"]');await $('#nodeDetail [data-link]').first().click();
    await page.waitForFunction(()=>!document.getElementById('find').value);
    await tab('roles');
    for(const b of await $('#rolePick button').all()){
      await b.click();await page.waitForFunction(id=>document.querySelector('#rolePhoto').src.includes(id)&&!document.querySelector('#downloadPoster').disabled,await b.getAttribute('data-role'));
    }
    await click('[data-role="role_touchui"]');await download('#downloadPoster','角色海报');
    await tab('ar');
    for(const b of await $('#arCards button').all()){
      await b.click();assert.ok((await $('#arResult').innerText()).length>20);
      const img=await b.locator('img').getAttribute('src');
      const r=await page.request.post(base+'/api/culture/scan',{data:fs.readFileSync('.'+img),headers:{'Content-Type':'image/jpeg'}});
      const data=await r.json();assert.ok(data.matched);assert.equal(data.card.id,await b.getAttribute('data-card'));
    }
    console.log('roles & scans OK');
    await tab('human');await click('#speakBtn');await mediaReady('humanVideo');
    console.log('human',await $('#humanVideo').evaluate(v=>[v.currentTime,v.duration,v.readyState]));
    await click('#stopSpeakBtn');assert.ok(await $('#humanVideo').isHidden());
    await page.selectOption('#humanLang','dialect');
    await page.waitForFunction(()=>document.getElementById('humanText').textContent.includes('今旦'));
    await click('#speakBtn');await mediaReady('humanVideo');await click('#stopSpeakBtn');
    await page.selectOption('#humanLang','en');
    await page.waitForFunction(()=>document.getElementById('humanText').textContent.includes('digital interpreter'));
    await click('#speakBtn');await mediaReady('humanVideo');
    console.log('English',await $('#humanVideo').evaluate(v=>[v.currentTime,v.duration,v.readyState]));
    await tab('qa');assert.equal(await $('#humanVideo').evaluate(v=>v.paused&&!v.hasAttribute('src')),true);
    await $('#qaExamples button').first().click();await wait('#related button');
    await $('#qaInput').fill('头槌是谁');await click('#qaBtn');await wait('#related button');
    console.log('QA',await $('#qaAnswer').innerText());
    await tab('craft');assert.equal(await $('#downloadCraft').isDisabled(),true);
    await page.selectOption('#craftRole','role_likui');
    for(const type of ['poster','sticker','pattern']){
      await page.selectOption('#craftType',type);assert.equal(await $('#downloadCraft').isDisabled(),true);
      await click('#craftBtn');await download('#downloadCraft',type);
    }
    await click('nav a[href="/"]');await wait('#seqList button');
  }
  async function cancel(){
    await home();await page.context().grantPermissions([],{origin:base});
    await page.selectOption('#videoSelect','sample:1.mp4');await analyze();await click('#playBtn');
    await mediaReady('video');await click('#camBtn');
    await page.waitForFunction(()=>document.getElementById('status').innerText.includes('不可用'));
    const frame=()=>$('#overlay').evaluate(c=>c.toDataURL());
    const first=await frame();await page.waitForTimeout(650);
    assert.ok(first!==await frame(),'denied camera should not freeze pose playback');
    await click('nav a[href="/culture"]');await tab('human');
    let release;
    const blocked=new Promise(resolve=>{release=resolve});
    await page.route('**/api/culture/speak',async route=>{
      const data=await route.fetch();await blocked;
      await route.fulfill({response:data}).catch(()=>{});
    },{times:1});
    const started=page.waitForRequest(r=>r.url().endsWith('/api/culture/speak'));
    await click('#speakBtn');await started;await click('#stopSpeakBtn');release();
    await page.waitForTimeout(700);
    assert.ok(await $('#humanVideo').evaluate(v=>v.paused&&!v.hasAttribute('src')));
    console.log('denied camera & late speech cancellation OK');
  }
  try{
    for(const key of process.argv.slice(2))await ({layout,lesson,upload,camera,culture,cancel})[key]();
  }finally{await browser.close();console.log('errors',errors)}
  assert.deepEqual(errors,[]);
}
main().catch(e=>{console.error(e);process.exitCode=1});
