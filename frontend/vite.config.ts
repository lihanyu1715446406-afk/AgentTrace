import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发环境把 /api 前缀的请求代理到后端（localhost:8000）并去掉前缀，避免跨域。
// 生产环境由 nginx 做同样的反向代理（见 frontend/nginx.conf）。
// 只代理 /api 可以避免与 SPA 路由（/traces、/evaluation 等）冲突。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  build: {
    // 依赖分包：React 路由 / Ant Design / ECharts 拆成独立 chunk。
    // 只按模块路径归组，不把 echarts 入口写死，保证按需注册的 echarts/core 生效。
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return;
          if (/[\\/]node_modules[\\/](echarts|zrender|echarts-for-react)[\\/]/.test(id)) {
            return "echarts";
          }
          if (/[\\/]node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/.test(id)) {
            return "react";
          }
          if (/[\\/]node_modules[\\/](antd|@ant-design|rc-[^\\/]+|dayjs)[\\/]/.test(id)) {
            return "antd";
          }
        },
      },
    },
  },
});
