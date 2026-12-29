'use strict';
const video=$('video'), canvas=$('overlay'), ctx=canvas.getContext('2d');
const bones=[[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16],[0,5],[0,6]];
const capture=document.createElement('canvas');
let meta, current, teacher, result, selected, action, session, request, animation, counter;
let activeKey='', drawn, usingCover=false, pinnedStep=false;
const stories=new Map();
const clock=t=>[Math.floor(t/60),Math.floor(t%60)].map(x=>String(x).padStart(2,'0')).join(':');
const pad=n=>String(n).padStart(2,'0');
function status(text,style='',progress=null){
  $('status').className='dot '+style;
  $('status').textContent=text;
  $('bar').hidden=progress===null;
  if(progress!==null) $('bar').value=progress;
}
// 手绘九式索引。坐标只供图标使用，视频骨架全部取自识别帧。
const poses=[
  [11,'18 19 12 24 8 28M25 19 30 24 36 28','16 31 9 30 6 40M24 31 30 40 38 40','3 35 10 25M34 25 41 35'],
  [6,'18 14 6 14M26 14 38 14','18 26 13 41 9 41M25 26 31 41 35 41','5 5 5 18M39 5 39 18'],
  [10,'18 18 12 12 10 6M26 18 32 12 34 6','19 30 15 41 12 41M25 30 29 41 32 41','8 1 11 10M36 1 33 10'],
  [7,'18 15 12 12 10 6M25 15 31 17 37 17','19 28 11 36 5 40M25 28 34 28 34 40 38 40','5 2 13 9M39 10 37 21'],
  [6,'18 14 11 18 7 12M25 14 30 20 37 16','19 26 17 41 13 41M25 26 34 22 35 32 38 33','3 7 10 15M33 19 41 11'],
  [7,'18 15 14 10 10 6M26 15 30 21 35 25','19 27 14 41 10 41M25 27 32 38 36 38','4 3 14 8M32 22 40 31'],
  [7,'18 15 14 10 10 6M26 15 30 21 35 25','19 27 14 41 10 41M25 27 32 38 36 38','4 3 14 8M32 22 40 31'],
  [6,'18 14 12 20 18 23M26 14 32 20 26 23','19 26 14 41 10 41M25 26 30 41 34 41','16 25 26 14M28 25 18 14'],
  [6,'18 14 14 24M26 14 30 24','20 26 19 41 15 41M24 26 25 41 29 41','14 22 11 34M30 22 33 34']
];
function figure(i){
  const [y,arms,legs,clubs]=poses[i];
  return `<svg viewBox="0 0 44 44" aria-hidden="true" class="figure"><g transform="${i===6?'translate(44) scale(-1 1)':''}" stroke-linecap="round" stroke-linejoin="round" fill="currentColor">
    <circle cx="22" cy="${y}" r="4.1"/><path d="M16 ${y+8}Q22 ${y+3} 28 ${y+8}L26 ${y+15} 28 ${y+21}H16L18 ${y+15}Z"/>
    <path d="M${arms}" fill="none" stroke="currentColor" stroke-width="3.5"/><path d="M${legs}" fill="none" stroke="currentColor" stroke-width="4.6"/>
    <path d="M${clubs}M17 ${y+16}l12 -1 -1 4" fill="none" stroke="#da4934" stroke-width="2.5"/></g></svg>`;
}
function viewScores(show){
  $('seqList').hidden=show;
  $('feedback').hidden=!show;
  selectIn(document.querySelector('.switcher'),'button',show?$('scores'):$('steps'));
  flash(show?$('feedback'):$('seqList'));
}
$('steps').onclick=()=>viewScores(false);
$('scores').onclick=()=>viewScores(true);
lens($('rolePhoto').parentNode);
async function showAction(std,force=false){
  if(!std) return;
  const key=std.id+':'+$('roleSelect').value;
  if(!force && key===activeKey) return;
  activeKey=key;
  action=std;
  selectIn($('seqList'),'button',$('seqList').querySelector('[data-action="'+std.id+'"]'));
  $('actionName').textContent=std.name;
  $('summary').textContent=std.summary;
  $('phase').textContent=std.phase+' · '+clock(std.teach_time);
  $('story').textContent='正在读取讲解…';
  try{
    const data=stories.get(key) || await api('/api/culture/action/'+std.id+'?role='+$('roleSelect').value);
    stories.set(key,data);
    if(key!==activeKey) return;
    if($('rolePhoto').getAttribute('src')!==data.role.photo){
      $('rolePhoto').src=data.role.photo;
      $('rolePhoto').alt=data.role.name+'扮相';
      $('roleLink').href='/culture#roles/'+data.role.id;
      flash($('rolePhoto'));
    }
    $('roleSummary').textContent=data.role.summary;
    $('story').innerHTML=`<p>${data.culture}</p><p>气势 · ${data.spirit}</p><p>服饰 · ${data.costume_note}</p><p>示范 · ${data.clip}</p>`;
  }catch{
    if(key===activeKey){$('story').textContent='未能读取讲解，请重新选取动作。';activeKey='';}
  }
}
$('roleSelect').onchange=()=>showAction(action,true);
function cover(on){
  usingCover=on;
  $('cover').hidden=!on;
  $('centerPlay').hidden=!on;
}
function enable(){
  for(const id of ['runBtn','forceBtn']) $(id).disabled=!!request||!!session||!current;
  $('importBtn').disabled=!meta||!!request||!!session;
  $('videoSelect').disabled=!meta||!!request||!!session;
  $('camBtn').disabled=!meta||!!request||!!session?.closing;
  $('seqList').querySelectorAll('button').forEach(b=>b.disabled=!!request||!!session||!teacher);
}
function clearFeedback(message='点击「开始动作分析」，查看每个人的评分与纠正建议。'){
  cancelAnimationFrame(counter);
  $('peopleList').replaceChildren();
  $('scoreDetail').textContent=message;
}
function loadVideo(item){
  current=item;
  pinnedStep=false;
  result=null; selected=null;
  video.pause();
  video.srcObject=null;
  video.removeAttribute('poster');
  video.src=item.url;
  video.playbackRate=Number($('speed').value);
  $('videoSelect').value=item.id;
  cover(item===teacher);
  clearFeedback();
  viewScores(false);
  showAction(meta.standards[0]);
  status('视频已载入，可开始分析','ok');
  enable(); draw(true);
}
$('videoSelect').onchange=()=>loadVideo(meta.videos.find(v=>v.id===$('videoSelect').value));
$('seqList').onclick=e=>{
  const target=e.target.closest('[data-action]');
  if(!target||session||request||!teacher) return;
  const step=meta.standards.find(s=>s.id===target.dataset.action);
  if(current!==teacher) loadVideo(teacher);
  video.pause();cover(false);
  pinnedStep=true;
  video.currentTime=step.teach_time;
  showAction(step,true);
  flash($('summary'));
  status(step.name+' · 已定位至 '+clock(step.teach_time),'ok');
  if(matchMedia('(max-width:940px)').matches && $('stage').getBoundingClientRect().top<0)
    $('stage').scrollIntoView({block:'start',behavior:reduced.matches?'instant':'smooth'});
};
function toggleVideo(){
  if(session||!current) return;
  cover(false);
  if(video.paused) video.play().catch(e=>{if(e.name!=='AbortError') status('无法播放，请检查视频格式。','error')});
  else video.pause();
}
function updateClock(){
  if(session) return;
  const duration=Number.isFinite(video.duration)?video.duration:0;
  $('elapsed').textContent=clock(video.currentTime);
  $('duration').textContent=duration?clock(duration):'--:--';
  $('seek').max=duration||1;
  $('seek').value=video.currentTime;
  $('seek').style.setProperty('--at',100*video.currentTime/(duration||1)+'%');
}
function transport(){
  const playing=!video.paused;
  $('playBtn').innerHTML=icon(playing?'pause':'play');
  $('playBtn').setAttribute('aria-label',playing?'暂停':'播放');
  $('centerPlay').hidden=playing||!!session||!usingCover;
  cancelAnimationFrame(animation);
  if(playing){
    pinnedStep=false;
    cover(false);
    if(!session && result) animation=requestAnimationFrame(paint);
  }
}
function paint(){
  if(video.paused || session || !result) return;
  draw();
  animation=requestAnimationFrame(paint);
}
function sound(){
  const off=video.muted||!video.volume;
  $('sound').innerHTML=icon(off?'mute':'sound');
  $('sound').setAttribute('aria-label',off?'取消静音':'静音');
  $('volume').value=off?0:video.volume;
}
video.controls=false;
video.onclick=$('centerPlay').onclick=$('playBtn').onclick=toggleVideo;
video.onplay=video.onpause=transport;
video.ontimeupdate=updateClock;
video.onloadedmetadata=()=>{updateClock();draw(true)};
video.onseeked=()=>draw(true);
video.onerror=()=>{if(!session){cover(false);status('播放失败，请检查视频编码或更换视频。','error')}};
$('seek').oninput=()=>{pinnedStep=false;cover(false);video.currentTime=Number($('seek').value)};
$('sound').onclick=()=>{if(!video.volume) video.volume=1;else video.muted=!video.muted};
$('volume').oninput=()=>{video.muted=false;video.volume=Number($('volume').value)};
video.onvolumechange=sound;
$('speed').onchange=()=>video.playbackRate=Number($('speed').value);
$('boneBtn').onclick=()=>{
  $('boneBtn').setAttribute('aria-pressed',String($('boneBtn').getAttribute('aria-pressed')!=='true'));
  draw(true);
};
$('full').onclick=async()=>{
  try{if(document.fullscreenElement) await document.exitFullscreen();else await $('theatre').requestFullscreen()}
  catch{status('当前浏览器不支持全屏。','error')}
};
document.onfullscreenchange=()=>$('full').setAttribute('aria-label',document.fullscreenElement?'退出全屏':'全屏');
new ResizeObserver(()=>draw(true)).observe(video);
function nearestFrame(time){
  const frames=result.frames;
  let l=0,r=frames.length-1;
  while(l<r){
    const mid=(l+r)>>1;
    if(frames[mid].t<time) l=mid+1;else r=mid;
  }
  if(l && time-frames[l-1].t<=frames[l].t-time) return frames[l-1];
  return frames[l];
}
function draw(force=false){
  const frame=result && !usingCover && (Array.isArray(result.frames)?nearestFrame(video.currentTime):result);
  if(!force && frame===drawn) return;
  drawn=frame;
  const {width:w,height:h}=video.getBoundingClientRect();
  const dpr=Math.min(devicePixelRatio,2);
  if(canvas.width!==Math.round(w*dpr)) canvas.width=Math.round(w*dpr);
  if(canvas.height!==Math.round(h*dpr)) canvas.height=Math.round(h*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  if(!frame || !video.videoWidth || !result.width || !result.height) return;
  const focus=frame.people.find(p=>p.id===selected)||(!selected && frame.people[0]);
  if(focus && !pinnedStep) showAction(meta.standards.find(s=>s.id===focus.action_id));
  if($('boneBtn').getAttribute('aria-pressed')!=='true') return;
  // 使用 video 的固有比例定位内容框，再把检测帧坐标投影到内容框。
  const scale=Math.min(w/video.videoWidth,h/video.videoHeight);
  const vw=video.videoWidth*scale, vh=video.videoHeight*scale;
  const sx=vw/result.width,sy=vh/result.height;
  ctx.save();ctx.translate((w-vw)/2,(h-vh)/2);
  ctx.beginPath();ctx.rect(0,0,vw,vh);ctx.clip();
  for(const person of [...frame.people].sort((a,b)=>Number(a===focus)-Number(b===focus))){
    const active=person===focus;
    ctx.globalAlpha=active?1:focus?0.42:0.82;
    ctx.lineCap='round';
    ctx.beginPath();
    for(const [a,b] of bones){
      const p=person.kpts[a],q=person.kpts[b];
      if(!p||!q||p[2]<.25||q[2]<.25)continue;
      ctx.moveTo(p[0]*sx,p[1]*sy);ctx.lineTo(q[0]*sx,q[1]*sy);
    }
    ctx.strokeStyle='#121c23bc';ctx.lineWidth=active?5.5:3.5;ctx.stroke();
    ctx.strokeStyle=active?'#ffe56a':'#62edeb';ctx.lineWidth=active?3:2;ctx.stroke();
    ctx.fillStyle=active?'#f33f27':'#107c87';ctx.strokeStyle='#fff';ctx.lineWidth=1;
    for(const [x,y,c] of person.kpts){
      if(c<.25) continue;
      ctx.beginPath();ctx.arc(x*sx,y*sy,active?3.4:2.1,0,Math.PI*2);ctx.fill();ctx.stroke();
    }
    const label=active?person.id+'号 '+person.action+' '+person.pose_score:person.id+'号';
    ctx.font='bold 12px Microsoft YaHei';
    const width=ctx.measureText(label).width+12;
    const x=Math.max(0,Math.min(person.box[0]*sx,vw-width)), y=Math.max(person.box[1]*sy-24,0);
    ctx.fillStyle=active?'#9d2417':'#17191c';ctx.fillRect(x,y,width,21);
    ctx.fillStyle='white';ctx.fillText(label,x+6,y+15);
  }
  ctx.restore();
}

function renderFeedback(animate=false){
  const people=result.summary?.length?result.summary:result.people;
  if(!people.length){
    selected=null;
    clearFeedback(session?'请后退至全身入镜。':'未检测到可评分人物，请选择全身入镜的视频。');
    return;
  }
  if(!people.some(p=>p.id===selected)) selected=people[0].id;
  const ids=people.map(p=>p.id).join(',');
  if($('peopleList').dataset.ids!==ids||!$('peopleList').childElementCount){
    $('peopleList').dataset.ids=ids;
    $('peopleList').innerHTML=people.map(p=>`<button data-id="${p.id}">${p.id} 号</button>`).join('');
  }
  selectIn($('peopleList'),'button',$('peopleList').querySelector('[data-id="'+selected+'"]'));
  const p=people.find(p=>p.id===selected);
  const dims=Object.entries(p.dim_labels||{}).map(([key,name])=>`<div class="meter">${name}<i><span style="width:${p.dims[key]}%"></span></i><b>${p.dims[key]}</b></div>`).join('');
  const actions=p.top_actions?.map(a=>a.name+' × '+a.count).join('、')||p.action;
  const score=p.score??p.pose_score;
  $('scoreDetail').innerHTML=`<div class="${animate?'reveal':''}">
    <div class="scoreHead"><b>${p.role||'实时识别'} · ${p.id} 号</b><div><strong class="score">${score}</strong><small>分</small></div></div>
    <p class="sub">${actions||'过渡动作为主'}</p>${dims}
    <h3>纠正建议</h3><ul>${p.tips.map(t=>'<li>'+t+'</li>').join('')}</ul></div>`;
  cancelAnimationFrame(counter);
  if(animate&&!reduced.matches){
    const el=$('scoreDetail').querySelector('.score'), start=performance.now();
    function tick(t){
      const ratio=Math.min(1,Math.max(0,(t-start)/420));
      el.textContent=ratio===1?score:(score*(1-(1-ratio)**3)).toFixed(1);
      if(ratio<1) counter=requestAnimationFrame(tick);
    }
    counter=requestAnimationFrame(tick);
  }
}
$('peopleList').onclick=e=>{
  const btn=e.target.closest('[data-id]');
  if(!btn||!result) return;
  selected=Number(btn.dataset.id);
  pinnedStep=false;
  renderFeedback(true);
  if(!session && !nearestFrame(video.currentTime)?.people.some(p=>p.id===selected)){
    const first=result.frames.find(f=>f.people.some(p=>p.id===selected));
    if(first) video.currentTime=first.t;
  }
  draw(true);
};
async function task(work){
  if(request||session) return;
  const controller=new AbortController();
  request=controller;
  enable();
  try{await work(controller.signal)}
  catch(e){if(!controller.signal.aborted) status(e.message,'error')}
  finally{
    request=null;enable();$('runBtn').classList.remove('busy');
  }
}
$('importBtn').onclick=()=>$('file').click();
$('file').onchange=()=>{
  const file=$('file').files[0];
  if(!file)return;
  $('file').value='';
  task(async signal=>{
    const body=new FormData();body.append('file',file);
    status('正在导入视频…','busy');
    const {video:item}=await api('/api/upload',{method:'POST',body,signal});
    meta.videos.push(item);
    $('videoSelect').add(new Option(item.name,item.id));
    loadVideo(item);flash($('videoSelect'));
  });
};
function analyze(force){
  if(!current)return;
  task(async signal=>{
    status('正在提交…','busy',0);
    $('runBtn').classList.add('busy');
    const resp=await post('/api/analyze',{video_id:current.id,sample_fps:6,force},signal);
    let data=resp;
    while(!resp.cached){
      data=await api('/api/job/'+resp.job_id,{signal});
      if(data.status==='done') break;
      if(data.status!=='running') throw Error(data.error||'分析失败，请重试。');
      status(data.message+' · '+Math.round(data.progress*100)+'%','busy',data.progress);
      await new Promise(resolve=>setTimeout(resolve,550));
    }
    result=data.result;pinnedStep=false;cover(false);
    const here=nearestFrame(video.currentTime);
    selected=result.people.find(p=>here?.people.some(q=>p.id===q.id))?.id;
    const dancers=result.people.filter(p=>p.role==='表演者').length;
    status('分析完成 · 共 '+result.people.length+' 人，表演者 '+dancers+' 人','ok',1);
    viewScores(true);renderFeedback(true);draw(true);transport();
  });
}
$('runBtn').onclick=()=>analyze(false);
$('forceBtn').onclick=()=>analyze(true);

async function stopCamera(leaving=false){
  const s=session;
  if(!s||s.closing) return;
  s.closing=true;enable();
  clearTimeout(s.timer);
  if(leaving) s.controller.abort();
  s.stream?.getTracks().forEach(t=>t.stop());
  if(s.stream){
    video.pause();video.srcObject=null;
    video.muted=s.muted;
    $('transport').hidden=false;$('badge').hidden=true;
    if(current){
      video.src=current.url;
      video.playbackRate=Number($('speed').value);
      if(s.time) video.currentTime=s.time;
    }
    result=null;
  }
  $('camBtn').innerHTML=icon('camera')+'打开摄像头';
  $('camBtn').classList.remove('on');
  $('status').removeAttribute('aria-live');
  status('摄像头已关闭','ok');
  try{
    // 先释放本机镜头，再等待当前请求结束，避免晚到的帧重启已停止的会话。
    if(!leaving && s.pending){
      const timeout=setTimeout(()=>s.controller.abort(),1800);
      try{await s.pending.catch(()=>{})}finally{clearTimeout(timeout)}
    }
    if(s.started) await api('/api/live/stop',{method:'POST',keepalive:true,signal:AbortSignal.timeout(5000)});
  }catch{status('摄像头已关闭，本地服务未响应。','error')}
  finally{
    s.controller.abort();
    session=null;
    if(s.stream){
      result=s.result;selected=s.selected;pinnedStep=s.pinnedStep;
      if(result) renderFeedback();else clearFeedback();
      showAction(s.action,true);viewScores(s.scores);
    }
    cover(s.cover);enable();draw(true);updateClock();transport();
  }
}
async function sendFrame(s){
  if(s!==session||s.closing)return;
  try{
    if(!video.videoWidth || video.readyState<2)return;
    const scale=Math.min(1,960/video.videoWidth);
    capture.width=Math.round(video.videoWidth*scale);
    capture.height=Math.round(video.videoHeight*scale);
    capture.getContext('2d').drawImage(video,0,0,capture.width,capture.height);
    const blob=await new Promise(resolve=>capture.toBlob(resolve,'image/jpeg',.72));
    if(s.closing)return;
    s.pending=api('/api/live/frame',{method:'POST',body:blob,signal:s.controller.signal});
    const data=await s.pending;
    if(s!==session||s.closing)return;
    result=data;
    renderFeedback();draw(true);
    const p=data.current.find(row=>row.id===selected)||data.current[0];
    status('已识别 '+data.frames+' 帧 · '+(p?p.id+' 号 '+p.action+' '+p.pose_score+' 分':'等待人物入镜'),'ok');
  }catch(e){if(s===session&&!s.closing)status('实时分析中断，'+e.message,'error')}
  finally{if(s===session&&!s.closing) s.timer=setTimeout(()=>sendFrame(s),80)}
}
async function startCamera(){
  const s=session={controller:new AbortController(),cover:usingCover,muted:video.muted,action,result,selected,scores:!$('feedback').hidden};
  enable();$('camBtn').innerHTML=icon('stop')+'关闭摄像头';$('camBtn').classList.add('on');
  status('正在打开摄像头…','busy');
  try{
    const stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:720}},audio:false});
    if(session!==s||s.closing){stream.getTracks().forEach(t=>t.stop());return}
    s.stream=stream;s.time=video.currentTime;s.pinnedStep=pinnedStep;
    stream.getVideoTracks()[0].onended=()=>{if(session===s)stopCamera()};
    video.pause();video.removeAttribute('src');video.muted=true;
    video.srcObject=stream;result=null;selected=null;
    cover(false);draw(true);$('transport').hidden=true;
    clearFeedback('准备实时识别，请全身入镜。');viewScores(true);
    await video.play();
    if(s.closing)return;
    s.started=true;
    s.pending=api('/api/live/start',{method:'POST',signal:s.controller.signal});
    await s.pending;
    if(s.closing)return;
    $('status').setAttribute('aria-live','off');
    $('badge').hidden=false;$('badge').textContent='实时分析中';
    sendFrame(s);
  }catch(e){
    if(s.closing)return;
    await stopCamera();
    status(s.started?e.message:'摄像头不可用，请检查设备、权限和占用情况。','error');
  }
}
$('camBtn').onclick=()=>session?stopCamera():startCamera();
window.addEventListener('pagehide',()=>{request?.abort();video.pause();stopCamera(true)});
enable();
api('/api/meta').then(data=>{
  meta=data;
  teacher=data.videos.find(v=>v.id==='sample:教学视频.mp4');
  connected();
  $('model').textContent=$('engine').textContent=data.algorithm.pose+' · '+data.model+' · '+data.device.toUpperCase();
  options($('videoSelect'),data.videos);
  $('seqList').innerHTML=data.standards.map((std,i)=>`<button class="seq-item" data-action="${std.id}" title="${std.summary}">
    <small>${pad(i+1)}</small>${figure(i)}<b>${std.name}</b><time>${clock(std.teach_time)}</time>${icon('play')}</button>`).join('');
  if(data.videos.length) loadVideo(data.videos[0]);
  else{status('请先导入视频');clearFeedback();showAction(data.standards[0]);enable()}
}).catch(e=>{$('meta').textContent='服务不可用';status(e.message,'error')});
