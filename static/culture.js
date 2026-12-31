'use strict';
let graph, category='', currentRole, currentTab;
const nodes=new Map(), roles=new Map();
const photos={history:'puning_show',roles:'heroes',costume:'makeup',music:'perform',folk:'yingge1',heritage:'shantou',action:'hero',formation:'puning_show',school_chaoyang:'heroes',story_daming:'hero',prop_chui:'black_face',costume_face:'red_face'};
// 仅知识图谱使用横幅，按照片分别定位脸谱；角色介绍和海报沿用原竖图。
const graphBanners={
  role_touchui:14, role_erchui:4, role_shiqian:8,
  role_qinming:17, role_guansheng:38, role_likui:3,
  role_luzhishen:41,
  // 武松配图《潮汕英歌舞巡演》Zoemonday，原图未修改，页面等比裁切。
  // https://commons.wikimedia.org/wiki/File:潮汕英歌舞巡演.jpg · https://creativecommons.org/licenses/by-sa/4.0/
  role_wusong:26, role_songjiang:48, role_gongsunsheng:42,
  costume_face:64, costume_cloth:28, costume_pattern:54, prop_chui:16,
  music_ban:54, music_emotion:40
};
const photoFor=node=>Object.hasOwn(graphBanners,node.id)
  ? '/static/photos/graph/'+node.id+'.jpg'
  : roles.get(node.id)?.photo||'/static/photos/'+(photos[node.id]||photos[node.category]||'hero')+'.jpg';
const tags=node=>'<div class="tags">'+node.tags.map(t=>'<span>'+t+'</span>').join('')+'</div>';
function route(){
  if(!graph)return;
  const [name,id,language]=location.hash.slice(1).split('/');
  const btn=[...$('tabs').children].find(el=>el.dataset.tab===name)||$('tabs').firstElementChild;
  const tab=btn.dataset.tab;
  if(currentTab==='ar')stopScan();
  if(currentTab==='human')stopHuman();
  currentTab=tab;
  selectIn($('tabs'),'button',btn);
  document.querySelectorAll('main>section').forEach(s=>s.hidden=s.id!=='tab-'+tab);
  if(tab==='qa')updateQaStatus();
  if(tab==='graph' && nodes.has(id)) filterGraph('',id);
  if(tab==='roles') showRole(roles.get(id)||currentRole||graph.roles[0]);
  if(tab==='human'){
    if(nodes.has(id)) $('humanNode').value=id;
    if(['zh','en','dialect'].includes(language))$('humanLang').value=language;
    previewScript();
  }
}
function go(where){
  if(location.hash==='#'+where)route();else location.hash=where;
}
$('tabs').onclick=e=>{
  const btn=e.target.closest('button');
  if(btn && btn.dataset.tab!==currentTab)go(btn.dataset.tab);
};
window.addEventListener('hashchange',route);
function renderNode(node){
  const target=$('nodeDetail');
  const previous=target.querySelector('.previous-photo')||target.querySelector('.panorama img');
  const cat=graph.categories.find(c=>c.id===node.category);
  const related=graph.edges.filter(e=>[e.source,e.target].includes(node.id)).map(e=>{
    const other=nodes.get(e.source===node.id?e.target:e.source);
    return other?`<button data-link="${other.id}"><small>${e.rel}</small>${other.name}</button>`:'';
  }).join('');
  target.innerHTML=`<div class="panorama"><img src="${photoFor(node)}" alt="英歌舞展陈照片"><h2><small>${cat.name}</small>${node.name}</h2></div>
    <div class="reading"><div class="titleline">${tags(node)}
    <button class="link" data-hear="${node.id}">${icon('human')}听讲解</button></div>
    <p class="lead">${node.summary}</p><p>${node.detail}</p>
    ${related?'<h3>关联条目</h3><div class="row">'+related+'</div>':''}</div>`;
  if(Object.hasOwn(graphBanners,node.id)){
    target.querySelector('.panorama img').style.objectPosition='center '+graphBanners[node.id]+'%';
  }
  selectIn($('nodeList'),'button',$('nodeList').querySelector('[data-node="'+node.id+'"]'));
  const image=target.querySelector('.panorama img');
  if(previous?.naturalWidth&&previous.src!==image.src&&!reduced.matches){
    // 新图解码前保留上一张；快速切换时不让旧请求覆盖当前条目。
    // 旧图仍在淡出时再次切换，撤销上一次移除，避免把仍需显示的图移走。
    feedbackMotion.get(previous)?.cancel();
    previous.className='previous-photo';
    previous.alt='';
    image.after(previous);
    image.decode().then(()=>{
      if(!image.isConnected||previous.parentNode!==image.parentNode)return;
      const fade=feedbackAnimation(previous,[{opacity:1},{opacity:0}],210);
      if(!fade){previous.remove();return}
      fade.onfinish=()=>{if(previous.parentNode===image.parentNode)previous.remove()};
    }).catch(()=>{if(image.isConnected)previous.remove()});
  }
  if(previous)flash(target.querySelector('.reading'));
}
function filterGraph(cat,id,query=''){
  category=cat;
  if(!query) $('find').value='';
  const list=graph.nodes.filter(n=>(!cat||n.category===cat)&&[n.name,n.summary,n.detail,...n.tags,...(n.aliases||[])].join(' ').includes(query));
  selectIn($('cats'),'button',$('cats').querySelector('[data-cat="'+cat+'"]'));
  $('nodeList').innerHTML=list.map(n=>`<button data-node="${n.id}"><b>${n.name}</b><small>${graph.categories.find(c=>c.id===n.category).name}</small>${icon('next')}</button>`).join('');
  if(!list.length){
    $('nodeList').textContent='没有匹配的条目';
    $('nodeDetail').innerHTML='<p class="box">换个关键词或切换到「全部」再试。</p>';
    return;
  }
  renderNode(list.find(n=>n.id===id)||list[0]);
  if(id) $('nodeList').scrollTop=$('nodeList').querySelector('[aria-pressed=true]').offsetTop-$('nodeList').offsetTop;
}
$('find').oninput=()=>filterGraph(category,null,$('find').value.trim());
$('cats').onclick=e=>{
  const btn=e.target.closest('button');if(btn)filterGraph(btn.dataset.cat);
};
$('nodeList').onclick=e=>{
  const btn=e.target.closest('button');
  if(btn)renderNode(nodes.get(btn.dataset.node));
};
document.querySelector('main').addEventListener('click',e=>{
  const link=e.target.closest('[data-link],[data-hear]');
  if(!link)return;
  go(link.dataset.hear?'human/'+link.dataset.hear:'graph/'+link.dataset.link);
  window.scrollTo({top:0,behavior:reduced.matches?'instant':'smooth'});
});
function showRole(role){
  currentRole=role;
  selectIn($('rolePick'),'button',$('rolePick').querySelector('[data-role="'+role.id+'"]'));
  $('rolePhoto').src=role.photo;
  $('rolePhoto').alt=role.name+' · 英歌扮相';
  $('roleDetail').innerHTML=`${tags(role)}<h2>${role.name}</h2><p class="lead">${role.summary}</p><p>${role.detail}</p>
    <p class="costume">头饰 · ${role.costume.hat}<br>脸谱按人物性格勾画，便于远处辨认身份。</p>`;
  flash($('roleDetail'));
  $('posterState').textContent='';
  $('downloadPoster').disabled=true;
  $('rolePhoto').decode().then(()=>{
    if(currentRole===role){
      flash($('rolePhoto'));
      paintPoster($('poster'),role,$('rolePhoto'));
      $('downloadPoster').disabled=false;
    }
  }).catch(()=>{if(currentRole===role)$('posterState').textContent='照片未能加载，请重新选择角色。'});
}
lens($('rolePhoto').parentNode);
$('rolePick').onclick=e=>{
  const btn=e.target.closest('button');
  if(btn)go('roles/'+btn.dataset.role);
};
$('explainRole').onclick=()=>go('human/'+currentRole.id);
function paintPoster(canvas,role,img){
  canvas.width=720;canvas.height=960;
  const c=canvas.getContext('2d');
  c.fillStyle='#1d1c19';c.fillRect(0,0,720,960);
  c.drawImage(img,0,0,720,960);
  const shadow=c.createLinearGradient(0,350,0,960);
  shadow.addColorStop(0,'transparent');shadow.addColorStop(.72,'#120e0bf2');shadow.addColorStop(1,'#120e0b');
  c.fillStyle=shadow;c.fillRect(0,350,720,610);
  c.strokeStyle='#e2c086';c.lineWidth=2;c.strokeRect(22,22,676,916);
  c.fillStyle='#ac3021';c.fillRect(50,55,58,188);
  c.font='bold 34px KaiTi';c.fillStyle='#ffead6';
  [...'潮汕英歌'].forEach((ch,i)=>c.fillText(ch,62,96+i*42));
  c.fillStyle='#ffdf9e';c.font='bold 92px KaiTi';c.fillText(role.name,56,715);
  c.font='25px Microsoft YaHei';c.fillStyle='#fff9ec';
  let line='',y=782;
  for(const ch of role.summary){
    if(c.measureText(line+ch).width>582 && !'，。、'.includes(ch)){c.fillText(line,62,y);y+=39;line=''}
    line+=ch;
  }
  c.fillText(line,62,y);
  c.font='18px Microsoft YaHei';c.fillStyle='#e2c086';c.fillText('英歌舞   /   文化展陈馆',62,904);
}
function download(canvas,name,state){
  canvas.toBlob(blob=>{
    if(!blob){state.textContent='图片导出失败，请重试。';return}
    const a=document.createElement('a');
    a.href=URL.createObjectURL(blob);a.download=name+'.png';a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  },'image/png');
}
$('downloadPoster').onclick=()=>download($('poster'),currentRole.name+'海报',$('posterState'));

function drawCraft(role,type){
  const canvas=$('craftCanvas'), face=role.face;
  canvas.width=canvas.height=720;
  const c=canvas.getContext('2d');
  c.translate(360,315);
  const ink='#1c1b18', paper='#fff0d1';
  const path=(d,fill)=>{c.fillStyle=fill;c.fill(new Path2D(d))};
  if(type==='sticker'){
    c.lineJoin='round';c.lineWidth=20;c.strokeStyle=paper;
    const outline=new Path2D('M0 -229L-74 -187 -181 -213 -207 -94 -176 82 -99 154 0 200 99 154 176 82 207 -94 181 -213 74 -187Z');
    c.stroke(outline);c.fillStyle=face.base;c.fill(outline);
    for(const flip of [1,-1]){
      c.save();c.scale(flip,1);
      path('M-175 -120Q-110 -74 -20 -80L-31 -29Q-130 -41 -175 -120',face.accent);
      path('M-158 -65Q-60 -41 -26 -4Q-154 54 -158 -65',paper);
      path('M-119 -38Q-99 20 -66 -18Z',ink);
      path('M-157 9Q-140 40 -57 49L-125 93Z',face.accent);c.restore();
    }
    path('M0 -193L37 -142 0 -94 -37 -142Z',face.accent);
    path('M-57 77Q0 103 57 77Q0 157 -57 77Z',paper);
    if(face.beard)path('M-81 126Q0 166 81 126L38 208 0 240 -38 208Z',face.beard);
  }else{
    c.fillStyle=ink;c.fillRect(-360,-315,720,720);
    for(let i=0;i<24;i++){
      c.rotate(Math.PI/12);path('M0 -136Q-59 -213 0 -292Q55 -207 0 -136',i%2?face.base:face.accent);
      path('M0 -185L-9 -226 0 -270 9 -226Z',i%2?face.accent:face.base);
    }
    for(const angle of [-.77,.77]){
      c.save();c.rotate(angle);c.fillStyle='#c53c25';c.fillRect(-17,-172,34,344);
      c.fillStyle=paper;for(const y of [-160,-140,131,151])c.fillRect(-17,y,34,8);
      c.restore();
    }
  }
  c.textAlign='center';c.font='bold 50px KaiTi';
  const caption=type==='sticker'?role.name+' 加油':'英歌纹样 · '+role.name;
  c.strokeStyle=ink;c.lineWidth=13;c.strokeText(caption,0,333);c.fillStyle=paper;c.fillText(caption,0,333);
  if(type==='sticker'){c.font='bold 26px KaiTi';c.strokeText('英歌舞 · 槌起生风',0,380);c.fillText('英歌舞 · 槌起生风',0,380)}
}
let craftVersion=0;
$('craftRole').onchange=$('craftType').onchange=()=>{
  craftVersion++;$('craftCanvas').hidden=true;$('craftMark').hidden=false;
  $('downloadCraft').disabled=true;$('craftBtn').disabled=false;
  $('craftNote').textContent='点击「生成文创」预览当前搭配。';
};
$('craftBtn').onclick=async()=>{
  const id=++craftVersion,role=roles.get($('craftRole').value),type=$('craftType').value;
  $('craftBtn').disabled=$('downloadCraft').disabled=true;
  $('craftNote').textContent='正在绘制…';
  try{
    if(type==='poster'){
      const img=new Image();img.src=role.photo;await img.decode();
      if(id!==craftVersion)return;
      paintPoster($('craftCanvas'),role,img);
    }else drawCraft(role,type);
    $('craftMark').hidden=true;$('craftCanvas').hidden=false;
    flash($('craftCanvas'));
    const name=role.name+$('craftType').selectedOptions[0].text;
    $('craftNote').textContent=name+'已生成，可下载 PNG 图片。';
    $('downloadCraft').disabled=false;
    $('downloadCraft').onclick=()=>download($('craftCanvas'),name,$('craftNote'));
  }catch{if(id===craftVersion)$('craftNote').textContent='生成失败，请确认角色照片可用。'}
  finally{if(id===craftVersion)$('craftBtn').disabled=false}
};
const qaLog=$('qaAnswer'), qaInput=$('qaInput'), qaMode=$('qaMode');
const qaModel='DeepSeek V4.1 Flash', pageSize=6;
let question, qaPage=0, qaHistory=[], statusRequest;
async function updateQaStatus(){
  statusRequest?.abort();
  const status=$('qaStatus');
  $('qaHint').textContent=qaMode.value==='local'?'在本地资料中查找英歌舞知识。':'聊聊英歌舞，也可以问其他问题。';
  if(qaMode.value==='local'){
    status.textContent='仅查阅本地资料，问题与对话记录留在本机。';
    return;
  }
  const req=statusRequest=new AbortController();
  status.textContent='正在检查问答服务…';
  try{
    const info=await api('/api/culture/qa/status',{signal:req.signal});
    if(req.signal.aborted)return;
    if(info.state==='unconfigured'){
      status.textContent=info.notice||'当前使用本地资料。如需联网，请运行配置DeepSeek.cmd。';
    }else{
      status.textContent=(info.notice||qaModel)+' · 自动模式会将问题、相关资料和最多四轮在线对话发送给 DeepSeek。';
    }
  }catch{
    if(!req.signal.aborted)status.textContent='服务状态未知。选择「仅本地」可关闭在线问答。';
  }
}
function renderQuestions(){
  const list=graph.qa_examples, pages=Math.ceil(list.length/pageSize);
  $('qaCount').textContent='共 '+list.length+' 题';
  $('qaPage').textContent=(qaPage+1)+' / '+pages;
  $('qaPrev').disabled=qaPage===0;
  $('qaNext').disabled=qaPage+1>=pages;
  $('qaExamples').replaceChildren(...list.slice(qaPage*pageSize,(qaPage+1)*pageSize).map(text=>{
    const button=document.createElement('button');
    button.textContent=text;
    button.insertAdjacentHTML('beforeend',icon('next'));
    button.disabled=!!question;
    return button;
  }));
}
$('qaPrev').onclick=()=>{qaPage--;renderQuestions()};
$('qaNext').onclick=()=>{qaPage++;renderQuestions()};
function setQaBusy(req){
  question=req;
  $('qaBtn').disabled=!!req;
  $('qaBtn').hidden=!!req;
  $('qaStop').hidden=!req;
  qaMode.disabled=!!req;
  qaLog.setAttribute('aria-busy',String(!!req));
  document.querySelectorAll('#qaExamples button,#qaWelcome button').forEach(btn=>btn.disabled=!!req);
}
function clearQa(){
  question?.abort();
  setQaBusy(null);
  qaHistory=[];
  $('related').replaceChildren();
  qaLog.replaceChildren($('related'));
  qaLog.hidden=true;
  $('qaWelcome').hidden=false;
  $('qaClear').disabled=true;
}
$('qaClear').onclick=()=>{clearQa();qaInput.focus()};
$('qaStop').onclick=()=>{question?.abort();qaInput.focus()};
qaMode.onchange=()=>{clearQa();updateQaStatus()};

function appendText(parent,tag,text){
  const el=document.createElement(tag);
  el.textContent=text;
  parent.append(el);
  return el;
}
async function readQa(payload,signal,onText){
  const response=await fetch('/api/culture/ask',{
    method:'POST',headers:{'Content-Type':'application/json'},signal,
    body:JSON.stringify({...payload,stream:true})
  });
  if(!response.ok||!response.headers.get('content-type')?.includes('application/x-ndjson')){
    const data=await response.json().catch(()=>null);
    if(!response.ok||!data?.ok)throw new Error(data?.error||'本地服务暂时不可用。');
    return data;
  }
  const reader=response.body.getReader(), decoder=new TextDecoder();
  let pending='';
  try{
    while(true){
      const {done,value}=await reader.read();
      pending+=decoder.decode(value,{stream:!done});
      const lines=pending.split('\n');
      pending=done?'':lines.pop();
      for(const line of lines){
        if(!line.trim())continue;
        const event=JSON.parse(line);
        if(event.done)return event;
        if(typeof event.delta==='string')onText(event.delta);
      }
      if(done)throw new Error('连接中断，请重新发送。');
    }
  }finally{
    reader.releaseLock();
  }
}
function showReferences(turn,data){
  if(data.notice)appendText(turn,'small',data.notice);
  if(data.sources?.length)appendText(turn,'small','参考资料').className='qa-source';
  for(const source of data.sources||[]){
    let url;
    try{url=new URL(source.url)}catch{continue}
    if(url.protocol!=='https:')continue;
    const a=appendText(turn,'a',source.publisher+' · '+source.title);
    a.href=url.href;
    a.target='_blank';
    a.rel='noopener noreferrer';
  }
  for(const node of data.related||[]){
    if(nodes.has(node.id))appendText($('related'),'button',node.name).dataset.link=node.id;
  }
}
async function ask(text){
  text=text.trim();
  if(question||!text)return;
  const req=new AbortController(), offline=qaMode.value==='local';
  setQaBusy(req);
  $('qaClear').disabled=false;
  $('qaWelcome').hidden=true;
  qaLog.hidden=false;
  $('related').replaceChildren();
  const turn=document.createElement('article');
  qaLog.insertBefore(turn,$('related'));
  appendText(turn,'h3',text);
  const label=appendText(turn,'small',offline?'正在查阅本地资料…':'正在准备回答…');
  const answer=appendText(turn,'p','');
  qaLog.scrollTop=qaLog.scrollHeight;
  const nearBottom=()=>qaLog.scrollHeight-qaLog.scrollTop-qaLog.clientHeight<48;
  try{
    const data=await readQa({question:text,offline,history:qaHistory},req.signal,delta=>{
      if(req!==question||req.signal.aborted)return;
      const follow=nearBottom();
      if(!answer.hasChildNodes()){
        label.textContent=qaModel;
        answer.classList.add('writing');
        answer.append(document.createTextNode(''));
      }
      answer.firstChild.appendData(delta);
      if(follow)qaLog.scrollTop=qaLog.scrollHeight;
    });
    if(req!==question)return;
    if(req.signal.aborted)throw new DOMException('停止','AbortError');
    const follow=nearBottom(), streamed=answer.hasChildNodes();
    label.textContent=data.mode==='deepseek'?qaModel:'本地资料';
    if(answer.textContent!==data.answer)answer.textContent=data.answer;
    showReferences(turn,data);
    if(!streamed)qaLog.scrollTop=turn.offsetTop;
    else if(follow&&data.notice)qaLog.scrollTop=qaLog.scrollHeight;
    if(data.interrupted)return;
    // 自动模式下只保留在线轮次，避免恢复联网时转发本地回答。
    if(offline||data.mode==='deepseek'){
      qaHistory.push({question:text,answer:Array.from(data.answer).slice(0,1500).join('')});
      qaHistory=qaHistory.slice(-4);
    }else qaHistory=[];
  }catch(e){
    if(req!==question)return;
    const message=req.signal.aborted?'已停止生成。':'回答中断，请重新发送。';
    if(answer.hasChildNodes())appendText(turn,'small',message);
    else label.textContent=message;
  }finally{
    answer.classList.remove('writing');
    if(req===question){
      setQaBusy(null);
    }
  }
}
$('qaForm').onsubmit=e=>{
  e.preventDefault();
  if(question||!qaInput.value.trim())return;
  ask(qaInput.value);
  qaInput.value='';
  qaInput.focus();
};
qaInput.onkeydown=e=>{
  if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){
    e.preventDefault();
    $('qaForm').requestSubmit();
  }
};
$('qaWelcome').onclick=$('qaExamples').onclick=e=>{
  const button=e.target.closest('button');
  if(!button||question)return;
  ask(button.textContent);
  if(innerWidth<=850)qaLog.scrollIntoView({block:'center'});
};

let arStream, arVersion=0, scanVersion=0, opening=false;
function stopScan(){
  arVersion++;scanVersion++;
  opening=false;
  arStream?.getTracks().forEach(t=>t.stop());arStream=null;
  $('arVideo').srcObject=null;$('scanHint').hidden=false;
  $('arCamBtn').innerHTML=icon('camera')+'打开扫描摄像头';
  $('arScanBtn').disabled=true;
  $('arStatus').textContent='扫描已关闭，可直接选择识别卡。';
}
$('arCamBtn').onclick=async()=>{
  if(arStream||opening){stopScan();return}
  const id=++arVersion;
  opening=true;
  $('arCamBtn').innerHTML=icon('stop')+'取消打开';
  try{
    const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'},audio:false});
    if(id!==arVersion){stream.getTracks().forEach(t=>t.stop());return}
    arStream=stream;
    stream.getVideoTracks()[0].onended=()=>{if(id===arVersion)stopScan()};
    $('arVideo').srcObject=stream;await $('arVideo').play();
    if(id!==arVersion)return;
    $('arCamBtn').innerHTML=icon('stop')+'关闭扫描摄像头';
    $('arScanBtn').disabled=false;$('scanHint').hidden=true;
    $('arStatus').textContent='请将卡片对准镜头，然后点击「识别当前画面」。';
  }catch{
    if(id!==arVersion)return;
    stopScan();$('arStatus').textContent='无法开启摄像头，请检查权限或直接选卡。';
  }finally{if(id===arVersion)opening=false}
};
function scanResult(card,node,hint){
  $('arStatus').textContent=hint;
  selectIn($('arCards'),'button',$('arCards').querySelector('[data-card="'+card?.id+'"]'));
  $('arResult').innerHTML=node?`<h3>${node.name} · ${card.kind}</h3><p>${node.summary}</p><p>${node.detail}</p>
    <p class="sub">对照教学页中的起势、平举、撩击和胸前击槌，观察扮相与动作气势的联系。</p>
    <small>${card.credit}</small>`:'未找到匹配卡片，请调整距离或光线。';
  flash($('arResult'));
}
$('arCards').onclick=e=>{
  const el=e.target.closest('button');
  if(!el)return;
  scanVersion++;
  const card=graph.cards.find(c=>c.id===el.dataset.card);
  scanResult(card,nodes.get(card.target),'手动选卡 · '+card.name);
  $('arScanBtn').disabled=!arStream;
};
$('arScanBtn').onclick=async()=>{
  const v=$('arVideo');
  if(!v.videoWidth)return;
  const id=++scanVersion;
  $('arScanBtn').disabled=true;
  $('arStatus').textContent='正在比对卡片…';
  try{
    const frame=document.createElement('canvas');
    frame.width=v.videoWidth;frame.height=v.videoHeight;
    frame.getContext('2d').drawImage(v,0,0);
    const body=await new Promise(resolve=>frame.toBlob(resolve,'image/jpeg',.8));
    if(id!==scanVersion)return;
    const data=await api('/api/culture/scan',{method:'POST',body});
    if(id===scanVersion)scanResult(data.matched?data.card:null,data.matched?data.node:null,data.hint+' · 匹配度 '+Math.round(data.score*100)+'%');
  }catch(e){if(id===scanVersion)$('arStatus').textContent=e.message}
  finally{if(id===scanVersion)$('arScanBtn').disabled=!arStream}
};
const narration=createNarration();
function stopHuman(){narration.stop()}
function previewScript(){narration.preview()}
$('toGraph').onclick=()=>go('graph/'+$('humanNode').value);
window.addEventListener('pagehide',()=>{stopScan();stopHuman();question?.abort()});
api('/api/culture/graph').then(data=>{
  graph=data;connected();$('loadState').hidden=true;
  for(const n of graph.nodes)nodes.set(n.id,n);
  for(const r of graph.roles)roles.set(r.id,r);
  $('credits').textContent=graph.credits.join(' ');
  $('cats').innerHTML=[{id:'',name:'全部'},...graph.categories].map(c=>`<button data-cat="${c.id}">${c.name}</button>`).join('');
  $('rolePick').innerHTML=graph.roles.map(r=>`<button data-role="${r.id}">${r.name}</button>`).join('');
  $('arCards').innerHTML=graph.cards.map(c=>`<button data-card="${c.id}"><img loading="lazy" src="${c.url}" alt="">${c.name}</button>`).join('');
  renderQuestions();
  options($('humanNode'),graph.nodes);options($('craftRole'),graph.roles);
  filterGraph('');route();
}).catch(e=>{$('meta').textContent='服务不可用';$('loadState').hidden=false;$('loadState').textContent=e.message});
