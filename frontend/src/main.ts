import { createApp } from "vue";
import App from "./App.vue";
import router from "./router";
import "@fontsource-variable/geist/wght.css";
// 展示标题：Anton 压窄粗体（西文与数字）；中文标题用思源黑体 800/900，按 unicode-range 分片只下载用到的字
import "@fontsource/anton/400.css";
import "@fontsource/noto-sans-sc/800.css";
import "@fontsource/noto-sans-sc/900.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/pages.css";
import "./styles/effects.css";
import "./styles/tools.css";
import "./styles/assistant.css";
import "./styles/lime.css";

createApp(App).use(router).mount("#app");
