const $ = id => document.getElementById(id);
const systemMotion=matchMedia('(prefers-reduced-motion: reduce)');
const motionKey='yingge.motion';
const root=document.documentElement;
const reduced={get matches(){return root.dataset.motion!=='full'}};
const paths = {
  learn:'M5 3 21 19l-2 2L3 5zM14 7l5-5 3 3-5 5M10 16l-5 5-2-2 5-5M5 7l2-2m10 14 2-2',
  hall:'M2 9q5-1 10-6 5 5 10 6H2Zm3 3v6m5-6v6m4-6v6m5-6v6M2 21h20',
  help:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  upload:'M12 16V3m-5 5 5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  camera:'M4 5h10q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2ZM16 10l6-4v12l-6-4',
  scan:'M3 9V5q0-2 2-2h4m6 0h4q2 0 2 2v4M3 15v4q0 2 2 2h4m6 0h4q2 0 2-2v-4M2 12h20M9 8h6m-6 8h6',
  again:'M4 10a8 8 0 1 1 1 6M4 4v6h6',
  play:'M7 4v16l13-8Z',stop:'M5 5h14v14H5z',pause:'M8 5v14m8-14v14',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
  graph:'M15 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M8 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0m14 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0M6 15l5-7m2 0 5 7M9 18h6',
  roles:'M8 3 2 6l2 6 3-1v10h10V11l3 1 2-6-6-3a4 4 0 0 1-8 0Z',
  human:'M4 14a8 8 0 1 1 16 0v3q0 4-7 4M4 11h3v6H4q-2 0-2-3t2-3Zm16 0h-3v6h3q2 0 2-3t-2-3ZM10 13h.01M14 13h.01M10 16q2 2 4 0',
  down:'M12 3v13l5-5m-5 5-5-5M3 16v5h18v-5',
  qa:'M6 18H5q-3 0-3-3V7q0-3 3-3h14q3 0 3 3v8q0 3-3 3h-7l-6 4zM8 9h8m-8 5h4',
  craft:'m4 16 11-11 4 4L8 20l-5 1zM12 8l4 4M5 3v5M2.5 5.5h5M19 15v6m-3-3h6',
  close:'M6 6l12 12M6 18 18 6', next:'m9 5 7 7-7 7',
  list:'M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1',
  chart:'M4 20v-7m6 7V4m6 16V8m6 12V3',
  film:'M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm6 5v6l5-3Z',
  full:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  bone:'M9 4a2 2 0 1 1 4 0 2 2 0 1 1-4 0ZM4 12l6-4 5 2 5-5M11 8l1 6-6 7m6-7 5 1 2 6',
  sound:'M3 9h4l5-5v16l-5-5H3ZM16 8q4 4 0 8m3-11q7 7 0 14',
  mute:'M3 9h4l5-5v16l-5-5H3Zm13 0 6 6m0-6-6 6',search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6'
};
function icon(name) {
  return '<svg class="icon i-'+name+'" aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[name]+'"/></svg>';
}
function decorate(root=document) {
  root.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
}
async function api(url, options={}) {
  const res=await fetch(url,options);
  const data=await res.json().catch(()=>null);
  if (!res.ok || !data?.ok) throw new Error(data?.error || '本地服务暂时不可用，请检查启动窗口。');
  return data;
}
function post(url, body, signal) {
  return api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal});
}
// 同一元素快速重复操作时只保留最后一次反馈。
const feedbackMotion=new WeakMap();
function applyMotion(){
  const mode=$('motionMode').value;
  const next=mode==='auto'?(systemMotion.matches?'soft':'full'):mode;
  if(root.dataset.motion===next)return;
  const initial=!root.dataset.motion;
  root.dataset.motion=next;
  if(initial)return;
  document.activeViewTransition?.skipTransition();
  for(const motion of document.getAnimations()){
    if(motion.id==='ui-feedback')motion.finish();
  }
}
function loadMotion(){
  let saved;
  try{saved=localStorage.getItem(motionKey)}catch{}
  $('motionMode').value=['auto','off'].includes(saved)?saved:'full';
  applyMotion();
}
systemMotion.addEventListener('change',applyMotion);
window.addEventListener('pageshow',e=>{if(e.persisted)loadMotion()});
window.addEventListener('storage',e=>{if(e.key===motionKey)loadMotion()});
window.addEventListener('pagereveal',e=>{
  if(root.dataset.motion==='off')e.viewTransition?.skipTransition();
});
function feedbackAnimation(el,frames,duration){
  if(root.dataset.motion==='off'||!el.animate)return;
  feedbackMotion.get(el)?.cancel();
  const animation=el.animate(frames,{id:'ui-feedback',duration,easing:'cubic-bezier(.2,.75,.28,1)'});
  feedbackMotion.set(el,animation);
  return animation;
}
function flash(el) {
  if(reduced.matches)return feedbackAnimation(el,[{opacity:.55},{opacity:1}],240);
  feedbackAnimation(el,[{opacity:.65,translate:'0 5px'},{opacity:1,translate:'0 0'}],230);
}
document.addEventListener('click',event=>{
  const btn=event.target.closest('button:enabled,.btn:not(:disabled),a.link');
  if(!btn||btn.getAttribute('aria-disabled')==='true')return;
  if(reduced.matches){
    feedbackAnimation(btn,[
      {filter:'brightness(.76)',boxShadow:'inset 0 0 0 3px #dfb979'},
      {filter:'brightness(1)',boxShadow:'inset 0 0 0 0 transparent'}
    ],320);
    return;
  }
  const wide=btn.matches('.seq-item,#nodeList button,#qaExamples button,.switcher button');
  feedbackAnimation(btn,[{scale:wide?'.975':'.93',filter:'brightness(.85)'},{scale:wide?'1.004':'1.024',filter:'brightness(1)',offset:.62},{scale:'1'}],300);
},true);
function options(el,rows) {
  el.replaceChildren(...rows.map(item=>new Option(item.name,item.id)));
}
function selectIn(el, selector, current) {
  el.querySelectorAll(selector).forEach(btn=>btn.setAttribute('aria-pressed',String(btn===current)));
}
function lens(el) {
  el.addEventListener('pointermove',e=>{
    if(reduced.matches || e.pointerType!=='mouse') return;
    const r=el.getBoundingClientRect();
    el.style.setProperty('--x', (e.clientX-r.left)+'px');
    el.style.setProperty('--y', (e.clientY-r.top)+'px');
  });
}
const isCulture = location.pathname==='/culture';
document.querySelector('header').innerHTML=`
<div class="wrap mast">
<a href="/" class="brand"><img src="/static/mask.svg" width="48" height="48" alt="">英歌舞<span>AI 教学</span></a>
<nav aria-label="主导航"><a href="/" data-icon="learn" ${isCulture?'':'aria-current="page"'}>动作教学</a><a href="/culture" data-icon="hall" ${isCulture?'aria-current="page"':''}>文化展陈</a></nav>
<div class="tools"><span id="meta">连接中</span><button id="guide" data-icon="help" aria-label="使用指南"><span>使用指南</span></button></div></div>`;
document.body.insertAdjacentHTML('beforeend',`<dialog id="manual" aria-labelledby="manualTitle">
<form method="dialog"><button data-icon="close" aria-label="关闭指南"></button></form>
<h2 id="manualTitle">使用指南</h2>
<label class="motion-option">页面与按钮动效<select id="motionMode">
<option value="full">完整动效</option><option value="auto">跟随系统</option><option value="off">关闭动效</option>
</select></label>
<small>默认使用完整动效。选择「跟随系统」后，系统开启「减少动态效果」时仅保留淡入淡出和明暗反馈。</small>
<h3>练习与回放</h3><p>点击「开始实时分析」后，系统只识别播放器当前显示的画面。暂停时停止推理，拖动进度条时重新识别目标画面。点击「停止分析」结束本次练习，再次开始会重新编号。普通播放只看视频。</p>
<p>真人用红色圆标，机器人用蓝色方标。点击编号切换评分。点击「多选」后可勾选多个编号，只显示所选骨架。「显示全部」恢复所有骨架。显示范围不影响推理与评分。离场后可从「累计记录」查看。用「类别校正」修正本次显示与评分，M 表示手动校正。</p>
<p>点击标准动作可定位教学视频。打开摄像头后请全身入镜。离场后自动显示累计分，关闭摄像头后可在「分析反馈」中查看总结。</p>
<h3>录制与复盘</h3>
<p>点击「开始录制」重新计分，只录画面。「暂停复盘」停止录制和计分，摄像头仍开启。可慢放或逐个识别帧检查动作，点击阶段分查看匹配分最低的一帧。「继续录制」另起一段，累计分保留。</p>
<p>「结束练习」关闭摄像头。录像和评分仅保留在本页。请在开始新练习、切换视频、离开或刷新前逐段下载需要的录像。评分供练习参考。</p>
<h3>文化展陈</h3><p>从知识图谱进入讲解，或选择角色制作海报。扫描时将识别卡对准镜头，也可直接选卡阅读。数字人讲解支持普通话、潮汕话和英语。点击暂停或拖动进度条可回听，切换页面时自动停止。</p>
<small id="engine"></small></dialog>`);
document.querySelector('nav a[aria-current]').insertAdjacentHTML('beforeend','<span class="nav-mark" aria-hidden="true"></span>');
loadMotion();
$('motionMode').onchange=()=>{
  const value=$('motionMode').value;
  applyMotion();
  try{localStorage.setItem(motionKey,value)}catch{}
};
decorate();
$('guide').onclick=()=>$('manual').showModal();
function connected(message='本地服务已连接') {
  $('meta').textContent=message;
  $('meta').classList.add('online');
}
