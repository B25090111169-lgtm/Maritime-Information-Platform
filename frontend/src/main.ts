import { createApp } from "vue";
import App from "./App.vue";
import router from "./router";
import "@fontsource-variable/geist/wght.css";
// 衬线标题字体：只加载 600 字重，按 unicode-range 分片，浏览器只下载页面用到的字
import "@fontsource/noto-serif-sc/600.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/pages.css";
import "./styles/effects.css";
import "./styles/tools.css";
import "./styles/member.css";
import "./styles/assistant.css";
import "./styles/poster.css";
import "./styles/motion.css";
import "./styles/risk.css";

createApp(App).use(router).mount("#app");
