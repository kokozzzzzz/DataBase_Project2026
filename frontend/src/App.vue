<script setup lang="ts">
import {computed,onMounted,ref,watch} from 'vue'
import {useRoute} from 'vue-router'
import {DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell,Refresh,ArrowRight,Menu,Close,Connection} from '@element-plus/icons-vue'
import {navigation} from './router'
import {get} from './api'
const icons:Record<string,any>={DataAnalysis,OfficeBuilding,Tickets,FirstAidKit,Box,User,Wallet,Calendar,Bell}
const route=useRoute();const mobileOpen=ref(false);const connected=ref<boolean|null>(null);const refreshing=ref(false)
const active=computed(()=>navigation.find(n=>n.path===route.path)||navigation[0])
const groups=[...new Set(navigation.map(n=>n.group))]
async function health(){try{await get('/health');connected.value=true}catch{connected.value=false}}
async function refresh(){refreshing.value=true;await health();window.dispatchEvent(new Event('console:refresh'));setTimeout(()=>refreshing.value=false,650)}
watch(()=>route.path,()=>mobileOpen.value=false)
onMounted(health)
</script>
<template>
  <div class="app-shell">
    <div v-if="mobileOpen" class="sidebar-mask" @click="mobileOpen=false"></div>
    <aside class="sidebar" :class="{visible:mobileOpen}">
      <router-link to="/overview" class="brand"><span class="brand-symbol"><svg viewBox="0 0 32 32" fill="none"><path d="M18.5 3 7 18h9l-2.5 11L26 13h-9l1.5-10Z" fill="currentColor"/></svg></span><span><b>充衡</b><small>CHARGEFLOW</small></span></router-link>
      <div class="workspace-label"><span class="workspace-dot"></span> 充电运营工作台 <span class="workspace-tag">运营端</span></div>
      <nav aria-label="主导航">
        <section v-for="group in groups" :key="group" class="nav-group"><p>{{group}}</p>
          <router-link v-for="item in navigation.filter(n=>n.group===group)" :key="item.path" :to="item.path" class="nav-item" :class="{active:route.path===item.path}"><el-icon><component :is="icons[item.icon]"/></el-icon><span>{{item.label}}</span><span v-if="route.path===item.path" class="nav-indicator"></span></router-link>
        </section>
      </nav>
      <div class="sidebar-bottom"><div class="sidebar-bottom-icon"><el-icon><Connection/></el-icon></div><div><b>让每一度电，有迹可循</b><span>设施 · 交易 · 运维 · 结算</span></div></div>
    </aside>
    <div class="main-shell">
      <header class="topbar"><div class="breadcrumb"><button class="icon-button mobile-toggle" aria-label="展开导航" @click="mobileOpen=!mobileOpen"><el-icon><Menu/></el-icon></button><span>运营管理</span><el-icon><ArrowRight/></el-icon><strong>{{active.label}}</strong></div>
        <div class="topbar-actions"><span class="connection-state" :class="connected===false?'offline':''"><i></i>{{connected===true?'数据服务已连接':connected===false?'数据服务未连接':'正在连接'}}</span><button class="icon-button" aria-label="刷新运营数据" @click="refresh"><el-icon :class="{'is-loading':refreshing}"><Refresh/></el-icon></button><div class="operator-avatar">运</div><span class="operator-label">运营工作台</span></div>
      </header>
      <main class="page-content"><router-view v-slot="{Component}"><component :is="Component" :key="route.path"/></router-view></main>
      <footer class="page-footer"><span>充衡 ChargeFlow</span><span>课程测试环境 · 业务数据只读展示</span></footer>
    </div>
  </div>
</template>
