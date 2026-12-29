'use strict';

// 仅保存这一轮的统计和主动录制的片段。片段时间取采样时钟，不使用网络返回时间。
class PracticeReview {
  constructor(standards){
    this.phases=new Map(standards.map(s=>[s.id,s.phase]));
    this.names=[...new Set(this.phases.values())];
    this.rows=new Map();
    this.clips=[];
  }
  start(stream){
    const mimeType=['video/mp4;codecs=avc1.42E01E','video/webm;codecs=vp8','video/mp4','video/webm']
      .find(m=>MediaRecorder.isTypeSupported(m));
    const recorder=new MediaRecorder(stream,mimeType?{mimeType}:{});
    const clip={frames:[],index:this.clips.length};
    const chunks=[];
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    clip.done=new Promise(resolve=>{
      recorder.onstop=()=>{
        const blob=new Blob(chunks,{type:recorder.mimeType||chunks[0]?.type});
        if(blob.size){
          clip.url=URL.createObjectURL(blob);
          clip.ext=blob.type.includes('mp4')?'mp4':'webm';
          this.clips.push(clip);
        }
        resolve(clip);
      };
    });
    recorder.start(1000);
    clip.start=performance.now();
    this.active=clip;
    this.recorder=recorder;
  }
  finish(){
    const clip=this.active;
    if(!clip)return;
    this.active=null;
    clip.duration=(performance.now()-clip.start)/1000;
    if(this.recorder.state!=='inactive')this.recorder.stop();
    this.recorder=null;
    return clip.done;
  }
  dispose(){
    for(const clip of this.clips)URL.revokeObjectURL(clip.url);
  }
  add(data,clip,time){
    const {width,height,people}=data;
    const frame={width,height,time,people:people.map(({feat,...p})=>p)};
    if(clip)clip.frames.push(frame);
    for(const p of people){
      const name=this.phases.get(p.action_id);
      if(!name||p.pose_score==null)continue;
      if(!this.rows.has(p.id))this.rows.set(p.id,new Map());
      const phases=this.rows.get(p.id);
      if(!phases.has(name))phases.set(name,{count:0,sum:0,low:Infinity});
      const stat=phases.get(name);
      stat.sum+=p.pose_score;
      stat.count++;
      if(p.pose_score<stat.low){
        stat.low=p.pose_score;
        stat.target={clip,time};
      }
    }
  }
  breakdown(id){
    return this.names.map(name=>{
      const stat=this.rows.get(id)?.get(name);
      const count=stat?.count||0;
      return {name,count,score:count>=3?(stat.sum/count).toFixed(1):null,target:count>=3?stat.target:null};
    });
  }
  // 二分定位最近的实际推理帧。长时间漏帧时不显示错位的骨架。
  static nearest(frames,t){
    let lo=0,hi=frames.length;
    while(lo<hi){
      const mid=(lo+hi)>>1;
      if(frames[mid].time<t)lo=mid+1;
      else hi=mid;
    }
    return lo>0&&(lo===frames.length||t-frames[lo-1].time<frames[lo].time-t)?lo-1:lo;
  }
}
