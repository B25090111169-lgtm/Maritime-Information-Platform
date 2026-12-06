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
  /** "1" 时启用会员功能（部署在带后端的 Cloudflare Worker 上） */
  readonly VITE_MEMBERSHIP?: string;
  /** 爱发电会员页地址 */
  readonly VITE_AFDIAN_URL?: string;
}
