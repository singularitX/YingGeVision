// 本地 Flask 启动后运行 node tests/culture_qa.cjs。只有明确指定 offline 的提问可到达后端。
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.QA_BASE_URL||'http://127.0.0.1:7865';

async function main(){
  const browser=await chromium.launch({channel:process.env.YINGGE_BROWSER||'msedge',headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:900},reducedMotion:'reduce'});
    page.setDefaultTimeout(5000);
    const $=selector=>page.locator(selector),input=$('#qaInput'),send=$('#qaBtn');
    const log=$('#qaAnswer'),examples=$('#qaExamples button'),clear=$('#qaClear');
    const mode=$('#qaMode'),status=$('#qaStatus'),calls=[],errors=[];
    let state='unconfigured',hold,reply={ok:true,mode:'deepseek',answer:'模拟在线答复',sources:[],related:[],notice:'',matched:null};
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
      if(new URL(route.request().url()).origin===new URL(base).origin)return route.fallback();
      errors.push('页面尝试直接访问外站');return route.abort();
    });
    await page.route('**/api/culture/qa/status',route=>route.fulfill({
      json:{ok:true,state,model:'deepseek-flash',notice:''}
    }));
    await page.route('**/api/culture/ask',async route=>{
      const data=route.request().postDataJSON();
      calls.push(data);
      if(data.offline===true)return route.continue();
      const json=reply;
      if(hold)await hold;
      await route.fulfill({json}).catch(()=>{}); // 取消或超时后连接已断开
    });
    async function ask(text,key='Enter'){
      await input.fill(text);
      if(key)await input.press(key);else await send.click();
      await page.waitForFunction(()=>!document.getElementById('qaBtn').disabled);
    }
    async function layout(){
      for(const [width,height] of [[1920,1080],[1440,900],[1280,720],[1024,768],[851,768],[768,1024],[844,390],[390,844],[375,812],[320,660]]){
        await page.setViewportSize({width,height});
        const [chat,faq,overflow]=await page.evaluate(()=>{
          const panels=[...document.querySelectorAll('#tab-qa>.panel')];
          const sizes=panels.map(panel=>[panel,panel.querySelector('img'),panel.querySelector('h2'),panel.lastElementChild]
            .map(node=>node.getBoundingClientRect()));
          const bad=[...document.querySelectorAll('#tab-qa, #tab-qa *')].filter(el=>
            el.clientWidth && el.scrollWidth>el.clientWidth+2).map(el=>el.id||el.className);
          return [...sizes,bad];
        });
        assert.deepEqual(overflow,[],'横向溢出 '+width);
        if(width>850){
          assert.ok(chat[0].right<faq[0].left);
          assert.ok(Math.abs(chat[0].width-faq[0].width)<1);
          chat.forEach((box,i)=>{
            assert.ok(Math.abs(box.y-faq[i].y)<1&&Math.abs(box.height-faq[i].height)<1,'两栏未对齐 '+width);
          });
          assert.ok(chat[3].bottom<=height,'输入框未在首屏显示 '+width);
        }else assert.ok(chat[0].bottom<faq[0].top,'窄屏两栏应上下排列');
      }
      await page.setViewportSize({width:1440,height:900});
    }

    await page.goto(base+'/culture#qa');
    await examples.first().waitFor();
    assert.equal(await examples.count(),6,'每页六条常问');
    await status.filter({hasText:'配置DeepSeek.cmd'}).waitFor();
    const next=$('#qaNext'),prev=$('#qaPrev');
    assert.ok(await prev.isDisabled());
    const all=await examples.allTextContents();
    for(let i=1;i<3;i++){
      await next.click();
      assert.equal(await examples.count(),6);
      all.push(...await examples.allTextContents());
    }
    assert.equal(new Set(all).size,18);
    assert.ok(await next.isDisabled());
    await prev.click();
    await layout();
    console.log('分页、首屏与窄屏布局通过');

    await mode.selectOption('local');
    await input.fill('未发送的草稿');
    await examples.first().click();
    await $('#related button').first().waitFor();
    assert.equal(await input.inputValue(),'未发送的草稿');
    assert.equal(calls[0].question,all[6]);
    assert.equal(calls[0].offline,true);
    assert.match(await log.innerText(),/本地资料/);
    assert.match(await log.innerText(),/大名府/);
    assert.match(await log.locator('a').first().getAttribute('href'),/^https:\/\//);
    await $('#related button').first().click();
    await $('#tab-graph').waitFor();
    assert.match(page.url(),/#graph\//);
    await $('[data-tab=qa]').click();
    await ask('七下槌是谁编的','');
    await ask('那是哪一年呢？');
    assert.equal(calls.at(-1).history.at(-1).question,'七下槌是谁编的');
    assert.match(await log.innerText(),/大名府[\s\S]*七下槌/);
    await clear.click();
    assert.doesNotMatch(await log.innerText(),/大名府/);
    await ask('女生能跳英歌吗');
    assert.deepEqual(calls.at(-1).history,[]);
    assert.match(await log.innerText(),/西门/);
    console.log('仅本地、来源链接、图谱、追问和清空通过');

    state='ready';
    await mode.selectOption('auto');
    await status.filter({hasText:/DeepSeek V4\.1 Flash/}).waitFor();
    const attack='<img src=x onerror="window.unsafe=true">';
    reply={...reply,answer:attack+'\n'+'X'.repeat(1800),sources:[
      {url:'javascript:alert(1)',publisher:'测试',title:'不可点击'},
      {url:'https://example.com/test',publisher:'测试',title:attack}]};
    const count=calls.length;
    await input.fill('  ');
    await input.press('Enter');
    assert.equal(calls.length,count);
    await input.fill(attack);
    await input.press('Shift+Enter');
    assert.equal(calls.length,count);
    await input.press('Enter');
    await log.getByText(/DeepSeek V4\.1 Flash/).first().waitFor();
    assert.equal(calls.at(-1).offline,false);
    assert.deepEqual(calls.at(-1).history,[],'仅本地的对话不得转交在线模型');
    assert.ok((await log.innerText()).includes(attack));
    assert.equal(await log.locator('img,a[href^="javascript:"]').count(),0);
    assert.equal(await log.locator('a[href="https://example.com/test"]').count(),1);
    await layout();
    for(let i=0;i<5;i++)await ask('追问'+i,'Control+Enter');
    assert.equal(calls.at(-1).history.length,4);
    assert.equal(calls.at(-1).history[0].question,'追问0');
    assert.equal(calls.at(-1).history[0].answer.length,1500);
    assert.ok(await log.evaluate(el=>el.scrollHeight>el.clientHeight));
    await clear.click();
    console.log('模拟在线、历史上限、模式隔离、长文本及注入防护通过');

    let release;
    hold=new Promise(resolve=>{release=resolve});
    const pending=page.waitForRequest(r=>r.url().endsWith('/api/culture/ask'));
    await input.fill('延迟问题');
    await send.click();await pending;
    assert.ok(await send.isDisabled()&&await examples.first().isDisabled());
    const sent=calls.length;
    await input.fill('再次发送');await input.press('Enter');
    await clear.click();release();hold=null;
    assert.equal(calls.length,sent);
    reply={...reply,mode:'local',answer:'临时使用资料回答',sources:[],notice:'连接超时，已改用本地资料。'};
    await ask('服务超时');
    assert.match(await log.innerText(),/连接超时/);
    assert.doesNotMatch(await log.innerText(),/延迟问题|XXXXX/);
    await ask('恢复后重新提问');
    assert.deepEqual(calls.at(-1).history,[],'降级为本地的回答不应自动发送到在线模型');
    assert.deepEqual(errors,[]);
    console.log('并发保护、迟到响应隔离与超时降级通过，浏览器',browser.version());
  }finally{await browser.close()}
}

main().catch(e=>{console.error(e);process.exitCode=1});
