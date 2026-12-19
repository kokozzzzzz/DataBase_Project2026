// 仅在浏览器拦截接口，静态文件取自本机构建。全部用户和业务响应为测试样例。
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base=process.env.FRONTEND_URL||'http://127.0.0.1:15173/'
if(!['127.0.0.1','localhost'].includes(new URL(base).hostname))throw new Error('只允许本机测试')
const users={OWNER:'车主演示',ENTERPRISE:'企业演示',ADMIN:'平台演示',FINANCE:'财务演示',VIEWER:'只读演示'}
const home={
 OWNER:{notices:[{notice_id:1,title:'服务通知',content:'本公告用于演示发布/撤回流程。',name:'原站名'}],profile:{user_id:'1001',balance:'218.00',real_name_status:'VERIFIED',level_name:'银卡会员'},demo:true,
 vehicles:[{vehicle_id:'101',model:'纯电轿车',vehicle_status:'ACTIVE'}],coupons:[{promotion_name:'夜间充电优惠',coupon_id:'2',minimum_spend:'20.00',valid_to:'2027-02-01'}],
 applications:[],admissions:[{channel:'RESERVATION',admission_id:'324',vehicle_id:'101',gun_id:'87',status:'BOOKED',starts_at:'2026-12-18T17:00:00',ends_at:'2026-12-18T18:00:00'}],
 orders:[{name:'滨河公园充电站',state:'BILLED',order_id:'802',payable:'13.00',paid:'13.00',total_kwh:'11.25',refunded:'0',confirmed_at:'2026-12-11',starts_at:'2026-12-11T13:20:00'}],
 guns:['B-FORMAL-v1-01','青山路充电站','体育中心充电站'].map((name,i)=>({name,station_id:String(7200001+i),address:['虚构课设测试地址','青山路 36 号','体育中心地下停车场'][i],gun_type:'DC',gun_id:String(87+i),status:i===2?'OCCUPIED':'READY',max_kw:120,parking_fee_hour:'2.00'}))},
 ENTERPRISE:{profile:{enterprise_name:'青山城市配送有限公司'},fleets:[{fleet_name:'城东配送车队',fleet_id:'72'}]},
 ADMIN:{owners:[{user_id:'1001'}],enterprises:[{enterprise_id:'777',enterprise_name:'青山城市配送有限公司'}]}
}
const fleet={history:[],closed:false,summary_hash:'a'.repeat(64),items:[{order_id:'802',vehicle_id:'101',station_name:'滨河公园充电站',total_kwh:'11.25',payable_amount:'13.00',paid_amount:'13.00',refund_amount:'0.00',net_paid_amount:'13.00'}],summary:{order_count:1,total_kwh:'11.25',payable_amount:'13.00',paid_amount:'13.00',refund_amount:'0.00',net_paid_amount:'13.00'},quota:{quota_limit:'800',remaining_value:'787'},drivers:[{user_id:'1001',vehicle_id:'101',fleet_vehicle_id:'325',model:'纯电轿车'}],pending:[]}
const statement={settlement_id:'66',station_name:'滨河公园充电站',statement_no:'S2026110001',status:'GENERATED',unresolved_difference_count:1,period_start:'2026-11-01',period_end:'2026-12-01',payable_amount:'7.84',net_invoice_amount:'1.50',invoice_available_amount:'6.34'}
const detail={statement,details:[{settlement_detail_id:'112',order_id:'802',detail_type:'ORDER',detail_discount_amount:'2.00',success_paid_amount:'10.00',total_refunded_amount:'3.00',detail_payable_amount:'7.84'}],truncated:[],
 differences:[{difference_id:'42',order_id:'802',status:'CONFIRMED',description:'外部支付金额不一致',operator_result:'AGREE',platform_result:'AGREE'}],
 comparisons:[{settlement_detail_id:'112',metric:'PAYMENT',source_reference:'支付单 013',external_value:'9.50',system_value:'10.00',difference_id:'42'}],
 adjustments:['10','11'].map((submitted_by,i)=>({submitted_by,request_id:String(i+1),difference_id:i?'42':'41',target_settlement_id:'67',adjustment_amount:'-0.50',description:'支付差额调减',effective_at:'2026-12-04T13:00:00',status:'PENDING'})),
 can_confirm:false,can_issue:false,incoming_requests:[],evidence:{PLATFORM:null,OPERATOR:null},evidence_version:1,earliest_signature:'2026-12-01T00:00:00',evidence_history:[],invoices:[]}
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true})
 try{
 const p=await b.newPage({viewport:{width:1360,height:900},locale:'zh-CN',reducedMotion:'reduce'})
 p.setDefaultTimeout(4500)
 const errors=[],commands=[]
 p.on('pageerror',e=>errors.push(e.message))
 let role=''
 const auth=()=>({csrf_token:'test-only',user:{username:users[role],role,account_id:role==='ADMIN'?'10':'11',permissions:['ADMIN','FINANCE','VIEWER'].includes(role)?['settlements']:[]}})
 await p.route('**/api/**',r=>{
   const q=r.request(),path=new URL(q.url()).pathname.slice(5)
   const fill=(json,status=200)=>r.fulfill({json,status})
   if(path==='health')return r.fulfill({json:{status:'ok'},headers:{'X-Demo-Schema':'charging_platform_test'}})
   if(path==='openapi.json')return fill({paths:{'/api/portal/home':{},'/api/service/commands':{}}})
   if(path==='auth/login'){
     const login=q.postDataJSON()
     assert.deepEqual(Object.keys(login).sort(),['password','username'])
     role=login.username
     return fill(auth())
   }
   if(path==='auth/me')return role?fill(auth()):fill({detail:'请先登录'},401)
   if(path==='auth/logout'){role='';return fill({})}
   if(path==='service/applications')return fill({items:role==='ADMIN'?[{application_id:'49',kind:'REFUND',own:false,order_id:'802',status:'PENDING',reason:'金额不符'},{application_id:'50',kind:'MOVE',own:true,status:'PENDING',reason:'自提迁移'}]:[]})
   if(path==='facilities/options')return fill({stations:[{station_id:'1',name:'滨河公园充电站'}],piles:[]})
   if(path==='portal/home')return fill({requests:[],...home[role]})
   if(path==='portal/fleet/72')return fill(fleet)
   if(path==='resources/settlements')return fill({items:[statement],page:1,total:1,page_size:12})
   if(path==='d-operations/settlements/66')return fill(detail)
   if(['portal/commands','d-operations/commands','service/commands'].includes(path)){
     assert.ok(q.headers()['idempotency-key'])
     assert.equal(q.headers()['x-csrf-token'],'test-only')
     const body=q.postDataJSON()
     commands.push(body)
     return fill({object_id:'2',object_type:'test',replayed:false,status:'APPROVED',matched:false,difference_id:'42',external_value:'9.50',system_value:'10.00'})
   }
   errors.push(path);return fill({},404)
 })
 const click=async name=>p.getByRole('button',{name,exact:true}).first().click()
 const tab=async name=>p.getByRole('tab',{name,exact:true}).click()
 const visible=async name=>p.getByText(name,{exact:true}).first().waitFor()
 const login=async r=>{
    await p.locator('#operator-name').fill(r)
    await p.locator('#operator-password').fill('dummy-input')
    await click('登录工作台')
    await p.waitForURL('**/#/'+({OWNER:'owner',ENTERPRISE:'enterprise'}[r]||'settlements'))
 }
 const logout=async()=>{await p.getByRole('button',{name:/^退出(登录)?$/}).click();await p.locator('#operator-name').waitFor()}
 const shot=async name=>{
   await p.waitForTimeout(420)
   await p.locator('.el-message').first().waitFor({state:'hidden'})
   if(await p.evaluate(()=>document.body.scrollWidth>innerWidth+1))errors.push('overflow '+name)
   if(process.env.CAPTURE)await p.screenshot({path:name+'.png'})
 }
 const select=async (container,label)=>{
   await p.locator(container+' .el-select:visible').first().click()
   await p.getByRole('option',{name:label}).first().click()
 }
 await p.goto(base+'#/enterprise')
 await shot('login')
 await login('OWNER')
 await visible('找站预约')
 await p.reload()
 await visible('找站预约')
 await p.goto(base+'#/settlements');await p.waitForURL('**/#/owner')
 const stationRow=p.locator('.el-table__row:visible').filter({hasText:'望京花园充电站'}).first()
 await stationRow.waitFor()
 assert.match(await stationRow.innerText(), /北京市朝阳区望京北路36号，花园东门停车场/)
 assert.doesNotMatch(await p.locator('body').innerText(), /虚构课设测试地址|当前为演示环境|按北京时间填写，/)
 await shot('owner')
 await p.getByText('车辆',{exact:true}).first().click()
 await click('添加车辆')
 await p.getByText(/车牌号需为/).first().waitFor()
 assert.equal(commands.length,0)
 await p.getByText('找站预约',{exact:true}).first().click()
 await click('选择')
 await select('.portal',/纯电轿车/)
 await click('现场排队')
 await visible('确认到站')
 assert.deepEqual(commands[0],{action:'queue',vehicle_id:'101',gun_id:'87'})
 await p.getByText('公告',{exact:true}).first().click()
 await visible('本公告用于演示发布/撤回流程。')
 for(const name of ['订单','车辆','优惠券','找站预约'])await p.getByText(name,{exact:true}).first().click()
 await p.setViewportSize({width:390,height:844})
 await p.locator('.station-list button').nth(1).click()
 assert.equal(await p.locator('.station-list button').nth(1).getAttribute('aria-pressed'),'true')
 await p.locator('.station-list button').first().waitFor()
 assert.match(await p.locator('.station-list button').first().innerText(),/望京北路36号/)
 await shot('owner-phone')
 await p.getByText('订单',{exact:true}).first().click()
 await shot('order-phone')
 await tab('订单申诉')
 await select('.service',/退款申诉/)
 await p.locator('.service .el-select').nth(1).click()
 await p.getByRole('option',{name:/802/}).first().click()
 await p.locator('.service textarea').fill('核对实收金额')
 await click('提交申请');await click('确认')
 await p.waitForTimeout(450)
 assert.deepEqual(commands.at(-1),{action:'complaint',kind:'REFUND',order_id:'802',reason:'核对实收金额'})
 await logout()
 console.log('PASS owner, session, route isolation, queue')
 await login('ENTERPRISE')
 await tab('月结对账')
 await p.locator('.bill-list').getByText('净支付 ¥13.00').waitFor()
 await shot('fleet-phone')
 await p.setViewportSize({width:1360,height:900})
 await shot('fleet')
 await tab('额度与价格')
 await p.locator('textarea:visible').fill('企业用电专属价格申请')
 await click('申请专属价格')
 await p.waitForTimeout(350)
 assert.equal(commands.at(-1).action,'price')
 await logout()
 console.log('PASS enterprise, bill, price')
 await login('ADMIN')
 await p.setViewportSize({width:390,height:844})
 await shot('admin-phone')
 await p.setViewportSize({width:1360,height:900})
 await click('业务办理')
 await visible('退款申诉 #49')
 assert.equal(await p.getByRole('button',{name:'通过',exact:true}).count(),1)
 await p.getByPlaceholder('填写审核结论及依据').fill('已核对凭证')
 await click('通过');await click('确认');await p.waitForTimeout(450)
 assert.deepEqual(commands.at(-1),{action:'review',application_id:'49',approve:true,conclusion:'已核对凭证'})
 await p.keyboard.press('Escape');await p.waitForTimeout(450)
 await click('客户服务');await visible('创建账号');await shot('service')
 await tab('处理申请');await p.keyboard.press('Escape');await p.waitForTimeout(420)
 await click('详情');await visible('审核申请')
 assert.equal(await p.getByRole('button',{name:'审核申请'}).count(),1)
 assert.equal(await p.getByRole('button',{name:'确认结算单'}).count(),0)
 await shot('review')
 await click('审核申请')
 await select('.el-dialog',/批准/)
 await p.locator('.el-dialog:visible textarea').fill('核查无误')
 await p.locator('.el-dialog:visible .el-button--primary').last().click()
 const beforeReview=commands.length
 await click('返回核对')
 assert.equal(commands.length,beforeReview)
 await p.locator('.el-dialog:visible .el-button--primary').last().click()
 await click('确认办理')
 await p.waitForTimeout(500)
 assert.deepEqual(commands.at(-1),{action:'difference.review',request_id:'2',approve:true,review_note:'核查无误'})
 await p.keyboard.press('Escape');await p.waitForTimeout(420);await logout()
 console.log('PASS admin service, self-review guard, review')
 await login('FINANCE');await click('详情');await visible('逐笔比对')
 assert.equal(await p.getByRole('button',{name:'审核申请'}).count(),0)
 await click('逐笔比对')
 await select('.el-dialog',/成功支付/)
 const inputs=p.locator('.el-dialog:visible input.el-input__inner:not(:disabled)')
 await inputs.first().fill('模拟支付单')
 await inputs.last().fill('9.50')
 await p.locator('.el-dialog:visible .el-button--primary').last().click()
 await p.waitForTimeout(400)
 assert.equal(commands.at(-1).action,'settlement.compare')
 assert.equal(commands.at(-1).external_value,'9.50')
 await p.keyboard.press('Escape');await p.waitForTimeout(400)
 statement.unresolved_difference_count=0
 detail.can_confirm=true
 await click('详情');await click('确认结算单')
 detail.can_confirm=false
 detail.can_issue=true
 statement.status='CONFIRMED'
 await p.locator('.el-dialog:visible .el-button--primary').last().click()
 await click('确认办理')
 await visible('登记普通发票')
 assert.equal(commands.at(-1).action,'settlement.confirm')
 await click('登记普通发票')
 assert.equal(await p.locator('.el-dialog:visible input[type=password]').count(),0)
 await select('.el-dialog',/企业/)
 await p.locator('.el-dialog:visible input[type=password]').fill('TEST12345678901234')
 await select('.el-dialog',/个人/)
 assert.equal(await p.locator('.el-dialog:visible input[type=password]').count(),0)
 await inputs.nth(0).fill('202612180002')
 await inputs.nth(1).fill('个人')
 await inputs.nth(2).fill('6.34')
 await p.locator('.el-dialog:visible .el-button--primary').last().click()
 await click('确认办理')
 await p.waitForTimeout(450)
 assert.deepEqual(commands.at(-1),{action:'invoice.issue',settlement_id:'66',buyer_type:'PERSONAL',invoice_title:'个人',invoice_number:'202612180002',invoice_amount:'6.34'})
 await p.keyboard.press('Escape');await p.waitForTimeout(400)
 await logout()
 console.log('PASS finance comparison, role guard, confirmation, invoice and tax removal')
 await login('VIEWER');await click('详情');await visible('外部账单比对')
 assert.equal(await p.getByRole('button',{name:'逐笔比对'}).count(),0)
 assert.deepEqual(errors,[])
 console.log('PASS viewer, no errors')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
