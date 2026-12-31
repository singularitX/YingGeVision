// 使用本地网站验证两页导航和按钮反馈，不连接摄像头或在线问答。
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.env.YINGGE_URL||'http://127.0.0.1:7865';

// null 保留浏览器实际读取的 Windows 偏好。不要用模拟的 no-preference 代替。
async function checkSystem(browser){
  const page=await browser.newPage({reducedMotion:null});
  page.setDefaultTimeout(5000);
  const choose=async value=>{
    await page.click('#guide');
    await page.selectOption('#motionMode',value);
    await page.keyboard.press('Escape');
  };
  try{
    await page.goto(base);
    await page.waitForSelector('.seq-item');
    const soft=await page.evaluate(()=>matchMedia('(prefers-reduced-motion: reduce)').matches);
    const feedback=()=>page.locator('#sound').evaluate(el=>{
      el.click();
      return el.getAnimations().flatMap(a=>a.effect.getKeyframes()).map(k=>k.filter||k.scale).filter(Boolean);
    });
    assert.equal(await page.inputValue('#motionMode'),'full','first visit defaults to full motion');
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.click('nav a[href="/culture"]');
    await page.waitForSelector('#nodeList button');
    assert.equal(await page.inputValue('#motionMode'),'full');
    await page.click('[data-tab="roles"]');
    assert.ok(await page.locator('[data-tab="roles"]').evaluate(el=>el.getAnimations().some(a=>
      a.effect.getKeyframes().some(k=>k.scale))),'full motion overrides Windows reduction');
    await choose('off');
    await page.click('nav a[href="/"]');
    await page.waitForSelector('.seq-item');
    assert.deepEqual(await feedback(),[]);
    assert.equal(await page.evaluate(()=>document.getAnimations().length),0);
    await choose('auto');
    await page.reload();
    await page.waitForSelector('.seq-item');
    assert.equal(await page.inputValue('#motionMode'),'auto');
    assert.equal(await page.evaluate(()=>document.documentElement.dataset.motion),'soft');
    assert.ok((await feedback()).some(v=>v.includes('brightness')));
    await choose('full');
    await page.reload();
    assert.equal(await page.inputValue('#motionMode'),'full');
    console.log('default full with system',soft?'reduce':'no-preference','and saved full/off/auto OK');
  }finally{await page.close()}
}

async function check(browser,mobile,reduce){
  const page=await browser.newPage({
    viewport:mobile?{width:390,height:844}:{width:1440,height:900},
    hasTouch:mobile,isMobile:mobile,reducedMotion:reduce?'reduce':'no-preference'
  });
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.setDefaultTimeout(6000);
  await page.addInitScript(()=>{
    window.transitions=[];
    addEventListener('pagereveal',event=>{
      if(!event.viewTransition)return;
      event.viewTransition.ready.then(()=>{
        window.transitions.push(document.getAnimations().map(a=>a.animationName).filter(Boolean));
      }).catch(()=>{});
    });
  });
  const $=s=>page.locator(s);
  const settle=()=>page.evaluate(()=>Promise.all(document.getAnimations().filter(a=>
    Number.isFinite(a.effect?.getComputedTiming().endTime)).map(a=>a.finished.catch(()=>{}))));
  async function navigate(url,ready){
    const link=$('nav a[href="'+url+'"]');
    if(mobile)await link.tap();else await link.click();
    await $(ready).first().waitFor();
    await page.waitForFunction(()=>window.transitions.length>0,null,{timeout:3000});
    await settle();
    const records=await page.evaluate(()=>window.transitions);
    if(reduce){
      assert.ok(records.flat().includes('page-fade'),JSON.stringify(records));
      assert.ok(!records.flat().includes('page-in'));
    }
    else{
      assert.ok(records.flat().includes('page-in'),JSON.stringify(records));
      assert.ok(records.flat().includes('page-out'));
    }
    assert.equal(await $('nav a[aria-current]').getAttribute('href'),url);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),page.viewportSize().width);
  }
  try{
    await page.goto(base+'/');
    await $('.seq-item').first().waitFor();
    assert.equal(await $('#motionMode').inputValue(),'full');
    if(reduce){
      await $('#guide').click();
      await $('#motionMode').selectOption('auto');
      await page.keyboard.press('Escape');
    }
    if(!mobile){
      const trigger=$('#importBtn');
      await trigger.hover();
      await settle();
      assert.equal(await trigger.evaluate(el=>getComputedStyle(el).transform!=='none'),!reduce);
      await page.mouse.down();
      await settle();
      assert.equal(await trigger.evaluate(el=>parseFloat(getComputedStyle(el).scale)<1),!reduce);
      await page.mouse.move(1,1);
      await page.mouse.up();
    }
    await navigate('/culture','#nodeList button');
    const roles=$('[data-tab="roles"]');
    if(mobile)await roles.tap();else await roles.press('Enter');
    await $('#tab-roles').waitFor();
    if(reduce)assert.ok(await $('#tab-roles').evaluate(el=>el.getAnimations().every(a=>
      a.effect.getKeyframes().every(k=>k.opacity===undefined||Number(k.opacity)>=.4))),
      'tab content should remain visible throughout a soft transition');
    const pressed=await roles.evaluate(el=>el.getAnimations().some(a=>a.effect.getKeyframes().some(k=>k.scale)));
    assert.equal(pressed,!reduce,'button feedback');
    if(reduce)assert.ok(await roles.evaluate(el=>el.getAnimations().some(a=>
      a.effect.getKeyframes().some(k=>k.filter?.includes('brightness')))),'soft feedback');
    await page.evaluate(()=>{
      for(const id of ['craft','ar','roles','graph'])document.querySelector('[data-tab="'+id+'"]').click();
    });
    await page.waitForFunction(()=>!document.querySelector('#tab-graph').hidden);
    assert.deepEqual(await $('main>section:visible').evaluateAll(list=>list.map(el=>el.id)),['tab-graph']);
    await $('#nodeDetail img').evaluate(el=>el.decode());
    let release;
    const wait=new Promise(resolve=>{release=resolve});
    await page.route('**/graph/role_shiqian.jpg',async route=>{await wait;await route.continue().catch(()=>{})});
    await $('[data-node="role_shiqian"]').click();
    if(!reduce)assert.ok(await $('#nodeDetail img').evaluateAll(imgs=>imgs.some(img=>img.naturalWidth>0)),'previous image still visible');
    await $('[data-node="role_likui"]').click();
    release();
    await $('#nodeDetail img').first().evaluate(el=>el.decode());
    await settle();
    assert.equal(await $('#nodeDetail img').count(),1);
    assert.match(await $('#nodeDetail img').getAttribute('src'),/role_likui/);
    assert.match(await $('#nodeDetail h2').innerText(),/李逵/);
    await navigate('/','.seq-item');
    await $('.seq-item').nth(2).click();
    await page.waitForFunction(()=>Math.abs(document.querySelector('#video').currentTime-18)<.1);
    if(reduce){
      await settle();
      assert.equal(await page.evaluate(()=>document.getAnimations().length),0);
    }
    if(!reduce){
      await page.evaluate(()=>document.querySelector('#sound').click());
      await page.emulateMedia({reducedMotion:'reduce'});
      await page.waitForFunction(()=>document.getAnimations().length===0);
      await page.emulateMedia({reducedMotion:'no-preference'});
    }
    await page.goBack();
    await $('#nodeList button').first().waitFor();
    assert.equal(await $('nav a[aria-current]').getAttribute('href'),'/culture');
    await page.goForward();
    await $('.seq-item').first().waitFor();
    assert.equal(await $('nav a[aria-current]').getAttribute('href'),'/');
    assert.deepEqual(errors,[]);
    console.log(mobile?'mobile':'desktop',reduce?'reduced':'animated','OK');
  }finally{await page.close()}
}
(async()=>{
  const browser=await chromium.launch({channel:process.env.YINGGE_BROWSER||'msedge',headless:true});
  try{
    console.log(browser.version());
    await checkSystem(browser);
    for(const mobile of [false,true])for(const reduce of [false,true])await check(browser,mobile,reduce);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
