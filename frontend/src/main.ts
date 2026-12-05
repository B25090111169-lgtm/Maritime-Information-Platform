import { createApp } from "vue";
import App from "./App.vue";
import router from "./router";
import "@fontsource-variable/geist/wght.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/pages.css";
import "./styles/effects.css";
import "./styles/tools.css";

createApp(App).use(router).mount("#app");
