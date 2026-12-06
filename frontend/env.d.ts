/// <reference types="vite/client" />

declare module "*.vue" {
  import type { DefineComponent } from "vue";

  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>;
  export default component;
}

interface ImportMetaEnv {
  /** 决策助手后端地址（Render），如 https://abm-assistant.onrender.com；留空则线上不可用 */
  readonly VITE_ASSISTANT_API_BASE?: string;
  readonly VITE_GITHUB_REPO?: string;
}
