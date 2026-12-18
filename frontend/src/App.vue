<script setup lang="ts">
import {provide,computed,onMounted,onUnmounted,ref,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell,Refresh,ArrowDown,Menu,Close} from '@element-plus/icons-vue'
import {navigation} from './router'
import {get,post} from './api'
import {defineAsyncComponent} from 'vue'
import {discover,hasPath} from './capabilities'
import {roleLabel} from './status'
const Portal=defineAsyncComponent(()=>import('./pages/Portal.vue'))
import ServiceApplications from './components/ServiceApplications.vue'
const services=ref(false),applications=ref(false)
const canApply=computed(()=>!!operator.value&&['ADMIN','FINANCE','MAINTENANCE','STATION','MEMBERSHIP'].includes(operator.value.role)&&hasPath('/service/commands'))
const duties:Record<string,string>={
 ADMIN:'管理客户账号和服务请求，负责实名核验、活动与调账审批。不可审核自己的申请。',VIEWER:'跨模块只读查询，不办理业务。',
 STATION:'管理设施与费率、办理到站核验、开单与出账。',FINANCE:'登记收退款凭证、核对结算差异、办理开票与红冲。',
 MEMBERSHIP:'办理车主和车辆登记、会员运营、发券及车队额度。',NOTICE:'发布场站公告、处理定向通知和回执。',
 MAINTENANCE:'处理告警、工单、维修与复核。',WAREHOUSE:'管理备件、出入库、领退料与库存流水。'
}
type Operator={account_id:string;username:string;role:string;permissions:string[]}
const operator=ref<Operator|null>(null);const checking=ref(true);const username=ref('');const password=ref('');const loginError=ref('');const loggingIn=ref(false);const csrf=ref('')
const router=useRouter()
provide('operator',operator)
const schema=ref(''), logoutError=ref('')
const workspaceName=computed(()=>['charging_platform_test','charging_platform_d_verify_20261219_88'].includes(schema.value)?'演示工作台':schema.value?'历史演示库':'运营工作台')
const permission:Record<string,string>={'/overview':'overview','/stations':'stations','/orders':'orders','/operations':'alarms','/inventory':'inventory','/members':'members','/settlements':'settlements','/reservations':'reservations','/notices':'notices'}
const visibleNavigation=computed(()=>navigation.filter(n=>operator.value?.permissions.includes(permission[n.path]) || (n.path==='/operations' && operator.value?.permissions.includes('work-orders'))))
const preferred:Record<string,string>={
  WAREHOUSE:'/inventory', MAINTENANCE:'/operations', NOTICE:'/notices',
  FINANCE:'/settlements', MEMBERSHIP:'/members', STATION:'/stations'
}
const portalPath=computed(()=>operator.value?.role==='OWNER'?'/owner':operator.value?.role==='ENTERPRISE'?'/enterprise':'')
function landing(fresh=false){
  if(!operator.value)return
  const pages=visibleNavigation.value,role=operator.value.role
  if(!fresh&&!portalPath.value&&pages.some(n=>n.path===route.path))return
  const home=portalPath.value||pages.find(n=>n.path===preferred[role])?.path||pages[0]?.path
  if(home&&home!==route.path)return router.replace(home)
}
async function restore(){try{const data=await get<{user:Operator;csrf_token:string}>('/auth/me');operator.value=data.user;csrf.value=data.csrf_token;landing()}catch(error){if(!(error instanceof Error)||!error.message.includes('登录'))loginError.value=error instanceof Error?error.message:'连接失败'}finally{checking.value=false}}
async function login(){loggingIn.value=true;loginError.value='';try{const data=await post<{user:Operator;csrf_token:string}>('/auth/login',{username:username.value,password:password.value});operator.value=data.user;csrf.value=data.csrf_token;password.value='';await landing(true);await health()}catch(error){loginError.value=error instanceof Error?error.message:'登录失败'}finally{loggingIn.value=false}}
async function logout(){applications.value=false;services.value=false;logoutError.value='';try{await post('/auth/logout',{},csrf.value);expired()}catch(error){logoutError.value=error instanceof Error?error.message:'退出失败'}}
function expired(){applications.value=false;services.value=false;mobileOpen.value=false;operator.value=null;csrf.value='';username.value='';password.value='';logoutError.value=''}
onMounted(()=>window.addEventListener('console:unauthorized',expired));onUnmounted(()=>window.removeEventListener('console:unauthorized',expired))
const icons:Record<string,any>={DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell}
const route=useRoute();const mobileOpen=ref(false);const connected=ref<boolean|null>(null);const refreshing=ref(false)
const groups=computed(()=>[...new Set(visibleNavigation.value.map(n=>n.group))])
async function health(){try{const res=await get('/health');schema.value=res.demoSchema??'';connected.value=true}catch{connected.value=false}}
async function refresh(){refreshing.value=true;await health();window.dispatchEvent(new Event('console:refresh'));setTimeout(()=>refreshing.value=false,650)}
watch(()=>route.path,()=>{mobileOpen.value=false;if(operator.value)landing()})
onMounted(async()=>{await Promise.all([restore(),health(),discover()])})
</script>
<template>
  <main v-if="checking" class="auth-screen">正在检查登录状态…</main>
  <main v-else-if="!operator" class="login-view">
    <div class="login-art">
      <div class="login-brand"><img src="./assets/mark.svg" alt="">充衡</div>
      <h1>充电运营管理平台</h1>
      <img class="login-scene" src="./assets/station.svg" alt="">
    </div>
    <section class="login-side">
      <form class="auth-card" @submit.prevent="login">
        <h2>统一登录</h2>
        <p>登录后自动进入车主、企业或平台工作台</p>
        <label for="operator-name">账号</label>
        <el-input id="operator-name" v-model.trim="username" placeholder="请输入登录账号" size="large" autocomplete="username" maxlength="64" required />
        <label for="operator-password">密码</label>
        <el-input id="operator-password" v-model="password" type="password" placeholder="请输入密码" size="large" show-password autocomplete="current-password" maxlength="128" required />
        <p v-if="loginError" role="alert" class="auth-error">{{loginError}}</p>
        <el-button native-type="submit" type="primary" :loading="loggingIn">登录工作台</el-button>
        <div class="login-status">
          <span :title="schema">{{workspaceName}}</span>
          <button v-if="connected===false" type="button" class="text-link" @click="health">连接失败，重新连接</button>
          <span v-else>{{connected?'服务已连接':'正在连接'}}</span>
        </div>
      </form>
    </section>
  </main>
  <main v-else-if="portalPath">
    <el-alert v-if="logoutError" :title="logoutError" type="error" @close="logoutError=''"/>
    <Portal :key="operator.account_id" :role="operator.role" :username="operator.username" :csrf="csrf" @logout="logout"/>
  </main>
  <div v-else class="app-shell" @keydown.esc="mobileOpen=false">
    <el-drawer v-if="canApply" v-model="applications" title="业务申请与档案维护" size="min(860px,100%)" destroy-on-close>
      <ServiceApplications :role="operator.role" :csrf="csrf"/>
    </el-drawer>
    <el-drawer v-if="operator.role==='ADMIN'" v-model="services" title="客户账号与服务" size="min(940px,100%)" destroy-on-close>
      <Portal :role="operator.role" :username="operator.username" :csrf="csrf"/>
    </el-drawer>
    <div v-if="mobileOpen" class="sidebar-mask" @click="mobileOpen=false"></div>
    <aside class="sidebar" :class="{visible:mobileOpen}">
      <div class="brand-row">
        <router-link :to="visibleNavigation[0]?.path||'/overview'" class="brand" @click="mobileOpen=false">
          <img src="./assets/mark.svg" alt="">充衡
        </router-link>
        <button class="icon-button mobile-toggle" aria-label="收起导航" @click="mobileOpen=false"><el-icon><Close/></el-icon></button>
      </div>
      <nav aria-label="主导航">
        <section v-for="group in groups" :key="group" class="nav-group">
          <p>{{group}}</p>
          <router-link v-for="item in visibleNavigation.filter(n=>n.group===group)" :key="item.path" :to="item.path"
            class="nav-item" :class="{active:route.path===item.path}" @click="mobileOpen=false">
            <el-icon><component :is="icons[item.icon]"/></el-icon>{{item.label}}
          </router-link>
        </section>
      </nav>
    </aside>
    <div class="main-shell">
      <header class="topbar">
        <div class="breadcrumb">
          <button class="icon-button mobile-toggle" aria-label="展开导航" :aria-expanded="mobileOpen" @click="mobileOpen=!mobileOpen"><el-icon><Menu/></el-icon></button>
          <strong>充电运营管理平台</strong><span v-if="schema" :title="schema">{{workspaceName}}</span>
        </div>
        <div class="topbar-actions">
          <button class="icon-button" title="刷新运营数据" aria-label="刷新运营数据" @click="refresh"><el-icon :class="{'is-loading':refreshing}"><Refresh/></el-icon></button>
          <el-button v-if="canApply" text type="primary" @click="applications=true">业务办理</el-button>
          <el-button v-if="operator.role==='ADMIN'&&hasPath('/portal/home')" text type="primary" @click="services=true">客户服务</el-button>
          <el-popover trigger="click" placement="bottom-end" :width="270">
            <template #reference>
              <button type="button" class="role-help" aria-label="查看当前岗位权限">
                <span class="operator-label">{{operator.username}}</span>{{roleLabel(operator.role)}}<el-icon><ArrowDown/></el-icon>
              </button>
            </template>
            <div class="role-description"><strong>{{operator.username}}（{{roleLabel(operator.role)}}）</strong>
              <p>{{duties[operator.role]}}</p><small>可访问{{visibleNavigation.map(item=>item.label).join('、')}}</small>
            </div>
          </el-popover>
          <el-button aria-label="退出登录" text @click="logout">退出</el-button>
        </div>
      </header>
      <main class="page-content">
        <el-alert v-if="connected===false" title="数据服务连接失败，请检查服务后刷新" type="error" :closable="false"/>
        <el-alert v-if="logoutError" :title="logoutError" type="error" @close="logoutError=''"/>
        <router-view v-if="visibleNavigation.some(n=>n.path===route.path)" v-slot="{Component}"><component :is="Component" :key="route.path"/></router-view>
      </main>
      <footer class="page-footer"><span>{{schema||workspaceName}}</span><span>北京时间</span></footer>
    </div>
  </div>
</template>
