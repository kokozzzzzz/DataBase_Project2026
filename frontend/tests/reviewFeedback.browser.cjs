// 拦截全部 API，核对错误定位和只读业务内容。不会向数据库提交操作。
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base=process.env.FRONTEND_URL||'http://127.0.0.1:15173/'
;(async()=>{
 assert.equal(new URL(base).hostname,'127.0.0.1')
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true})
 const p=await browser.newPage({viewport:{width:1440,height:960},locale:'zh-CN'})
 const errors=[],commands=[]
 p.setDefaultTimeout(4800)
 const content='本公告用于演示发布/撤回流程。'
 const station={station_id:'7200001',name:'B-FORMAL-v1-01',status:'OPEN',address:'虚构课设测试地址'}
 const notice={notice_id:'9',station_name:'公园站',title:'服务通知',notice_type:'PUBLIC',status:'PUBLISHED',content}
 p.on('pageerror',e=>errors.push(e.message))
 await p.route('**/api/**',r=>{
   const req=r.request(),path=new URL(req.url()).pathname.slice(5)
   const reply=(json,status=200)=>r.fulfill({json,status,headers:{'X-Demo-Schema':'charging_platform_test'}})
   if(req.method()==='POST'){
     commands.push(req.postDataJSON())
     return reply({detail:{field:'name',code:'INVALID_FIELD',message:'请核对运营商名称长度'}},422)
   }
   if(path==='auth/me')return reply({csrf_token:'mock',user:{username:'站务',role:'ADMIN',permissions:['stations','notices','orders']}})
   if(path==='openapi.json')return reply({paths:{'/api/a/commands':{},'/api/a/options':{}}})
   if(path==='health')return reply({status:'ok'})
   if(path==='facilities/options')return reply({stations:[station],
     spaces:[{station_id:'7200001',code:'A01',parking_space_id:'8'}],
     piles:[{station_id:'7200001',pile_id:'5',status:'OFFLINE',serial_no:'LC-308'}],
     guns:[{gun_id:'15',gun_no:2,pile_id:'5',station_id:'7200001',status:'DISABLED'}]})
   if(path==='resources/notices')return reply({items:[notice],total:1,page:1,page_size:12})
   if(path==='a/notices/9')return reply({notice,revisions:[{title:'第一版',content}],delivery_counts:{},notifications:[]})
   return reply({items:[],total:0,page:1,page_size:12})
 })
 const button=name=>p.getByRole('button',{name,exact:true}).first()
 const dialog=p.locator('.el-dialog:visible').last()
 const pick=async(i,label)=>{
   await dialog.locator('.el-select').nth(i).click()
   await p.getByRole('option',{name:label}).first().click()
 }
 try{
   await p.goto(base+'#/stations')
   await button('设施管理').click()
   await pick(0,'登记车位')
   await pick(1,/望京花园充电站/)
   await dialog.locator('.el-input__inner').last().fill('a01')
   await button('提交操作').click()
   await dialog.getByText(/该场站已存在此车位编号/).first().waitFor()
   await pick(0,'启用充电枪')
   await pick(1,/望京花园充电站.*LC-308.*2 号枪.*离线.*禁用/)
   await dialog.locator('.el-form-item__error').filter({hasText:'健康心跳'}).waitFor()
   assert.equal(await button('提交操作').isEnabled(),false)
   await pick(0,'登记运营商')
   await dialog.locator('.el-input__inner').last().fill('测试企业01')
   await button('提交操作').click()
   await dialog.locator('.el-form-item__error').filter({hasText:'请核对运营商名称长度'}).waitFor()
   assert.deepEqual(commands,[{action:'operator.create',name:'测试企业01'}])
   console.log('PASS duplicate space, offline gun, server field and unchanged input')
   await button('取消').click()
   await button('费率发布').click()
   await pick(0,/望京花园充电站/)
   const end=dialog.locator('.end-minute input').first()
   await end.fill('1430')
   await end.blur()
   await dialog.locator('.el-dialog__footer button').last().click()
   await dialog.getByText(/23:50—24:00.*1440/).first().waitFor()
   console.log('PASS missing tariff band')
   await button('关闭').click()
   await p.goto(base+'#/orders')
   await button('交易操作').click()
   await dialog.getByText(/请到「预约排队」/).first().waitFor()
   console.log('PASS empty admissions')
   await p.keyboard.press('Escape')
   await p.goto(base+'#/notices')
   await button('详情').click()
   await p.getByText(content,{exact:true}).first().waitFor()
   await p.getByText('第一版',{exact:true}).first().click()
   assert.equal((await p.locator('.el-drawer:visible').innerText()).split(content).length-1,2)
   assert.deepEqual(errors,[])
   console.log('PASS original announcement and revision')
 }catch(e){console.error(e.message,(await p.locator('body').innerText()).slice(-300),errors);process.exitCode=1}
 finally{await browser.close()}
})()