<script setup lang="ts">
import {computed,onMounted,onUnmounted,ref,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell,Refresh,ArrowRight,Menu,Close,Connection} from '@element-plus/icons-vue'
import {navigation} from './router'
import {get,post} from './api'
import Portal from './pages/Portal.vue'
import {roleLabel} from './status'
import ServiceApplications from './components/ServiceApplications.vue'
const services=ref(false),applications=ref(false)
type Operator={username:string;role:string;permissions:string[]}
const operator=ref<Operator|null>(null);const checking=ref(true);const username=ref('');const password=ref('');const loginError=ref('');const loggingIn=ref(false);const csrf=ref('')
const router=useRouter()
const permission:Record<string,string>={'/overview':'overview','/stations':'stations','/orders':'orders','/operations':'alarms','/inventory':'inventory','/members':'members','/settlements':'settlements','/reservations':'reservations','/notices':'notices'}
const visibleNavigation=computed(()=>navigation.filter(n=>operator.value?.permissions.includes(permission[n.path])))
function landing(){
  const role=operator.value?.role
  if(role==='OWNER'||role==='ENTERPRISE'){
    const path=role==='OWNER'?'/owner':'/enterprise'
    if(route.path!==path)router.replace(path)
    return
  }
  if(!visibleNavigation.value.some(n=>n.path===route.path))router.replace(visibleNavigation.value[0]?.path||'/overview')
}
async function restore(){try{const data=await get<{user:Operator;csrf_token:string}>('/auth/me');operator.value=data.user;csrf.value=data.csrf_token;landing()}catch(error){if(!(error instanceof Error)||!error.message.includes('登录'))loginError.value=error instanceof Error?error.message:'连接失败'}finally{checking.value=false}}
async function login(){loggingIn.value=true;loginError.value='';try{const data=await post<{user:Operator;csrf_token:string}>('/auth/login',{username:username.value,password:password.value});operator.value=data.user;csrf.value=data.csrf_token;password.value='';landing();await health()}catch(error){loginError.value=error instanceof Error?error.message:'登录失败'}finally{loggingIn.value=false}}
async function logout(){applications.value=false;services.value=false;try{await post('/auth/logout',{},csrf.value);operator.value=null;csrf.value=''}catch(error){loginError.value=error instanceof Error?error.message:'退出失败'}}
function expired(){applications.value=false;services.value=false;operator.value=null;csrf.value='';password.value=''}
onMounted(()=>window.addEventListener('console:unauthorized',expired));onUnmounted(()=>window.removeEventListener('console:unauthorized',expired))
const icons:Record<string,any>={DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell}
const route=useRoute();const mobileOpen=ref(false);const connected=ref<boolean|null>(null);const refreshing=ref(false)
const active=computed(()=>navigation.find(n=>n.path===route.path)||navigation[0])
const groups=computed(()=>[...new Set(visibleNavigation.value.map(n=>n.group))])
async function health(){try{await get('/health');connected.value=true}catch{connected.value=false}}
async function refresh(){refreshing.value=true;await health();window.dispatchEvent(new Event('console:refresh'));setTimeout(()=>refreshing.value=false,650)}
watch(()=>route.path,()=>{mobileOpen.value=false;if(operator.value)landing()})
onMounted(async()=>{await restore();await health()})
</script>
<template>
  <main v-if="checking" class="auth-screen">正在检查登录状态…</main>
  <main v-else-if="!operator" class="auth-screen"><form class="auth-card" @submit.prevent="login">
    <h1>充衡 · 统一登录</h1><p>登录后自动进入账号对应的工作台</p>
    <label for="operator-name">账号</label><el-input id="operator-name" v-model="username" autocomplete="username" maxlength="64" required />
    <label for="operator-password">密码</label><el-input id="operator-password" v-model="password" type="password" show-password autocomplete="current-password" maxlength="128" required />
    <p v-if="loginError" role="alert" class="auth-error">{{loginError}}</p>
    <el-button native-type="submit" type="primary" :loading="loggingIn" style="width:100%;margin-top:24px">登录工作台</el-button>
    <small>车主服务 · 企业车队 · 平台运营</small>
  </form></main>
  <Portal v-else-if="['OWNER','ENTERPRISE'].includes(operator.role)" :role="operator.role" :username="operator.username" :csrf="csrf" @logout="logout"/>
  <div v-else class="app-shell">
    <el-drawer v-if="['ADMIN','FINANCE','MAINTENANCE','STATION','MEMBERSHIP'].includes(operator.role)" v-model="applications" title="业务申请与档案维护" size="min(760px,100%)" destroy-on-close>
      <ServiceApplications :role="operator.role" :csrf="csrf"/>
    </el-drawer>
    <el-drawer v-if="operator.role==='ADMIN'" v-model="services" title="客户账号与服务" size="min(940px,100%)" destroy-on-close>
      <Portal :role="operator.role" :username="operator.username" :csrf="csrf"/>
    </el-drawer>
    <div v-if="mobileOpen" class="sidebar-mask" @click="mobileOpen=false"></div>
    <aside class="sidebar" :class="{visible:mobileOpen}">
      <router-link to="/overview" class="brand"><span class="brand-symbol"><svg viewBox="0 0 32 32" fill="none"><path d="M18.5 3 7 18h9l-2.5 11L26 13h-9l1.5-10Z" fill="currentColor"/></svg></span><span><b>充衡</b><small>CHARGEFLOW</small></span></router-link>
      <div class="workspace-label"><span class="workspace-dot"></span> 充电运营工作台 <span class="workspace-tag">运营端</span></div>
      <nav aria-label="主导航">
        <section v-for="group in groups" :key="group" class="nav-group"><p>{{group}}</p>
          <router-link v-for="item in visibleNavigation.filter(n=>n.group===group)" :key="item.path" :to="item.path" class="nav-item" :class="{active:route.path===item.path}"><el-icon><component :is="icons[item.icon]"/></el-icon><span>{{item.label}}</span><span v-if="route.path===item.path" class="nav-indicator"></span></router-link>
        </section>
      </nav>
      <div class="sidebar-bottom"><div class="sidebar-bottom-icon"><el-icon><Connection/></el-icon></div><div><b>让每一度电，有迹可循</b><span>设施 · 交易 · 运维 · 结算</span></div></div>
    </aside>
    <div class="main-shell">
      <header class="topbar"><div class="breadcrumb"><button class="icon-button mobile-toggle" aria-label="展开导航" @click="mobileOpen=!mobileOpen"><el-icon><Menu/></el-icon></button><span>运营管理</span><el-icon><ArrowRight/></el-icon><strong>{{active.label}}</strong></div>
        <div class="topbar-actions"><span class="connection-state" :class="connected===false?'offline':''"><i></i>{{connected===true?'数据服务已连接':connected===false?'数据服务未连接':'正在连接'}}</span><button class="icon-button" aria-label="刷新运营数据" @click="refresh"><el-icon :class="{'is-loading':refreshing}"><Refresh/></el-icon></button><el-button v-if="['ADMIN','FINANCE','MAINTENANCE','STATION','MEMBERSHIP'].includes(operator.role)" @click="applications=true">业务办理</el-button><el-button v-if="operator.role==='ADMIN'" @click="services=true">客户服务</el-button><div class="operator-avatar">运</div><span class="operator-label">{{operator.username}}</span><el-tag effect="plain" :title="operator.username">{{roleLabel(operator.role)}}</el-tag><el-button aria-label="退出登录" text @click="logout">退出</el-button></div>
      </header>
      <main class="page-content"><router-view v-slot="{Component}"><component :is="Component" :key="route.path"/></router-view></main>
      <footer class="page-footer"><span>充衡 ChargeFlow</span><span>课程测试环境 · 操作受角色权限控制</span></footer>
    </div>
  </div>
</template>

<style scoped>
.auth-screen{min-height:100vh;display:grid;place-items:center;background:linear-gradient(135deg,#edf7f3,#f4f6fb);padding:24px}.auth-card{width:min(420px,100%);background:white;border:1px solid #e0e8e5;border-radius:20px;padding:40px;box-shadow:0 20px 60px #153c2c12}.auth-card h1{font-size:26px;color:#163e33;margin:0 0 12px}.auth-card p{color:#657970;margin-bottom:28px}.auth-card label{display:block;margin:20px 0 8px;color:#314d41}.auth-card small{display:block;text-align:center;color:#7b8d84;margin-top:24px}.auth-card .auth-error{color:#b22b36;margin:16px 0 0}
</style>
