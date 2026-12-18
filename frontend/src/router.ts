import {createRouter,createWebHashHistory} from 'vue-router'
export const navigation=[
  {path:'/overview',label:'运营概览',icon:'DataAnalysis',group:'工作空间'},
  {path:'/stations',label:'场站设施',icon:'OfficeBuilding',group:'工作空间'},
  {path:'/orders',label:'充电订单',icon:'Tickets',group:'工作空间'},
  {path:'/operations',label:'设备运维',icon:'FirstAidKit',group:'运营管理'},
  {path:'/inventory',label:'备件库存',icon:'Box',group:'运营管理'},
  {path:'/members',label:'用户会员',icon:'User',group:'运营管理'},
  {path:'/settlements',label:'结算对账',icon:'Wallet',group:'运营管理'},
  {path:'/reservations',label:'预约排队',icon:'Calendar',group:'车主服务'},
  {path:'/notices',label:'公告通知',icon:'Bell',group:'车主服务'},
]
export default createRouter({history:createWebHashHistory(),routes:[
  {path:'/',redirect:'/overview'},
  // 客户工作台由 App 按服务端身份渲染，平台账号访问这些路径时返回有权限的页面。
  {path:'/owner',component:{render:()=>null}},
  {path:'/enterprise',component:{render:()=>null}},
  {path:'/overview',component:()=>import('./pages/OverviewPage.vue')},
  {path:'/stations',component:()=>import('./pages/StationsPage.vue')},
  ...navigation.filter(n=>!['/overview','/stations'].includes(n.path)).map(n=>({path:n.path,component:()=>import('./pages/ResourcePage.vue'),props:{entity:n.path==='/operations'?'alarms':n.path.slice(1),title:n.label}})),
  {path:'/:pathMatch(.*)*',redirect:'/overview'},
]})
