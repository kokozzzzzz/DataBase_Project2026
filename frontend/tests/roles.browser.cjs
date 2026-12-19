// 仅本机隔离测试库。只允许登录、退出及读取，禁止业务写入。
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base=process.env.FRONTEND_URL||'http://127.0.0.1:15173/'
const roles={
 owner:['OWNER','owner','查询场站'],company:['ENTERPRISE','enterprise','批量开卡'],
 admin:['ADMIN','overview','客户服务'],station:['STATION','stations','设施管理'],
 station2:['STATION','stations','费率发布'],maintenance:['MAINTENANCE','operations','运维操作'],
 warehouse:['WAREHOUSE','inventory','库存操作'],member:['MEMBERSHIP','members','活动管理'],
 finance:['FINANCE','settlements','结算操作'],notice:['NOTICE','notices','公告与送达'],viewer:['VIEWER','overview',null]
}
;(async()=>{
 assert.equal(new URL(base).hostname,'127.0.0.1')
 const password=process.env.DEMO_LOGIN_PASSWORD
 assert.ok(password,'请通过本机环境变量 DEMO_LOGIN_PASSWORD 提供演示账号密码')
 const health=await fetch(base+'api/health',{redirect:'error'})
 assert.equal(health.headers.get('X-Demo-Schema'),'charging_platform_test')
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true})
 const errors=[]
 try{
 for(const [account,[role,path,button]] of Object.entries(roles)){
   const p=await b.newPage({viewport:{width:1366,height:768},locale:'zh-CN',reducedMotion:'reduce'})
   p.setDefaultTimeout(6500)
   p.on('pageerror',e=>errors.push([account,e.message]))
   p.on('response',r=>{const url=new URL(r.url()).pathname
     if(r.status()>=400 && !(url==='/api/auth/me'&&r.status()===401))errors.push([account,url,r.status()])
   })
   await p.route('**/*',r=>{
     const req=r.request(), u=new URL(req.url())
     if(u.origin===new URL(base).origin && (req.method()==='GET'||(req.method()==='POST'&&['/api/auth/login','/api/auth/logout'].includes(u.pathname))))return r.continue()
     errors.push([account,'意外请求',u.pathname]);return r.abort()
   })
   const btn=name=>p.getByRole('button',{name,exact:true}).first()
   const capture=async tag=>{
     await p.waitForLoadState('networkidle')
     if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))errors.push([account,'overflow',tag])
     if(process.env.CAPTURE)await p.screenshot({path:'live-'+account+'-'+tag+'.png'})
   }
   try{
    await p.goto(base)
    await p.locator('#operator-name').fill(account)
    await p.locator('#operator-password').fill(password)
    const login=p.waitForResponse(r=>r.url()===base+'api/auth/login')
    await btn('登录工作台').click()
    const response=await login
    assert.equal(response.status(),200)
    const user=(await response.json()).user
    assert.equal(user.username,account)
    assert.equal(user.role,role)
    await p.waitForURL('**/#/'+path)
    if(button)await btn(button).waitFor()
    await capture('home')
    const customer=['OWNER','ENTERPRISE'].includes(role)
    if(customer)assert.equal(await p.locator('nav a').count(),0)
    if(!['ADMIN','VIEWER'].includes(role)){
      const denied=await p.request.get(base+'api/resources/'+(role==='FINANCE'?'members':'settlements'))
      assert.equal(denied.status(),403)
    }
    assert.equal(await p.getByRole('button',{name:/（预览）/}).count(),0)
    const canApply=['ADMIN','MEMBERSHIP','STATION','FINANCE','MAINTENANCE'].includes(role)
    const small=async tag=>{
      await p.setViewportSize({width:390,height:844})
      await p.waitForTimeout(380)
      await capture(tag+'-mobile')
      await p.setViewportSize({width:1366,height:768})
    }
    if(customer){
      await p.getByRole('tab',{name:account==='owner'?'订单申诉':'对公结算'}).click()
      await btn('提交申请').click()
      await p.locator('.service .is-error').first().waitFor()
      await small('request')
      await p.getByRole('tab',{name:account==='owner'?'我的充电':'车辆与月账'}).click()
    }else if(canApply){
      await btn('业务办理').click()
      await p.locator('.service:visible').first().waitFor()
      await capture('applications')
      await small('applications')
      if(role==='ADMIN'||role==='STATION'){
        if(role==='ADMIN')await p.getByText('停运计划',{exact:true}).first().click()
        await p.locator('.plans .el-select').first().click()
        await p.getByRole('option').first().click()
        await btn('新增停运计划').click()
        await p.locator('.plans .el-form-item.is-error').first().waitFor()
        await capture('outages')
        await small('outages')
      }
      await p.keyboard.press('Escape')
      await p.waitForTimeout(450)
    }else assert.equal(await btn('业务办理').count(),0)
    if(account==='owner'){
      await p.getByText('公告',{exact:true}).first().click()
      await capture('notices')
      for(const tab of ['找站预约','预约排队','优惠券','车辆']){
        await p.getByText(tab,{exact:true}).first().click()
        if(tab==='车辆')await btn('添加车辆').click()
        await capture(tab)
      }
      await p.getByText('订单',{exact:true}).first().click()
      await p.locator('.ticket').first().waitFor()
      await capture('orders')
    }else if(account==='company'){
      await p.getByRole('tab',{name:'月结对账'}).click()
      const info=await p.request.get(base+'api/portal/fleet/60021?month=2026-11&page=1')
      assert.equal(info.status(),200)
      const {summary}=await info.json()
      assert.ok(Number(summary.order_count)>0)
      console.log('企业月账 60021 2026-11',summary.order_count,summary.net_paid_amount)
      await capture('month')
      await p.getByRole('tab',{name:'额度与价格'}).click()
      await capture('quota')
    }else if(account==='viewer'){
      await p.goto(base+'#/settlements')
      await btn('详情').waitFor()
      assert.equal(await btn('结算操作').count(),0)
      await btn('详情').click()
      await p.getByText('外部账单比对',{exact:true}).waitFor()
      assert.equal(await btn('逐笔比对').count(),0)
      await capture('read')
    }else if(!customer){
      if(account==='finance')await btn('详情').click()
      else await btn(button).click()
      if(account==='finance')await p.getByText('外部账单比对',{exact:true}).waitFor()
      else await p.locator('.el-dialog:visible,.el-drawer:visible').first().waitFor()
      if(account==='member')await p.getByText('本库尚未安装',{exact:false}).waitFor({state:'hidden'})
      await capture('dialog')
    }
    await small('detail')
    if(account==='admin'){
      await p.setViewportSize({width:1024,height:768})
      await p.keyboard.press('Escape')
      await p.waitForTimeout(450)
      for(const route of ['stations','orders','operations','inventory','members','settlements','reservations','notices','overview']){
        await p.goto(base+'#/'+route)
        await p.waitForTimeout(350)
        await capture(route)
      }
    }
    const warnings=await p.locator('.el-alert--error:visible,.el-message--error:visible').count()
    assert.equal(warnings,0)
    console.log('PASS',account,role,path)
   }catch(e){
     errors.push([account,e.message.slice(0,145)])
     if(process.env.CAPTURE)await p.screenshot({path:'problem-'+account+'.png'})
   }finally{
     await p.keyboard.press('Escape');await p.waitForTimeout(360)
     const exit=p.getByRole('button',{name:/^退出(登录)?$/}).first()
     if(await exit.isVisible()){
       await exit.click({timeout:2500}).then(()=>p.locator('#operator-name').waitFor()).catch(()=>errors.push([account,'退出失败']))
     }
     await p.close()
   }
 }
 assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
