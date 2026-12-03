<script setup lang="ts">
import {computed} from 'vue'
import {statusLabels} from '../status'
const props=defineProps<{value:unknown}>()
const key=computed(()=>String(props.value??''))
const tone=computed(()=>['READY','SUCCESS','PAID','CONFIRMED','RESOLVED','PASS','PUBLISHED','AVAILABLE','NORMAL'].includes(key.value)?'green':['FAULT','CRITICAL','FAILED','REPAIR_REQUIRED'].includes(key.value)?'red':['OPEN','ACKNOWLEDGED','REVIEW','HIGH','ASSIGNED','REPAIRED','PENDING','OUTAGE'].includes(key.value)?'amber':['ACTIVE','OCCUPIED','BILLED','CHECKED_IN','GENERATED','ACCEPTED','ARRIVED','BOOKED','CALLED'].includes(key.value)?'blue':'gray')
</script>
<template><span class="status-badge" :class="tone"><i></i>{{statusLabels[key]||key||'—'}}</span></template>
