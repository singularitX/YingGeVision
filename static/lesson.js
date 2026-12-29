'use strict';
const video=$('video'), canvas=$('overlay'), ctx=canvas.getContext('2d');
const bones=[[5,6],[5,7],[7,9],[6,8],[8,10],[5,11],[6,12],[11,12],[11,13],[13,15],[12,14],[14,16],[0,5],[0,6]];
const capture=document.createElement('canvas');
const replay=$('replay');
let practice,playingClip,reviewFrame;
let meta, current, teacher, result, selected, action, session, request;
let activeKey='', drawn, usingCover=false, pinnedStep=false;
const stories=new Map();
let shownRow,shownKind,skeletonIds=null;
const cameraOn=()=>session?.source==='camera';
const videoOn=()=>session?.source==='video';
const clock=t=>[Math.floor(t/60),Math.floor(t%60)].map(x=>String(x).padStart(2,'0')).join(':');
const pad=n=>String(n).padStart(2,'0');
function status(text,style=''){
  $('status').className='dot '+style;
  $('status').textContent=text;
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
  $('cover').hidden=!on||!!playingClip;
  $('centerPlay').hidden=!on||!!playingClip;
}
function enable(){
  $('runBtn').hidden=!!session||!!playingClip;
  $('runBtn').disabled=!!request||!!session||!current;
  $('stopAnalysis').hidden=!videoOn();
  $('stopAnalysis').disabled=!!session?.closing;
  $('importBtn').disabled=!meta||!!request||!!session;
  $('videoSelect').disabled=!meta||!!request||!!session;
  const locked=!!session?.closing||!!session?.switching;
  $('camBtn').disabled=!meta||!!request||videoOn()||locked;
  $('recordBtn').hidden=!cameraOn()||!session.id||!!practice?.active||!window.MediaRecorder;
  $('recordBtn').disabled=locked;
  $('recordBtn').textContent=session?.reviewing?'继续录制':'开始录制';
  $('recordBtn').title=session?.reviewing?'录制下一段，保留本轮累计分':'开始新一轮评分，只在本页录制画面，不录音';
  $('recordBtn').classList.toggle('primary',!session?.reviewing);
  $('pauseRecord').hidden=!practice?.active;
  $('finishRecord').hidden=!cameraOn()||!(practice?.active||session.reviewing);
  $('pauseRecord').disabled=$('finishRecord').disabled=locked;
  $('backToLesson').hidden=!playingClip||!!session;
  $('openReview').hidden=!!session||!!playingClip||!practice?.clips.length;
  $('seqList').querySelectorAll('button').forEach(b=>b.disabled=!!request||!!session||!teacher);
}
function clearFeedback(message='点击「开始实时分析」，查看每个人的评分与纠正建议。'){
  shownRow=null;
  $('peopleCount').hidden=true;
  $('historyBtn').hidden=true;
  $('skeletonScope').hidden=true;
  $('kindControl').hidden=true;
  $('peopleList').replaceChildren();
  $('scoreDetail').textContent=message;
}
function loadVideo(item){
  discardPractice();
  skeletonIds=null;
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
  status('就绪 · 可从当前位置实时分析','ok');
  enable(); draw(true);
}
$('videoSelect').onchange=()=>loadVideo(meta.videos.find(v=>v.id===$('videoSelect').value));
$('seqList').onclick=e=>{
  const target=e.target.closest('[data-action]');
  if(!target||session||request||!teacher) return;
  const step=meta.standards.find(s=>s.id===target.dataset.action);
  hideClip();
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
  if(cameraOn()||!current) return;
  cover(false);
  if(video.paused) video.play().catch(e=>{if(e.name!=='AbortError') status('无法播放，请检查视频格式。','error')});
  else video.pause();
}
function updateClock(){
  if(cameraOn())return;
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
  $('centerPlay').hidden=playing||!!session||!!playingClip||!usingCover;
  if(playing){pinnedStep=false;cover(false)}
  if(videoOn()&&!session.closing){
    if(playing)scheduleFrame(session);
    else cancelFrame(session);
    liveStatus(session);
  }
}
function sound(){
  const off=video.muted||!video.volume;
  $('sound').innerHTML=icon(off?'mute':'sound');
  $('sound').setAttribute('aria-label',off?'取消静音':'静音');
  $('volume').value=off?0:video.volume;
}
video.controls=false;
video.onclick=$('centerPlay').onclick=$('playBtn').onclick=toggleVideo;
video.onplay=()=>{
  if(!session&&result&&!result.cameraReport){resetView();status('普通播放 · 实时推理未开启','ok')}
  transport();
};
video.onpause=transport;
video.onended=()=>{if(videoOn())stopSession(session)};
video.onseeking=()=>{
  if(cameraOn()||result?.cameraReport)return;
  if(videoOn()){
    session.generation++;
    session.seek=true;
    session.lastTime=null;
    session.still=false;
    cancelFrame(session);
  }
  if(result)resetView(videoOn()?'正在定位新画面…':undefined);
  if(!session&&!pinnedStep)status('就绪 · 可从当前位置实时分析','ok');
};
video.ontimeupdate=updateClock;
video.onloadedmetadata=()=>{updateClock();draw(true)};
video.onseeked=()=>{
  if(!videoOn()||session.closing)return;
  // 暂停后手动定位只识别该画面一次，不重复发送静止帧。
  if(video.paused){session.still=true;sendFrame(session,video.currentTime)}
  else scheduleFrame(session);
};
video.onerror=()=>{
  if(cameraOn())return;
  if(videoOn())stopSession(session,false,'播放失败，请检查视频编码或更换视频。');
  else status('播放失败，请检查视频编码或更换视频。','error');
};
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
// 校正只影响本次结果的类别、标注及所用评分规则，保留原始轨迹。
function kindOf(p){return result.overrides?.[p.id]||p.kind}
function labelOf(p){
  const kind=kindOf(p);
  const number=kind===p.kind?pad(p.number):'M'+pad(p.id);
  return (kind==='robot'?'机器人 ':'真人 ')+number;
}
function counts(rows){
  const robots=rows.filter(p=>kindOf(p)==='robot').length;
  return '真人 '+(rows.length-robots)+' · 机器人 '+robots;
}
function draw(force=false,animate=false){
  // 摄像头结算仅保留统计，不能把最后一帧骨架画在恢复的教学视频上。
  const media=playingClip?replay:video;
  const frame=playingClip?reviewFrame:!usingCover&&!result?.cameraReport&&result;
  if(!force && frame===drawn) return;
  drawn=frame;
  const {width:w,height:h}=media.getBoundingClientRect();
  const dpr=Math.min(devicePixelRatio,2);
  if(canvas.width!==Math.round(w*dpr)) canvas.width=Math.round(w*dpr);
  if(canvas.height!==Math.round(h*dpr)) canvas.height=Math.round(h*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  if(result)renderFeedback(result.cameraReport?null:frame,animate);
  if(playingClip)describePose();
  if(!frame || !media.videoWidth || !frame.width || !frame.height) return;
  const focus=frame.people.find(p=>p.id===selected)||(!selected && frame.people[0]);
  const standard=focus&&meta.standards.find(s=>s.id===focus.action_id);
  if(!pinnedStep){
    if(standard)showAction(standard);
    else if(action)$('phase').textContent='示范参考 · '+clock(action.teach_time);
    if(standard)$('phase').textContent=standard.phase+' · '+clock(standard.teach_time);
  }
  const presence=$('scoreDetail').querySelector('.presence');
  if(presence&&!playingClip){
    if(!focus)presence.textContent='当前画面未检测到该目标，以下为累计记录。';
    else{
      const score=focus.pose_score!=null&&focus.action_id!=='other'?' · 匹配 '+focus.pose_score+' 分':'';
      presence.textContent='当前 · '+focus.action+score;
    }
  }
  if($(playingClip?'reviewBone':'boneBtn').getAttribute('aria-pressed')!=='true') return;
  // 使用 video 的固有比例定位内容框，再把检测帧坐标投影到内容框。
  const scale=Math.min(w/media.videoWidth,h/media.videoHeight);
  const vw=media.videoWidth*scale, vh=media.videoHeight*scale;
  const sx=vw/frame.width,sy=vh/frame.height;
  ctx.save();ctx.translate((w-vw)/2,(h-vh)/2);
  ctx.beginPath();ctx.rect(0,0,vw,vh);ctx.clip();
  const labels=[];
  const visible=frame.people.filter(p=>!skeletonIds||skeletonIds.has(p.id));
  for(const person of visible.sort((a,b)=>Number(b===focus)-Number(a===focus))){
    const active=person===focus, robot=kindOf(person)==='robot';
    const ink=robot?'#075e87':'#a82d1c', accent=robot?'#67e5ff':'#ffb56b';
    ctx.globalAlpha=active?1:.87;
    ctx.lineCap='round';ctx.beginPath();
    for(const [a,b] of bones){
      const p=person.kpts[a],q=person.kpts[b];
      if(!p||!q||p[2]<.25||q[2]<.25)continue;
      ctx.moveTo(p[0]*sx,p[1]*sy);ctx.lineTo(q[0]*sx,q[1]*sy);
    }
    ctx.strokeStyle='#121c23bd';ctx.lineWidth=active?4.6:3.2;ctx.stroke();
    ctx.strokeStyle=accent;ctx.lineWidth=active?2.8:1.8;ctx.stroke();
    ctx.fillStyle=ink;ctx.strokeStyle='#fff';ctx.lineWidth=1;
    for(const [i,[x,y,c]] of person.kpts.entries()){
      if(i>0&&i<5)continue;
      if(c<.25)continue;
      const r=active?3:2;
      ctx.beginPath();
      if(robot)ctx.rect(x*sx-r,y*sy-r,2*r,2*r);
      else ctx.arc(x*sx,y*sy,r,0,Math.PI*2);
      ctx.fill();ctx.stroke();
    }
    ctx.font='600 12px "PingFang SC","Microsoft YaHei",sans-serif';
    const text=visible.length>3&&!active?labelOf(person).split(" ")[1]:labelOf(person),width=Math.ceil(ctx.measureText(text).width)+18;
    const x=Math.max(0,Math.min((person.box[0]+person.box[2])*sx/2-width/2,vw-width));
    const top=Math.max(2,person.box[1]*sy-27);
    const y=[0,-25,25,-50,50].map(d=>top+d).find(y=>y>=0&&y+22<=vh&&
      labels.every(l=>x+width+2<l.x||x>l.x+l.width+2||Math.abs(y-l.y)>23));
    if(y!==undefined)labels.push({x,y,width,ink,robot,text,active});
  }
  ctx.globalAlpha=1;
  for(const {x,y,width,ink,robot,text,active} of labels){
    ctx.beginPath();ctx.roundRect(x,y,width,22,robot?4:11);
    ctx.fillStyle=ink;ctx.fill();
    if(active){ctx.strokeStyle='white';ctx.lineWidth=1.5;ctx.stroke()}
    ctx.fillStyle='white';ctx.fillText(text,x+9,y+15);
  }
  ctx.restore();
}

// 首次或当前目标离场时，优先关注画面中央、身体较完整的目标。
function defaultSubject(people,visible){
  const options=new Set(people.map(p=>p.id));
  let best=people[0].id,rank=-1;
  for(const row of visible){
    if(!options.has(row.id))continue;
    const [x,y,r,b]=row.box;
    const centered=1-Math.abs((x+r)/(2*result.width)-.5);
    const clipped=x<=1||r>=result.width-1||y<=1||b>=result.height-1;
    const score=centered*(b-y)/result.height*row.conf*(clipped ? .5 : 1)+(skeletonIds?.has(row.id)?2:0);
    if(score>rank){best=row.id;rank=score}
  }
  return best;
}

function renderFeedback(frame,animate){
  const history=result.summary;
  const visible=frame?.people||[];
  const summaries=new Map(history.map(p=>[p.id,p]));
  // 空镜时暂显累计分，重新入镜后沿用原来的当前/累计选择。
  const report=result.cameraReport;
  const autoHistory=report||(cameraOn()&&!visible.length);
  const people=autoHistory||result.historyOpen?history:visible.map(p=>summaries.get(p.id)||p).sort((a,b)=>a.id-b.id);
  if(!people.length){
    clearFeedback(report?'本次练习未采集到足够的画面，无法评分。请保持全身入镜后重试。':
      history.length?'当前画面未检测到目标，可查看累计记录。':
      cameraOn()?'请让练习者或机器人全身入镜。':'当前画面未检测到目标。');
  }
  $('peopleCount').textContent=report?(session?.reviewing?'暂停复盘':'摄像头练习总结')+'　'+counts(history):'当前可见　'+counts(visible);
  $('peopleCount').hidden=!frame&&!report;
  const toggle=$('historyBtn');
  toggle.hidden=autoHistory||!history.length||(!result.historyOpen&&history.length===visible.length&&visible.every(p=>summaries.has(p.id)));
  toggle.textContent=result.historyOpen?'返回当前':'累计记录 '+history.length;
  toggle.setAttribute('aria-pressed',String(!!result.historyOpen));
  $('skeletonScope').hidden=report||(!people.length&&!skeletonIds);
  $('showAll').setAttribute('aria-pressed',String(!skeletonIds));
  $('multiPick').setAttribute('aria-pressed',String(!!skeletonIds));
  $('scopeLabel').textContent=skeletonIds?'已选 '+skeletonIds.size+' · 点编号选择':'骨架显示';
  $('peopleList').classList.toggle('picking',!!skeletonIds);
  if(!people.length)return;
  if(!people.some(p=>p.id===selected))selected=defaultSubject(people,visible);
  const ids=people.map(p=>p.id+labelOf(p)).join(',');
  if($('peopleList').dataset.ids!==ids||!$('peopleList').childElementCount){
    $('peopleList').dataset.ids=ids;
    $('peopleList').innerHTML=['human','robot'].map(kind=>{
      const group=people.filter(p=>kindOf(p)===kind);
      if(!group.length)return '';
      return `<div class="subjectGroup" data-kind="${kind}">${group.map(p=>`<button data-id="${p.id}">${labelOf(p)}</button>`).join('')}</div>`;
    }).join('');
  }
  for(const button of $('peopleList').querySelectorAll('button')){
    const id=Number(button.dataset.id);
    button.setAttribute('aria-pressed',String(skeletonIds?skeletonIds.has(id):id===selected));
    button.setAttribute('aria-current',String(id===selected));
  }
  const raw=people.find(p=>p.id===selected),kind=kindOf(raw);
  if(raw===shownRow&&kind===shownKind&&!animate)return;
  shownRow=raw;shownKind=kind;
  const p={...raw,...raw.profiles?.[kind]};
  const instant=!summaries.has(p.id);
  if(instant){
    p.role=kind==='robot'?'当前动作':'当前姿态';
    if(kind==='robot')p.tips=['积累足够的标准动作帧后显示动作相似度。'];
  }
  $('kindControl').hidden=false;
  $('kindChoice').value=result.overrides?.[selected]||'auto';
  $('scoreDetail').dataset.kind=kind;
  const dims=Object.entries(p.dim_labels||{}).map(([key,name])=>`<div class="meter">${name}<i><span style="width:${p.dims[key]}%"></span></i><b>${p.dims[key]}</b></div>`).join('');
  const actions=p.top_actions?.map(a=>a.name+' '+a.count+' 帧').join('、')||p.action;
  const score=p.score??(kind==='robot'?null:p.pose_score);
  const summary=p.valid!=null?'有效 '+p.valid+' 帧 · 识别到 '+p.coverage+' / '+meta.standards.length+' 式':'本次累计识别 '+p.frames+' 帧';
  const formula=report&&kind==='human'&&p.pose_mean!=null?`<details class="formula"><summary>综合分怎么算？</summary>
    <p class="sub">模板匹配均分 ${p.pose_mean}，占 34%。上肢占 18%，下盘占 16%，协调和完整度各占 12%，稳定性占 8%。完整度与识别到的动作种类有关。阶段分仅反映对应动作的匹配度。</p>
    ${p.role==='观众/陪练'?'<p class="sub">该目标被判为观众或陪练，完整度按 80% 计算，综合分再乘以 0.72。</p>':''}</details>`:'';
  $('scoreDetail').innerHTML=`<div class="${animate?'reveal':''}">
    <div class="scoreHead"><b>${labelOf(p)} · ${report&&kind==='human'?'综合评分':p.role||'识别中'}</b><div>${score==null?'<small>暂不评分</small>':`<strong class="score">${score}</strong><small>分</small>`}</div></div>
    ${instant?'':`<p class="sub presence">${report?summary:''}</p>`}
    ${report?'<div id="phaseScores"></div>':`<p class="sub">${actions||'过渡动作为主'}</p>`}${dims}${formula}
    <h3>${kind==='robot'?'评分说明':'纠正建议'}</h3><ul>${p.tips.map(t=>'<li>'+t+'</li>').join('')}</ul></div>`;
  if(report)renderPhases(p.id,kind);
}
$('showAll').onclick=()=>{
  skeletonIds=null;
  $('boneBtn').setAttribute('aria-pressed','true');
  draw(true);
};
$('multiPick').onclick=()=>{
  if(!skeletonIds)skeletonIds=new Set(selected?[selected]:[]);
  $('boneBtn').setAttribute('aria-pressed','true');
  draw(true);
};
$('historyBtn').onclick=()=>{
  if(!result)return;
  result.historyOpen=!result.historyOpen;
  if(session)session.historyOpen=result.historyOpen;
  draw(true);
};
$('kindChoice').onchange=e=>{
  if(!result||!selected)return;
  result.overrides??={};
  if(e.target.value==='auto')delete result.overrides[selected];
  else result.overrides[selected]=e.target.value;
  if(session)liveStatus(session);
  draw(true);
};
$('peopleList').onclick=e=>{
  const btn=e.target.closest('[data-id]');
  if(!btn||!result) return;
  selected=Number(btn.dataset.id);
  if(skeletonIds){
    if(skeletonIds.has(selected))skeletonIds.delete(selected);
    else skeletonIds.add(selected);
    $('boneBtn').setAttribute('aria-pressed','true');
  }
  pinnedStep=false;
  draw(true,true);
};
function showReport(s,summary){
  result={cameraReport:true,summary,overrides:s.overrides};
  skeletonIds=null;
  shownRow=null;
  draw(true);
  viewScores(true);
  $('feedback').scrollTop=0;
}

function renderPhases(id,kind){
  const rows=practice.breakdown(id);
  const links=rows.some(r=>r.target?.clip?.url);
  const panel=$('phaseScores');
  panel.dataset.kind=kind;
  panel.innerHTML=`<h3>阶段动作匹配度</h3><div class="phase-grid">${rows.map(({name,count,score,target},i)=>
    `<button data-phase="${i}" ${target?.clip?.url?'':'disabled'}><span>${name}</span><b>${score??'—'}</b><small>${count?count+' 帧':'未识别'}</small></button>`
  ).join('')}</div><p>按标准动作帧取平均，少于 3 帧不评分。${links?'点击分数定位到该阶段匹配分最低的一帧。':''}</p>`;
}
$('feedback').onclick=e=>{
  const b=e.target.closest('button[data-phase]');
  if(!b||b.disabled)return;
  const {clip,time}=practice.breakdown(selected)[Number(b.dataset.phase)].target;
  openClip(clip,time);
  if(matchMedia('(max-width:940px)').matches)$('stage').scrollIntoView({block:'start'});
};

function describePose(){
  const p=reviewFrame?.people.find(row=>row.id===selected);
  const scored=p?.pose_score!=null&&p.action_id!=='other';
  $('poseReadout').textContent=p?labelOf(p)+' · '+p.action+(scored?' · 匹配 '+p.pose_score+' 分':''):
    reviewFrame?'该帧未检测到所选目标':'该时刻没有对应的识别帧';
  $('poseTip').textContent=p&&kindOf(p)==='human'&&p.tips.length?p.tips.join(' '):
    '上、下一帧按实时识别的采样点定位。复盘不重复计分。';
}
function syncReview(force=false){
  if(!playingClip)return;
  const {frames,duration}=playingClip;
  const t=replay.currentTime;
  const length=Number.isFinite(replay.duration)&&replay.duration>0?replay.duration:duration;
  $('reviewSeek').max=length||1;
  $('reviewSeek').value=t;
  $('reviewTime').textContent=clock(t)+'.'+pad(Math.floor(t*100)%100)+' / '+clock(length);
  const i=PracticeReview.nearest(frames,t);
  const near=frames[i];
  reviewFrame=near&&Math.abs(near.time-t)<=.25?near:null;
  $('prevPose').disabled=!frames.length||frames[0].time>=t-.002;
  $('nextPose').disabled=!frames.length||frames.at(-1).time<=t+.002;
  draw(force);
}
function seekReview(time){
  replay.pause();
  replay.currentTime=Math.max(0,time);
  syncReview(true);
}
function openClip(clip,time=0){
  if(!clip?.url)return;
  video.pause();
  replay.pause();
  $('video').hidden=$('cover').hidden=$('centerPlay').hidden=$('transport').hidden=true;
  $('reviewBar').hidden=$('reviewInfo').hidden=replay.hidden=false;
  $('clipList').replaceChildren(...practice.clips.map((c,i)=>new Option('第 '+pad(i+1)+' 段 · '+clock(c.duration),i)));
  $('clipList').value=clip.index;
  $('saveClip').href=clip.url;
  $('saveClip').download='英歌练习-'+pad(clip.index+1)+'.'+clip.ext;
  if(playingClip!==clip){
    playingClip=clip;
    reviewFrame=null;
    replay.onloadedmetadata=()=>{
      if(playingClip!==clip)return;
      replay.playbackRate=Number($('reviewSpeed').value);
      seekReview(time);
    };
    replay.src=clip.url;
    syncReview(true);
  }else seekReview(time);
  enable();
}
function hideClip(){
  if(!playingClip)return;
  playingClip=reviewFrame=null;
  replay.pause();
  replay.onloadedmetadata=null;
  replay.removeAttribute('src');replay.load();
  replay.hidden=$('reviewBar').hidden=$('reviewInfo').hidden=true;
  $('saveClip').removeAttribute('href');
  video.hidden=false;
  $('transport').hidden=cameraOn();
  cover(!cameraOn()&&usingCover);
  enable();draw(true);
}
function discardPractice(){
  hideClip();
  practice?.dispose();
  practice=null;
  $('openReview').hidden=true;
}
$('backToLesson').onclick=()=>{hideClip();status('练习总结已保留 · 可回看录像','ok')};
$('openReview').onclick=()=>{openClip(practice.clips[0]);viewScores(true);status('录像复盘 · 不重复计分','ok')};
$('clipList').onchange=e=>openClip(practice.clips[Number(e.target.value)]);
$('reviewPlay').onclick=replay.onclick=()=>replay.paused?replay.play().catch(()=>status('录像无法播放，请下载本段查看。','error')):replay.pause();
$('reviewSeek').oninput=e=>seekReview(Number(e.target.value));
$('reviewSpeed').onchange=e=>replay.playbackRate=Number(e.target.value);
$('reviewBone').onclick=()=>{
  $('reviewBone').setAttribute('aria-pressed',String($('reviewBone').getAttribute('aria-pressed')!=='true'));
  draw(true);
};
function stepReview(direction){
  const frames=playingClip.frames;
  const t=replay.currentTime;
  let i=PracticeReview.nearest(frames,t);
  if(!frames.length)return;
  if((frames[i].time-t)*direction<=.002)i+=direction;
  if(frames[i])seekReview(frames[i].time);
}
$('prevPose').onclick=()=>stepReview(-1);
$('nextPose').onclick=()=>stepReview(1);
let playbackTick;
function reviewTransport(){
  const paused=replay.paused;
  $('reviewPlay').innerHTML=icon(paused?'play':'pause');
  $('reviewPlay').setAttribute('aria-label',paused?'播放录像':'暂停录像');
  cancelAnimationFrame(playbackTick);
  function tick(){
    syncReview();
    if(!replay.paused&&playingClip)playbackTick=requestAnimationFrame(tick);
  }
  tick();
}
replay.onplay=replay.onpause=reviewTransport;
replay.onseeked=replay.onloadeddata=()=>syncReview(true);
replay.onerror=()=>{if(playingClip)status('录像无法播放，请下载本段查看。','error')};
new ResizeObserver(()=>{if(playingClip)draw(true)}).observe(replay);

async function switchRecording(pause){
  const s=session;
  if(!cameraOn()||!s.id||s.switching||s.closing)return;
  s.switching=true;
  cancelFrame(s);enable();
  try{
    if(pause){
      const done=practice.finish();
      video.pause();
      $('badge').hidden=true;
      const [clip]=await Promise.all([done,s.pending]);
      if(s.closing)return;
      s.reviewing=true;
      showReport(s,s.summary||[]);
      if(clip?.url)openClip(clip,clip.frames.at(-1)?.time||0);
      status(clip?.url?'练习已暂停 · 摄像头仍开启':'本段过短或录制失败，评分已保留',clip?.url?'ok':'error');
    }else{
      if(s.reviewing){
        await video.play();
        if(s.closing)return;
        practice.start(s.stream);
        hideClip();
        s.reviewing=false;
        s.seek=true;
      }else{
        // 预览期间可能已识别到准备动作。开录时另建会话，让总分和录像从同一刻开始。
        await s.pending;
        if(s.closing)return;
        const {session_id:id}=await post('/api/live/start',{source:'camera'});
        const release=token=>api('/api/live/stop',{method:'POST',headers:{'X-Session-ID':token},keepalive:true}).catch(()=>{});
        if(s.closing){release(id);return}
        try{practice.start(s.stream)}catch(e){release(id);throw e}
        release(s.id);
        s.id=id;s.overrides={};s.frames=0;s.summary=[];
        s.historyOpen=false;skeletonIds=null;selected=null;
        practice.rows.clear();
      }
      practice.recorder.onerror=()=>stopSession(s,false,'录制中断，已保留可用的评分。');
      s.lastTime=null;s.recordError=false;
      resetView('正在录制，请全身入镜。');
      viewScores(true);
    }
  }catch{
    if(s.reviewing)video.pause();
    s.recordError=true;
    status('录制失败，已保留评分。','error');
  }finally{
    s.switching=false;
    if(s===session&&!s.closing){
      if(s.finishRequested)stopSession(s,false,s.finishError);
      else{enable();liveStatus(s);scheduleFrame(s)}
    }
  }
}
$('recordBtn').onclick=()=>switchRecording(false);
$('pauseRecord').onclick=()=>switchRecording(true);
$('finishRecord').onclick=()=>stopSession(session);

async function task(work){
  if(request||session) return;
  const controller=new AbortController();
  request=controller;
  enable();
  try{await work(controller.signal)}
  catch(e){if(!controller.signal.aborted) status(e.message,'error')}
  finally{
    request=null;enable();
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
function resetView(message){
  result=null;selected=null;
  clearFeedback(message);
  draw(true);
}
function newSession(source){
  const s=session={
    source,controller:new AbortController(),overrides:{},generation:0,frames:0,
    lastTime:null,historyOpen:false,cover:usingCover,muted:video.muted,time:video.currentTime,
  };
  enable();
  return s;
}
function liveStatus(s){
  if(s!==session||s.closing||s.reviewing||s.switching||!s.id)return;
  const paused=video.paused&&!cameraOn();
  $('badge').hidden=false;
  $('badge').classList.toggle('paused',paused);
  const recording=practice?.active;
  $('badge').textContent=recording?'录制中 · '+clock((performance.now()-recording.start)/1000):paused?'推理已暂停':'实时推理';
  const latency=s.frames?' · '+Math.round(s.ms)+' ms/帧':'';
  const hint=cameraOn()&&!recording?(s.recordError?' · 录制失败':window.MediaRecorder?' · 开录后重新计分，仅录画面':' · 当前浏览器不支持录制'):'';
  status((paused?'已暂停':'实时推理')+' · '+s.frames+' 帧'+latency+hint,'ok');
}
async function openSession(s){
  if(s.source==='video')discardPractice();
  skeletonIds=null;
  resetView('准备识别当前画面…');
  pinnedStep=false;
  cover(false);viewScores(true);
  $('status').setAttribute('aria-live','off');
  s.opening=post('/api/live/start',{source:s.source});
  s.id=(await s.opening).session_id;
  if(s.closing||session!==s)return;
  enable();
  liveStatus(s);
  if(!video.paused||s.still)sendFrame(s,video.currentTime);
  scheduleFrame(s);
}
function cancelFrame(s){
  if(s.next==null)return;
  if(video.cancelVideoFrameCallback)video.cancelVideoFrameCallback(s.next);
  else cancelAnimationFrame(s.next);
  s.next=null;
}
// 只取浏览器正在呈现的帧。模型繁忙时丢弃过时画面，禁止排队、预读和重复推理。
function scheduleFrame(s){
  if(s!==session||s.closing||s.switching||s.reviewing||!s.id||s.next!=null||video.paused||video.seeking)return;
  const tick=(_,info)=>{
    s.next=null;
    if(s!==session||s.closing||video.paused||video.seeking)return;
    const stamp=info?.mediaTime??video.currentTime;
    if(!s.pending && (s.lastTime===null||Math.abs(stamp-s.lastTime)>=.065))sendFrame(s,stamp);
    scheduleFrame(s);
  };
  s.next=video.requestVideoFrameCallback?video.requestVideoFrameCallback(tick):requestAnimationFrame(tick);
}
function sendFrame(s,stamp){
  if(s!==session||s.closing||s.switching||s.reviewing||!s.id||s.pending||video.seeking||!video.videoWidth||video.readyState<2)return;
  const generation=s.generation;
  const clip=practice?.active;
  const time=clip?(performance.now()-clip.start)/1000:0;
  s.still=false;
  s.lastTime=stamp;
  const active=()=>s===session&&!s.closing&&s.generation===generation;
  s.pending=(async()=>{
    const max=s.source==='camera'?1280:1920;
    const scale=Math.min(1,max/Math.max(video.videoWidth,video.videoHeight));
    const w=Math.round(video.videoWidth*scale),h=Math.round(video.videoHeight*scale);
    if(capture.width!==w)capture.width=w;
    if(capture.height!==h)capture.height=h;
    capture.getContext('2d').drawImage(video,0,0,w,h);
    const blob=await new Promise(resolve=>capture.toBlob(resolve,'image/jpeg',.94));
    if(!active())return;
    if(!blob)throw Error('无法读取当前画面。');
    const headers={'X-Session-ID':s.id,'X-Frame-Time':String(stamp),'X-Seek':s.seek?'1':'0'};
    const data=await api('/api/live/frame',{method:'POST',body:blob,headers,signal:s.controller.signal,cache:'no-store'});
    if(s===session&&generation===s.generation&&s.source==='camera'){
      practice.add(data,clip,time);
      s.summary=data.summary;
    }
    if(!active())return;
    s.seek=false;
    s.frames=data.frames;s.ms=data.inference_ms;
    result={...data,overrides:s.overrides,historyOpen:s.historyOpen};
    draw(true);
    liveStatus(s);
  })().catch(e=>{
    if(active())stopSession(s,false,'实时推理已停止，'+e.message);
  }).finally(()=>{
    s.pending=null;
    if(s.still&&video.paused&&!s.closing)sendFrame(s,video.currentTime);
  });
}
async function stopSession(s,leaving=false,error=''){
  if(!s||s.closing)return;
  if(s.switching&&!leaving){
    s.finishRequested=true;
    if(error)s.finishError=error;
    return;
  }
  s.closing=true;cancelFrame(s);enable();
  const lastClip=s.stream&&practice?.finish();
  if(s.stream)s.stream.getTracks().forEach(t=>t.stop());
  if(s.source==='video'||s.stream)video.pause();
  if(leaving||error)s.controller.abort();
  $('badge').hidden=true;
  $('status').removeAttribute('aria-live');
  let finalScores;
  try{
    if(s.opening){
      const id=s.id||(await s.opening).session_id;
      if(!leaving&&s.pending&&!error)await s.pending;
      const data=await api('/api/live/stop',{method:'POST',headers:{'X-Session-ID':id},keepalive:true,signal:AbortSignal.timeout(5000)});
      if(data.frames)finalScores=data.people;
      if(s.source==='video'&&!leaving){
        if(result){
          result.summary=data.people;
          draw(true);
        }
        status('推理结束 · '+data.frames+' 帧 · 累计 '+counts(data.people),'ok');
      }
    }
  }catch(e){if(!error)error='已停止，本地服务未响应。'}
  finally{
    if(lastClip)await lastClip;
    s.controller.abort();session=null;
    if(s.source==='camera'){
      $('camBtn').innerHTML=icon('camera')+'打开摄像头';
      $('camBtn').classList.remove('on');
      if(s.stream){
        video.srcObject=null;video.muted=s.muted;
        $('transport').hidden=!!playingClip;
        if(current){
          video.src=current.url;
          video.playbackRate=Number($('speed').value);
          if(s.time)video.currentTime=s.time;
        }
        cover(s.cover);
        if(!leaving){
          // 停止接口不可用时仍可展示最近一次实时返回的累计分。
          showReport(s,finalScores??s.summary??[]);
          if(!playingClip&&practice.clips.length)openClip(practice.clips.at(-1));
        }
      }
      status(playingClip?'本次练习结束 · 录像仅保留在本页':s.stream?'摄像头已关闭 · 本次练习结束':'摄像头已关闭','ok');
    }
    if(error&&!leaving)status(error,'error');
    enable();updateClock();transport();
  }
}
$('runBtn').onclick=async()=>{
  if(!current||request||session)return;
  const s=newSession('video');
  try{
    status('正在启动实时推理…','busy');
    if(video.ended)video.currentTime=0;
    const opening=openSession(s);
    await Promise.all([opening,video.play()]);
  }catch(e){if(!s.closing)stopSession(s,false,e.message)}
};
$('stopAnalysis').onclick=()=>stopSession(session);
async function startCamera(){
  const s=newSession('camera');
  $('camBtn').innerHTML=icon('stop')+'关闭摄像头';$('camBtn').classList.add('on');
  status('正在打开摄像头…','busy');
  try{
    const stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:720}},audio:false});
    if(s!==session||s.closing){stream.getTracks().forEach(t=>t.stop());return}
    discardPractice();
    practice=new PracticeReview(meta.standards);
    s.stream=stream;s.time=video.currentTime;
    stream.getVideoTracks()[0].onended=()=>stopSession(s);
    video.pause();video.removeAttribute('src');video.muted=true;video.playbackRate=1;
    video.srcObject=stream;
    cover(false);resetView('准备实时识别，请全身入镜。');
    $('transport').hidden=true;
    await video.play();
    if(!s.closing)await openSession(s);
  }catch(e){
    if(!s.closing)stopSession(s,false,s.stream?e.message:'摄像头不可用，请检查设备、权限和占用情况。');
  }
}
$('camBtn').onclick=()=>session?stopSession(session):startCamera();
window.addEventListener('pagehide',()=>{request?.abort();video.pause();stopSession(session,true)});
enable();
api('/api/meta').then(data=>{
  meta=data;
  teacher=data.videos.find(v=>v.id==='sample:教学视频.mp4');
  connected();
  $('model').textContent=$('engine').textContent=data.algorithm.pose+' + '+data.algorithm.reid+' + '+data.algorithm.subjects+' · '+data.device.toUpperCase();
  options($('videoSelect'),data.videos);
  $('seqList').innerHTML=data.standards.map((std,i)=>`<button class="seq-item" data-action="${std.id}" title="${std.summary}">
    <small>${pad(i+1)}</small>${figure(i)}<b>${std.name}</b><time>${clock(std.teach_time)}</time>${icon('play')}</button>`).join('');
  if(data.videos.length) loadVideo(data.videos[0]);
  else{status('请先导入视频');clearFeedback();showAction(data.standards[0]);enable()}
}).catch(e=>{$('meta').textContent='服务不可用';status(e.message,'error')});
