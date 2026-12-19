// 仅本机 charging_platform_test。除登录和退出外，拒绝任何写请求。
const assert = require('node:assert/strict')
const {chromium} = require('playwright')
const base = process.env.FRONTEND_URL || 'http://127.0.0.1:15173/'
const password = process.env.DEMO_LOGIN_PASSWORD

async function check(browser, owner) {
  const page = await browser.newPage({viewport:{width:1440,height:900},locale:'zh-CN'})
  page.setDefaultTimeout(8000)
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/*',route=>{
    const req=route.request(), url=new URL(req.url())
    if (url.origin === new URL(base).origin && (req.method()==='GET' ||
        req.method()==='POST' && ['/api/auth/login','/api/auth/logout'].includes(url.pathname))) return route.continue()
    errors.push(url.pathname)
    return route.abort()
  })
  const btn = name => page.getByRole('button',{name,exact:true}).first()
  const path = owner ? '/api/portal/home' : '/api/stations'
  const search = page.getByPlaceholder(owner?'场站、地址、运营商或枪编号':'搜索场站、地址或运营商')
  const total = result => owner ? result.gun_total : result.total
  const items = result => owner ? result.guns : result.items
  const ids = result => items(result).map(row=>owner?row.gun_id:row.station_id)
  async function read(action){
    const response=page.waitForResponse(r=>new URL(r.url()).pathname===path)
    await action()
    const r=await response
    assert.equal(r.status(),200)
    const result=await r.json()
    await page.getByText('共 '+total(result)+(owner?' 把充电枪':' 座场站'),{exact:true}).first().waitFor()
    return result
  }
  async function query(value){
    await search.fill(value)
    return read(()=>btn('查询场站').click())
  }
  try{
    await page.goto(base)
    await page.locator('#operator-name').fill(owner?'owner':'station')
    await page.locator('#operator-password').fill(password)
    const first=await read(()=>btn('登录工作台').click())
    const list=owner?'.station-table':'.station-grid'
    for(const [q,site] of [['望京','望京花园充电站'],['望京花园充电站','望京花园充电站'],
      ['望京北路36号','望京花园充电站'],['望京花园新能源服务有限公司','望京花园充电站'],
      ['B-FORMAL-v1-01','望京花园充电站'],['学院路','学院路充电站']]){
      const result=await query(q)
      assert.ok(total(result)>0,q)
      await page.locator(list).getByText(site,{exact:true}).first().waitFor()
    }
    for(const q of ['朝阳区','海淀区']){
      const result=await query(q)
      assert.ok(total(result)>1)
      assert.ok(items(result).some(row=>row.address.includes(q)),'原地址匹配')
      assert.ok(items(result).some(row=>row.address==='虚构课设测试地址'),'展示地址匹配')
      console.log(owner?'车主':'平台',q,total(result))
    }
    const start=await query('北京市')
    const seen=ids(start)
    assert.ok(total(start)>seen.length)
    while(seen.length<total(start)){
      const more=await read(()=>page.locator('.el-pagination:visible .btn-next').first().click())
      assert.ok(items(more).length>0)
      seen.push(...ids(more))
    }
    assert.equal(seen.length,total(start))
    assert.equal(new Set(seen).size,total(start))
    if(!owner){
      await page.locator('.filter-bar .el-select').first().click()
      const filtered=await read(()=>page.getByRole('option',{name:'开放',exact:true}).click())
      assert.equal(filtered.page,1)
      assert.ok(filtered.items.every(r=>r.status==='OPEN'))
    }
    assert.equal(total(await query('不存在的场站_043_zzz')),0)
    const reset=await read(()=>btn('重置').click())
    assert.deepEqual(ids(reset),ids(first))
    assert.equal(total(reset),total(first))
    assert.equal(await search.inputValue(),'')
    if(owner){
      await page.setViewportSize({width:390,height:844})
      await query('学院路')
      await page.locator('.station-list:visible').getByText(/学院路28号/).first().waitFor()
    }
    assert.deepEqual(errors,[])
    console.log('PASS',owner?'owner':'station','原名、展示名、区域、运营商、分页、重置')
  } finally {
    const exit=page.getByRole('button',{name:/^退出(登录)?$/}).first()
    if(await exit.isVisible()){
      await exit.click()
      await page.locator('#operator-name').waitFor()
    }
    await page.close()
  }
}

;(async()=>{
  assert.equal(new URL(base).hostname,'127.0.0.1')
  assert.ok(password,'请通过本机环境变量 DEMO_LOGIN_PASSWORD 提供口令')
  const health=await fetch(base+'api/health',{redirect:'error'})
  assert.equal(health.headers.get('X-Demo-Schema'),'charging_platform_test')
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true})
  try{await check(browser,false);await check(browser,true)}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
