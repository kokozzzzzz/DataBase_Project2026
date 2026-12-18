import {defineConfig} from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  plugins:[vue()],
  server:{
    port:15173,strictPort:true,
    // 保留浏览器访问的 Host，后端用它核对同源 Origin。不要改写 Origin 或关闭校验。
    proxy:{'/api':{target:'http://127.0.0.1:18080',changeOrigin:false}},
  },
  build:{chunkSizeWarningLimit:900,rollupOptions:{output:{manualChunks:{vue:['vue','vue-router'],elements:['element-plus'],charts:['echarts']}}}}})
