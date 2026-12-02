import {onMounted,onUnmounted} from 'vue'
export function useRefresh(load:()=>unknown){onMounted(()=>window.addEventListener('console:refresh',load));onUnmounted(()=>window.removeEventListener('console:refresh',load))}
