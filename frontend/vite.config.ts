import { fileURLToPath, URL } from "node:url";
import vue from "@vitejs/plugin-vue";
import { copyFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

// GitHub Pages 部署在子路径（/<仓库名>/）下，由 VITE_BASE 指定；本地默认 "/"。
const base = process.env.VITE_BASE || "/";

// GitHub Pages 没有服务端路由：把 index.html 复制成 404.html，
// 直接访问 /e/xxx/ 这类深链接时由前端路由接管；.nojekyll 关闭 Jekyll 处理。
function githubPagesFallback(): Plugin {
  let outDir = "dist";
  return {
    name: "github-pages-fallback",
    apply: "build",
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir);
    },
    closeBundle() {
      copyFileSync(resolve(outDir, "index.html"), resolve(outDir, "404.html"));
      writeFileSync(resolve(outDir, ".nojekyll"), "");
    },
  };
}

// 数据来自构建时导出的 public/data/*.json。开发代理：/api/v1（决策助手）→ 本地 FastAPI 8000；
// 其余 /api（会员后端）→ 本地 Worker（cd worker && npm run dev，默认 8787）。
export default defineConfig({
  base,
  plugins: [vue(), githubPagesFallback()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api/v1": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
      "/api": {
        target: process.env.VITE_API_PROXY ?? "http://127.0.0.1:8787",
        changeOrigin: false,
      },
    },
  },
  // 预览服务（也用于 Playwright 回归）指向独立端口的后端，不碰开发库。
  preview: {
    host: "127.0.0.1",
    port: Number(process.env.E2E_WEB_PORT ?? 4173),
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8001}`,
        changeOrigin: false,
      },
    },
  },
});
