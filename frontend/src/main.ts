import { createApp } from "vue";
import App from "./App.vue";
import { initTheme } from "./composables/useTheme";
import router from "./router";
import "@fontsource-variable/geist/wght.css";
import "@fontsource-variable/doto/wght.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/pages.css";

initTheme();
createApp(App).use(router).mount("#app");
