// 模拟分片边界及长连接，禁止访问真实付费接口。
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.QA_BASE_URL||'http://127.0.0.1:7865';

(async()=>{
  const browser=await chromium.launch({channel:process.env.YINGGE_BROWSER||'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1366,height:768}});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/api/culture/ask',route=>route.abort());
    await page.addInitScript(()=>{
      const orig=window.fetch;
      window.fetch=async(url,init)=>{
        if(url!=='/api/culture/ask')return orig(url,init);
        const req=JSON.parse(init.body);
        window.lastPayload=req;
        const enc=new TextEncoder();
        const stream=new ReadableStream({start(c){
          const emit=obj=>enc.encode(JSON.stringify(obj)+'\n');
          const chunk=emit({delta:'你好，'});
          c.enqueue(chunk.slice(0,12));c.enqueue(chunk.slice(12));
          window.finishTurn=()=>{
            c.enqueue(emit({delta:'<strong>世界</strong>'}));
            c.enqueue(emit({done:true,ok:true,mode:'deepseek',answer:'你好，<strong>世界</strong>'}));
            c.close();
          };
          init.signal.addEventListener('abort',()=>c.error(new DOMException('stop','AbortError')));
        }});
        return new Response(stream,{headers:{'Content-Type':'application/x-ndjson'}});
      };
    });
    await page.goto(base+'/culture#qa');
    await page.locator('#qaInput').waitFor();
    const ask=async()=>{
      await page.fill('#qaInput','你好');
      await page.click('#qaBtn');
      await page.waitForFunction(()=>window.lastPayload);
      assert.equal(await page.evaluate(()=>window.lastPayload.stream),true);
      await page.waitForFunction(()=>document.querySelector('#qaAnswer article:last-of-type p')?.textContent==='你好，',null,{timeout:3000});
      assert.ok(await page.locator('#qaStop').isVisible());
    };
    await ask();
    await page.evaluate(()=>window.finishTurn());
    await page.waitForSelector('#qaBtn:enabled');
    assert.equal(await page.locator('#qaAnswer p').last().innerText(),'你好，<strong>世界</strong>');
    assert.equal(await page.locator('#qaAnswer strong').count(),0);
    await ask();
    await page.click('#qaStop');
    await page.waitForSelector('#qaBtn:enabled');
    assert.match(await page.locator('#qaAnswer').innerText(),/已停止/);
    await ask();
    assert.equal(await page.evaluate(()=>window.lastPayload.history.length),1);
    await page.click('#qaClear');
    assert.equal(await page.locator('#qaAnswer article').count(),0);
    assert.deepEqual(errors,[]);
    console.log('First chunk, split UTF-8, XSS, stop, history and clear passed');
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
