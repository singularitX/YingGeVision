'use strict';

// 讲解以音轨为主时钟。动作片段循环，语音、嘴形、字幕始终按本次讲解的绝对时间定位。
function createNarration(){
  const canvas=$('humanCanvas'),ctx=canvas.getContext('2d'),voice=$('humanVoice'),body=$('humanVideo');
  const start=$('speakBtn'),stopButton=$('stopSpeakBtn'),seek=$('humanSeek'),status=$('humanMode');
  const text=$('humanText'),node=$('humanNode'),lang=$('humanLang'),speed=$('humanSpeed');
  const poster=new Image(),tile=document.createElement('canvas'),mask=document.createElement('canvas');
  const fps=20, tw=144, th=120, stride=6;
  tile.width=mask.width=tw;tile.height=mask.height=th;
  const lips=tile.getContext('2d'),alpha=mask.getContext('2d');
  // Keep the lips and moving chin opaque. Feather only on the cheeks and neck.
  const pixels=alpha.createImageData(tw,th);
  function smooth(t){
    t=Math.min(1,Math.max(0,t));
    return t*t*(3-2*t);
  }
  for(let y=0;y<th;y++)for(let x=0;x<tw;x++){
    const side=66-Math.max(0,y-52)*.32-Math.abs(x-tw/2);
    pixels.data[4*(y*tw+x)+3]=255*smooth(side/24)*smooth((y-4)/13)*smooth((th-y-2)/19);
  }
  alpha.putImageData(pixels,0,0);
  // Match the cheek exposure across poses and soften specular tooth highlights.
  // Calibrate on a small tile only when a new mouth is needed, never on the video.
  function speechTile(s,pose,shape){
    if(s.pose!==pose){
      s.pose=pose;s.tiles=new Map();
    }
    if(s.tiles.has(shape))return s.tiles.get(shape);
    const layer=document.createElement('canvas');
    layer.width=tw;layer.height=th;
    const g=layer.getContext('2d',{willReadFrequently:true});
    // Keep the same colour pipeline and mask through speech and silence.
    // Switching to decoded video here caused an exposure jump in WebKit.
    if(shape===0){
      g.drawImage(s.rest,0,pose/stride*th,tw,th,0,0,tw,th);
      s.tiles.set(shape,layer);
      return layer;
    }
    g.drawImage(s.atlas,(shape-1)*tw,pose/stride*th,tw,th,0,0,tw,th);
    const frame=g.getImageData(0,0,tw,th),rgb=frame.data;
    // The rounded series has brighter skin. Limit the adjustment to the cheeks.
    const bias=[0,1,2,3,4,4,5,3,4,5,6,6,7][shape];
    for(let y=0;y<th;y++)for(let x=0;x<tw;x++){
      const i=4*(y*tw+x),dx=Math.abs(x-tw/2);
      const cheek=bias*smooth((dx-28)/15)*smooth((73-y)/34);
      const oral=smooth((26-dx)/9)*smooth((y-22)/6)*smooth((52-y)/8);
      const tooth=oral*smooth((62-(rgb[i]-rgb[i+1]))/30);
      const shade=cheek+tooth*Math.max(0,rgb[i+1]-72)*.34;
      for(let k=i;k<i+3;k++)rgb[k]-=shade;
    }
    g.putImageData(frame,0,0);
    s.tiles.set(shape,layer);
    return layer;
  }
  let session,preview,raf=0,current=-1,cues=[];
  const clock=v=>Math.floor(v/60)+':'+String(Math.floor(v%60)).padStart(2,'0');
  function idle(){
    if(poster.naturalWidth)ctx.drawImage(poster,0,0,720,900);
  }
  poster.onload=()=>{if(!session?.ready)idle()};
  poster.src='/static/human/achui.png';
  function label(name,caption){
    start.innerHTML=icon(name)+caption;
    start.disabled=false;
  }
  function note(s,playing=false){
    status.textContent=s;status.classList.toggle('playing',playing);
  }
  function syncText(time){
    const index=cues.findLastIndex(item=>item.at<=time);
    if(index===current)return;
    if(current>=0)cues[current].el.classList.remove('current');
    current=index;
    if(index<0)return;
    const el=cues[index].el;
    el.classList.add('current');
    const frame=text.getBoundingClientRect(),line=el.getBoundingClientRect();
    if(line.bottom>frame.bottom+1||line.top<frame.top-1)text.scrollTop+=line.top-frame.top;
  }
  function transcript(track){
    current=-1;cues=[];text.replaceChildren();
    let offset=0;
    // Word boundaries are supplied by the synthesizer, except for Teochew
    // where each independently synthesized sentence carries its own timestamp.
    const words=track.words.map(([ms,,word])=>{
      const at=track.text.indexOf(word,offset);
      if(at>=0)offset=at+word.length;
      return {at,ms};
    });
    for(const part of track.text.matchAll(/[^，。！？；,.!?;]+[，。！？；,.!?;]*\s*/gu)){
      const cue=words.find(w=>w.at>=part.index&&w.at<part.index+part[0].length);
      if(!cue&&cues.length){cues.at(-1).el.textContent+=part[0];continue}
      const el=document.createElement('span');
      el.textContent=part[0];text.append(el);
      cues.push({at:(cue?.ms||0)/1000,el});
    }
    text.scrollTop=0;
  }
  function draw(){
    const s=session;
    if(!s?.ready||body.readyState<2)return;
    const time=voice.currentTime;
    seek.value=time;
    $('elapsed').textContent=clock(time);
    syncText(time);
    ctx.drawImage(body,0,0,720,900);
    const frame=time*fps,sample=Math.floor(frame),phase=frame-sample;
    const shape=parseInt(s.visemes[sample],16)||0;
    const index=Math.floor(body.currentTime*fps)%s.motion.length;
    const pose=(Math.round(index/stride)*stride)%s.motion.length;
    const [x,y,scale,angle]=s.motion[index];
    const [px,py,ps,pa]=s.motion[pose];
    // Resolve both samples at the same head pose. Direct time lookup keeps a
    // seek, a replay and a live frame identical, with no residual image in pauses.
    const neighbor=parseInt(s.visemes[sample+(phase<.5?-1:1)],16)||0;
    const mix=neighbor===shape?0:smooth((Math.abs(phase-.5)-.08)/.84);
    if(s.pose!==pose||s.shape!==shape||mix||s.mix){
      s.shape=shape;s.mix=mix;
      lips.globalCompositeOperation='copy';
      lips.drawImage(speechTile(s,pose,shape),0,0);
      if(mix){
        lips.globalCompositeOperation='source-over';
        lips.globalAlpha=mix;
        lips.drawImage(speechTile(s,pose,neighbor),0,0);
        lips.globalAlpha=1;
      }
      lips.globalCompositeOperation='destination-in';
      lips.drawImage(mask,0,0);
    }
    ctx.save();ctx.translate(x,y);ctx.rotate(angle-pa);ctx.scale(scale/ps,scale/ps);
    ctx.drawImage(tile,Math.round(px)-px-tw/2,Math.round(py)-py-32);
    ctx.restore();
  }
  function align(force=false){
    if(!session?.ready||!body.duration)return;
    const videoTime=voice.currentTime%body.duration;
    if(force||Math.abs(videoTime-body.currentTime)>.105)body.currentTime=videoTime;
  }
  function tick(){
    if(!session?.ready||voice.paused)return;
    if(!body.seeking)align();
    draw();raf=requestAnimationFrame(tick);
  }
  function stop(message=''){
    preview?.abort();preview=null;
    session?.req.abort();session=null;
    cancelAnimationFrame(raf);
    for(const media of [body,voice]){
      media.pause();media.removeAttribute('src');media.load();
    }
    label('play','开始讲解');
    stopButton.disabled=true;seek.disabled=true;seek.value=0;
    $('elapsed').textContent=$('totalTime').textContent='0:00';
    syncText(-1);text.scrollTop=0;
    note(message);idle();
  }
  async function showScript(){
    stop();
    const req=preview=new AbortController();
    $('humanName').textContent=node.selectedOptions[0].textContent;
    text.textContent='';cues=[];
    try{
      const data=await api('/api/culture/explain?'+new URLSearchParams({node:node.value,lang:lang.value}),{signal:req.signal});
      if(preview!==req)return;
      text.textContent=data.script.text;
      note(data.script.note||'合成语音 · 可拖动进度条回听');
    }catch(e){if(!req.signal.aborted)note(e.message)}
  }
  function load(media,url,signal){
    return new Promise((resolve,reject)=>{
      media.addEventListener('loadeddata',resolve,{once:true,signal});
      media.addEventListener('error',()=>reject(new Error('本地讲解资源无法播放。')),{once:true,signal});
      signal.addEventListener('abort',()=>reject(signal.reason),{once:true});
      media.src=url;media.load();
    });
  }
  async function prepare(s){
    const signal=s.req.signal;
    const data=await post('/api/culture/speak',{node:node.value,lang:lang.value},signal);
    if(s!==session)return;
    s.atlas=new Image();s.atlas.src=data.lips_url;
    s.rest=new Image();s.rest.src='/static/human/rest.webp';
    body.muted=true;
    const [motion]=await Promise.all([
      fetch('/static/human/motion.json',{signal}).then(r=>r.json()),s.atlas.decode(),s.rest.decode(),
      load(body,data.video_url+'?v=srgb',signal),
      load(voice,data.audio_url+'?voice='+encodeURIComponent(data.track.voice),signal)
    ]);
    if(s!==session)return;
    if(s.atlas.width!==12*tw||s.atlas.height!==motion.length/stride*th||
       s.rest.width!==tw||s.rest.height!==s.atlas.height||!data.track.visemes){
      throw new Error('讲解口型资源不匹配，请刷新页面。');
    }
    s.motion=motion;s.visemes=data.track.visemes;s.ready=true;s.note=data.script.note;
    transcript(data.track);
    seek.disabled=false;seek.max=voice.duration;
    $('totalTime').textContent=clock(voice.duration);
    draw();
  }
  function pause(){
    voice.pause();body.pause();cancelAnimationFrame(raf);
    label('play','继续讲解');note('已暂停');
  }
  async function play(){
    if(session?.ready&&!voice.paused){pause();return}
    preview?.abort();
    const s=session??={req:new AbortController()};
    start.disabled=true;stopButton.disabled=false;
    try{
      if(!s.ready)await prepare(s);
      if(s!==session)return;
      voice.playbackRate=body.playbackRate=Number(speed.value);
      align();
      await Promise.all([body.play(),voice.play()]);
      if(s!==session||voice.paused)return;
      label('pause','暂停讲解');
      note(s.note||'正在讲解 · '+lang.selectedOptions[0].textContent,true);
      cancelAnimationFrame(raf);tick();
    }catch(e){
      if(s!==session)return;
      if(e.name==='NotAllowedError'){pause();note('请点击继续讲解以开启声音。')}
      else stop('暂时无法播放。'+e.message);
    }
  }
  seek.oninput=()=>{voice.currentTime=Number(seek.value);align(true);draw()};
  body.onseeked=draw;
  voice.onended=()=>{if(session?.ready&&voice.ended)stop('本次讲解已结束。')};
  speed.onchange=()=>{voice.playbackRate=body.playbackRate=Number(speed.value)};
  node.onchange=lang.onchange=()=>{
    history.replaceState(null,'','#human/'+node.value+'/'+lang.value);
    showScript();
  };
  start.onclick=play;
  stopButton.onclick=()=>stop('讲解已停止。');
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&session?.ready&&!voice.paused)pause()});
  return {stop,preview:showScript};
}
