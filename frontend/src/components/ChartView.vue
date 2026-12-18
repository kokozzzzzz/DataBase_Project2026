<script setup lang="ts">
import {onMounted,onBeforeUnmount,ref,watch,nextTick} from 'vue'
import {init,use,type EChartsType} from 'echarts/core'
import {LineChart,PieChart,BarChart} from 'echarts/charts'
import {GridComponent,TooltipComponent,LegendComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'
use([LineChart,PieChart,BarChart,GridComponent,TooltipComponent,LegendComponent,CanvasRenderer])
const props=defineProps<{options:Record<string,any>;height?:string}>()
const root=ref<HTMLElement>();let chart:EChartsType|undefined;let observer:ResizeObserver|undefined
onMounted(()=>{if(root.value){chart=init(root.value);chart.setOption(props.options);observer=new ResizeObserver(()=>chart?.resize());observer.observe(root.value)}})
watch(()=>props.options,async value=>{await nextTick();chart?.setOption(value,true)},{deep:true})
onBeforeUnmount(()=>{observer?.disconnect();chart?.dispose()})
</script>
<template><div ref="root" :style="{height:height||'280px',width:'100%'}" role="img" aria-label="运营数据统计图"></div></template>
