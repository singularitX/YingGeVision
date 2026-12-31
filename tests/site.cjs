// 在项目目录执行，需 Playwright。设置 YINGGE_FAKE_CAMERA=1 使用模拟镜头，upload 会保存一份示例。
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const base=process.env.YINGGE_URL||'http://127.0.0.1:7865';
const out='docs/验收/',shots=out+'截图/';
const errors=[];
fs.mkdirSync(shots,{recursive:true});
async function main(){
  const channel=process.env.YINGGE_BROWSER||'msedge';
  const args=process.env.YINGGE_FAKE_CAMERA==='1'?['--use-fake-device-for-media-stream']:[];
  const browser=channel==='webkit'?await webkit.launch({headless:true}):await chromium.launch({channel,headless:true,args});
  console.log(channel,browser.version());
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
  const frameURL='/api/live/frame';
  const sent=[];
  page.on('request',r=>{
    if(r.url().includes('/api/analyze')||r.url().includes('/api/job/'))errors.push(r.url());
    if(r.url().endsWith(frameURL))sent.push(r.headers());
  });
  async function analyze(){
    const ready=page.waitForResponse(r=>r.url().endsWith(frameURL));
    await click('#runBtn');
    const first=await (await ready).json();
    assert.equal(first.frames,1);
    assert.equal(sent.at(-1)['content-type'],'image/jpeg');
    await page.waitForFunction(()=>/ · ([4-9]|[1-9][0-9]+) 帧/.test(document.getElementById('status').textContent));
    await click('#playBtn');
    await page.waitForFunction(()=>document.getElementById('video').paused);
    await page.waitForTimeout(450);
    assert.ok(await $('#stopAnalysis').isVisible());
    console.log('推理',await $('#status').innerText());
    return sent.at(-1)['x-session-id'];
  }
  async function stop(){
    const stop=page.waitForResponse(r=>r.url().endsWith('/api/live/stop'));
    await click('#stopAnalysis');
    const data=await (await stop).json();
    await page.waitForFunction(()=>!document.getElementById('runBtn').disabled);
    assert.match(await $('#status').textContent(),/推理结束/);
    return data;
  }
  async function seekFrame(time){
    const frame=page.waitForResponse(r=>r.url().endsWith(frameURL)&&r.request().headers()['x-seek']==='1');
    await $('#video').evaluate((v,t)=>v.currentTime=t,time);
    const data=await (await frame).json();
    assert.ok(Math.abs(data.t-time)<.1);
    await page.waitForTimeout(240);
    return data;
  }
  async function preview(){
    await home();
    await page.selectOption('#videoSelect','sample:教学视频.mp4');
    const first=await analyze();
    assert.deepEqual(await $('#peopleList button').allTextContents(),['真人 01']);
    const n=sent.length;
    await page.waitForTimeout(600);
    assert.equal(sent.length,n,'暂停不应继续送帧');
    await seekFrame(15);
    assert.equal(sent.length,n+1);
    await seekFrame(0);
    assert.equal(sent.length,n+2);
    await click('#playBtn');
    await mediaReady('video');
    await page.waitForResponse(r=>r.url().endsWith(frameURL));
    const done=await stop();
    assert.ok(done.frames>4);
    const after=sent.length;
    await page.waitForTimeout(400);
    assert.equal(sent.length,after);
    assert.notEqual(first,await analyze());
    await stop();
    console.log('live frames only, pause, seek, stop and restart OK');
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
    await page.selectOption('#videoSelect','sample:4.mp4');await analyze();
    const group=await seekFrame(0);
    const visible=await $('#peopleList button').count();
    assert.equal(visible,group.people.length);
    assert.ok(visible>=4,'远处的人物不应当被当成影子');
    if(await $('#historyBtn').isVisible()){
      await click('#historyBtn');
      assert.equal(await $('#peopleList button').count(),group.summary.length);
      await click('#historyBtn');
      assert.equal(await $('#peopleList button').count(),visible);
    }
    for(const p of group.people.filter(p=>p.action_id!=='other').slice(0,2)){
      await click('#peopleList [data-id="'+p.id+'"]');
      assert.equal(await $('#actionName').textContent(),p.action);
    }
    const ink=()=>$('#overlay').evaluate(c=>{
      const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
      let n=0;for(let i=3;i<data.length;i+=4)if(data[i])n++;
      return n;
    });
    await click('#multiPick');
    const one=await ink();
    await $('#peopleList button[aria-pressed=false]').first().click();
    assert.equal(await $('#peopleList button[aria-pressed=true]').count(),2);
    const two=await ink();
    await shot('多选骨架');
    await click('#showAll');
    const all=await ink();
    assert.ok(one>0&&two>one&&all>two,[one,two,all].join(' '));
    assert.equal(await $('#peopleList button').count(),visible);
    await shot('全部骨架');
    assert.ok(await $('#peopleList button').count()>=2);
    assert.equal(await $('#peopleList [data-kind="robot"]').count(),0);
    await $('#peopleList button').first().click();
    const next=$('#peopleList button').nth(1);
    const person=await next.getAttribute('data-id');await next.click();
    assert.equal(await $('#peopleList [aria-pressed=true]').getAttribute('data-id'),person);
    assert.ok((await $('.scoreHead').textContent()).includes(await next.textContent()));
    await page.selectOption('#kindChoice','robot');
    assert.match(await $('.scoreHead').textContent(),/机器人 M/);
    await page.selectOption('#kindChoice','auto');
    assert.match(await $('.scoreHead').textContent(),/真人/);
    assert.ok(await $('#scoreDetail li').count());
    const scored=group.summary.find(row=>row.score!=null);
    assert.ok(scored);
    if(!await $('#peopleList [data-id="'+scored.id+'"]').count())await click('#historyBtn');
    await click('#peopleList [data-id="'+scored.id+'"]');
    assert.equal(await $('.meter').count(),5);
    await $('#peopleList button').first().click();
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    await shot('竖屏骨架');
    const pixels=()=>$('#overlay').evaluate(el=>el.getContext('2d').getImageData(0,0,el.width,el.height).data.some(v=>v>0));
    assert.ok(await pixels());await click('#boneBtn');assert.ok(!await pixels());await click('#boneBtn');
    await stop();
    await page.selectOption('#videoSelect','sample:2.mp4');await analyze();
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    await shot('多人反馈');
    await page.setViewportSize({width:1024,height:768});
    assert.ok(await $('#volume').isVisible());
    await page.setViewportSize({width:360,height:800});
    await click('#sound');assert.ok(await $('#volume').isVisible());
    await click('#sound');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
    await stop();
    await page.emulateMedia({reducedMotion:'reduce'});
    await click('#guide');await page.selectOption('#motionMode','auto');await page.keyboard.press('Escape');
    await click('#steps');
    assert.ok(await page.evaluate(()=>document.getAnimations().every(a=>
      a.effect.getKeyframes().every(k=>!k.translate&&!k.transform&&!k.scale))),'reduced motion must not move content');
    await click('#guide');await page.selectOption('#motionMode','off');await page.keyboard.press('Escape');
    await click('#steps');
    assert.equal(await page.evaluate(()=>document.getAnimations().length),0);
    await click('#guide');await page.selectOption('#motionMode','full');await page.keyboard.press('Escape');
    console.log('switch, role, scoring, bones, motion OK');
  }
  async function upload(){
    await home();
    const chooser=page.waitForEvent('filechooser');await click('#importBtn');
    await (await chooser).setFiles(path.resolve('media/3.mp4'));
    await page.waitForFunction(()=>document.querySelector('#videoSelect').value.startsWith('upload:'));
    console.log('import',await $('#videoSelect').inputValue());
    await click('#playBtn');await mediaReady('video');await click('#playBtn');
    await analyze();await stop();
  }

  async function danceCamera(){
    await home();
    await page.selectOption('#videoSelect','sample:教学视频.mp4');
    // 用示范视频模拟入镜、离场和重新入镜，仍由服务端逐帧推理。
    await page.evaluate(()=>{
      const sample=document.querySelector('#video').cloneNode();
      sample.loop=sample.muted=true;
      window.emptyScene=false;
      navigator.mediaDevices.getUserMedia=async()=>{
        const canvas=document.createElement('canvas');
        canvas.width=768;canvas.height=432;
        const ctx=canvas.getContext('2d'),stream=canvas.captureStream(10);
        await sample.play();
        const timer=setInterval(()=>{
          if(!stream.active){clearInterval(timer);sample.pause();return}
          if(window.emptyScene)ctx.fillRect(0,0,768,432);
          else ctx.drawImage(sample,0,0,768,432);
        },100);
        return stream;
      };
    });
  }
  async function recording(){
    await danceCamera();
    await click('#camBtn');await wait('.meter');
    const track=await page.evaluateHandle(()=>document.querySelector('#video').srcObject.getVideoTracks()[0]);
    await click('#recordBtn');await wait('#pauseRecord');
    await page.waitForFunction(()=>/ · (1[2-9]|[2-9]\d) 帧/.test(document.querySelector('#status').textContent));
    await click('#pauseRecord');await wait('#reviewBar');
    await page.waitForFunction(()=>document.querySelector('#replay').readyState>=2);
    const n=sent.length;
    const time=()=>$('#replay').evaluate(v=>v.currentTime);
    console.log('paused',await time(),await $('#phaseScores').innerText(),await $('#saveClip').getAttribute('download'));
    assert.equal(await $('#phaseScores button').count(),4);
    const start=await time();
    await click('#prevPose');assert.ok(await time()<start);
    await click('#nextPose');assert.ok(Math.abs(await time()-start)<.03);
    await $('#phaseScores button:enabled').first().click();
    await page.waitForFunction(()=>!document.querySelector('#replay').seeking);
    assert.match(await $('#poseReadout').textContent(),/匹配/);
    await $('#reviewSeek').evaluate(el=>{el.value='0';el.dispatchEvent(new Event('input'))});
    await page.selectOption('#reviewSpeed','0.25');
    await click('#reviewPlay');
    await page.waitForFunction(()=>document.querySelector('#replay').currentTime>.1);
    await click('#reviewPlay');
    assert.equal(await $('#replay').evaluate(v=>v.playbackRate),.25);
    assert.equal(sent.length,n);
    await shot('暂停复盘');
    const save=page.waitForEvent('download');
    await click('#saveClip');
    const dl=await save;
    const file=out+dl.suggestedFilename();
    await dl.saveAs(file);assert.ok(fs.statSync(file).size>1000);
    await click('#recordBtn');await wait('#pauseRecord');
    await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('实时推理'));
    await wait('#scoreDetail .meter');await page.waitForTimeout(900);
    const stopped=page.waitForResponse(r=>r.url().endsWith('/api/live/stop'));
    await click('#finishRecord');
    const data=await (await stopped).json();
    await wait('#backToLesson');
    assert.equal(await track.evaluate(t=>t.readyState),'ended');
    assert.equal(await $('#clipList option').count(),2);
    assert.equal(await $('.score').textContent(),String(data.people[0].score));
    assert.equal(await $('#centerPlay').isVisible(),false);
    assert.equal(await $('#transport').isVisible(),false);
    await page.selectOption('#clipList','0');
    await page.waitForFunction(()=>document.querySelector('#replay').readyState>=2);
    await shot('录像复盘');
    await page.setViewportSize({width:360,height:800});
    await shot('手机复盘');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
    await page.setViewportSize({width:1440,height:960});
    await click('#backToLesson');await wait('#transport');await click('#openReview');
    await wait('#reviewBar');await click('#backToLesson');
    await page.selectOption('#videoSelect','sample:4.mp4');
    assert.ok(await $('#openReview').isHidden()&&await $('#phaseScores').isHidden());
    console.log('recording, phase link, step, slow playback, download, resume and review OK');
  }
  async function pausedFinish(){
    await danceCamera();
    await click('#camBtn');await wait('#recordBtn');
    await click('#recordBtn');await wait('#pauseRecord');await wait('#scoreDetail .meter');
    await page.waitForTimeout(600);
    await click('#pauseRecord');await wait('#reviewBar');
    const score=await $('.score').textContent();
    await page.evaluate(()=>window.emptyScene=true);
    await click('#recordBtn');await wait('#pauseRecord');
    await page.waitForFunction(()=>document.querySelector('#peopleCount').textContent.includes('真人 0'));
    await page.waitForTimeout(800);
    await click('#pauseRecord');await wait('#reviewBar');
    assert.equal(await $('#clipList').inputValue(),'1');
    await $('#phaseScores button:enabled').first().click();
    assert.equal(await $('#clipList').inputValue(),'0');
    await page.waitForFunction(()=>document.querySelector('#poseReadout').textContent.includes('匹配'));
    await click('#finishRecord');await wait('#backToLesson');
    assert.equal(await $('.score').textContent(),score);
    assert.ok(await $('#transport').isHidden()&&await $('#cover').isHidden());
    assert.ok(await $('#reviewBar').isVisible());
    console.log('cross-clip phase link and finishing while paused OK');
  }
  async function cameraScores(){
    await danceCamera();
    await $('#video').evaluate(v=>v.currentTime=3);
    await page.waitForFunction(()=>!document.querySelector('video').seeking);
    await click('#camBtn');await wait('#scoreDetail .meter');
    await page.evaluate(()=>window.emptyScene=true);
    await page.waitForFunction(()=>document.querySelector('#peopleCount').textContent.includes('真人 0'));
    assert.ok(await $('.score').isVisible());
    assert.match(await $('.presence').textContent(),/累计记录/);
    await page.evaluate(()=>window.emptyScene=false);
    await page.waitForFunction(()=>document.querySelector('.presence')?.textContent.startsWith('当前 ·'));
    await click('#multiPick');await click('#steps');
    const stopped=page.waitForResponse(r=>r.url().endsWith('/api/live/stop'));
    await click('#camBtn');
    const {people}=await (await stopped).json();
    await wait('#transport');
    await page.waitForFunction(()=>document.querySelector('video').currentTime>=2.9&&!document.querySelector('video').seeking);
    assert.ok(await $('#feedback').isVisible());
    assert.equal(await $('#peopleList button').count(),people.length);
    const id=Number(await $('#peopleList [aria-current=true]').getAttribute('data-id'));
    const score=people.find(p=>p.id===id).score;
    assert.ok(score!=null);
    assert.equal(await $('.score').textContent(),String(score));
    assert.equal(await $('.meter').count(),5);
    assert.ok(await $('#skeletonScope').isHidden());
    assert.ok(await $('#overlay').evaluate(c=>!c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(Boolean)));
    await click('#playBtn');await page.waitForFunction(()=>document.querySelector('video').currentTime>3.1);
    assert.equal(await $('.score').textContent(),String(score));
    await page.evaluate(()=>window.emptyScene=true);
    await click('#camBtn');
    await page.waitForFunction(()=>/实时推理 · [1-9]/.test(document.querySelector('#status').textContent));
    await click('#camBtn');await wait('#transport');
    assert.equal(await $('.score').count(),0);
    assert.match(await $('#scoreDetail').textContent(),/无法评分/);
    console.log('camera scores retained after exit and stop, cleared on restart',score);
  }
  async function camera(){
    await page.context().grantPermissions(['camera'],{origin:base});
    await home();await page.selectOption('#videoSelect','sample:4.mp4');await analyze();
    await stop();
    const frames=[];
    page.on('response',async r=>{
      if(r.url().endsWith('/api/live/frame')){
        const data=await r.json().catch(()=>null);
        if(data)frames.push([data.frames,data.width,data.height,data.people?.length]);
      }
    });
    await click('#camBtn');
    await page.waitForFunction(()=>/实时推理 · [1-9]|不可用|中断/.test(document.querySelector('#status').innerText),null,{timeout:18000});
    console.log('Camera status',await $('#status').innerText());
    await page.waitForFunction(()=>!document.getElementById('badge').hidden,null,{timeout:4000});
    const track=await page.evaluateHandle(()=>document.querySelector('video').srcObject.getVideoTracks()[0]);
    await page.waitForTimeout(1250);
    console.log('Live first and last',frames[0],frames.at(-1));
    const stopped=page.waitForResponse(r=>r.url().endsWith('/api/live/stop'));
    await click('#camBtn');
    assert.equal(await track.evaluate(t=>t.readyState),'ended');
    await page.waitForFunction(()=>!document.getElementById('camBtn').disabled,null,{timeout:5000});
    assert.equal(await $('#peopleList button').count(),(await (await stopped).json()).people.length);
    assert.ok(frames.length>1);
    assert.ok((await $('#video').evaluate(v=>v.currentSrc)).endsWith('4.mp4'));
    assert.equal(await $('#video').evaluate(v=>v.muted),false);
    await analyze();await stop();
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
    await mediaReady('humanVoice');
    await click('#speakBtn');
    assert.ok(await $('#humanVoice').evaluate(v=>v.paused));
    // WebKit reports its final hardware playback position asynchronously.
    await page.waitForTimeout(200);
    const paused=await $('#humanVoice').evaluate(v=>v.currentTime);
    await page.waitForTimeout(300);
    assert.equal(await $('#humanVoice').evaluate(v=>v.currentTime),paused);
    assert.ok(await $('#humanVideo').evaluate(v=>v.paused));
    await $('#humanSeek').evaluate(el=>{el.value=4.25;el.dispatchEvent(new Event('input'))});
    await page.waitForFunction(()=>!document.getElementById('humanVideo').seeking);
    assert.ok(Math.abs(await $('#humanVideo').evaluate(v=>v.currentTime)-4.25)<.11);
    await click('#speakBtn');
    await page.waitForFunction(t=>document.getElementById('humanVoice').currentTime>t+.1,4.25);
    console.log('human',await $('#humanVideo').evaluate(v=>[v.currentTime,v.duration,v.readyState]));
    await click('#stopSpeakBtn');assert.ok(await $('#humanVideo').isHidden());
    await page.selectOption('#humanLang','dialect');
    await page.waitForFunction(()=>document.getElementById('humanText').textContent.includes('今旦'));
    const speech=page.waitForResponse(r=>r.url().endsWith('/api/culture/speak'));
    await click('#speakBtn');await mediaReady('humanVideo');await mediaReady('humanVoice');
    assert.match(await $('#humanVoice').evaluate(v=>v.src),/voice\/dialect\//);
    await click('#speakBtn');
    const {track}=await (await speech).json();
    const activeVoice=await $('#humanVoice').evaluate(v=>new URL(v.currentSrc).searchParams.get('voice'));
    assert.equal(activeVoice,track.voice,'播放器须使用与口型版本对应的音轨');
    // Compare the displayed skin on both sides of real speech/silence boundaries.
    // WebKit may map untagged video to a different transfer curve from WebP.
    const levels=await page.evaluate(async codes=>{
      const motion=await (await fetch('/static/human/motion.json')).json();
      const ctx=document.getElementById('humanCanvas').getContext('2d');
      const samples=[];
      const video=document.getElementById('humanVideo'),seek=document.getElementById('humanSeek');
      async function seekTo(frame){
        seek.value=(frame+.5)/20;
        seek.dispatchEvent(new Event('input'));
        if(video.seeking)await new Promise(done=>video.addEventListener('seeked',done,{once:true}));
        return motion[frame%motion.length];
      }
      // A missing overlay would also give stable brightness. Verify articulation.
      const [mx,my]=await seekTo(codes.indexOf('6'));
      const reference=document.createElement('canvas');
      reference.width=720;reference.height=900;
      const base=reference.getContext('2d');
      base.drawImage(video,0,0);
      const mouth=c=>c.getImageData(Math.round(mx)-24,Math.round(my)-8,48,28).data;
      const still=mouth(base),wide=mouth(ctx);
      if(wide.reduce((sum,v,i)=>sum+Math.abs(v-still[i]),0)/wide.length<8)throw Error('未绘制张嘴动作');
      const transitions=[...codes.matchAll(/10|01/g)].slice(0,8);
      for(const {index} of transitions){
        const pair=[];
        for(const frame of [index,index+1]){
          const [x,y]=await seekTo(frame);
          const pixels=ctx.getImageData(Math.round(x)-40,Math.round(y)-12,80,60).data;
          let sum=0;
          for(let i=0;i<pixels.length;i+=4)sum+=.299*pixels[i]+.587*pixels[i+1]+.114*pixels[i+2];
          pair.push(sum/(80*60));
        }
        samples.push(Math.abs(pair[0]-pair[1]));
      }
      return samples;
    },track.visemes);
    assert.ok(levels.length>1&&Math.max(...levels)<5,'闭嘴时下半脸亮度跳变 '+levels);
    await click('#stopSpeakBtn');
    await page.selectOption('#humanLang','en');
    await page.waitForFunction(()=>document.getElementById('humanText').textContent.includes('digital interpreter'));
    await click('#speakBtn');await mediaReady('humanVideo');
    console.log('English',await $('#humanVideo').evaluate(v=>[v.currentTime,v.duration,v.readyState]));
    await tab('qa');assert.ok(await $('#humanVoice').evaluate(v=>v.paused&&!v.hasAttribute('src')));await page.selectOption('#qaMode','local');assert.equal(await $('#humanVideo').evaluate(v=>v.paused&&!v.hasAttribute('src')),true);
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
    await page.selectOption('#videoSelect','sample:2.mp4');await click('#playBtn');
    await mediaReady('video');await click('#camBtn');
    await page.waitForFunction(()=>document.getElementById('status').innerText.includes('不可用'));
    const frame=()=>$('#video').evaluate(v=>v.currentTime);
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
    for(const key of process.argv.slice(2))await ({layout,lesson,preview,upload,recording,pausedFinish,cameraScores,camera,culture,cancel})[key]();
  }finally{await browser.close();console.log('errors',errors)}
  assert.deepEqual(errors,[]);
}
main().catch(e=>{console.error(e);process.exitCode=1});
