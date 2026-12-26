// 登录状态：全站共享一份，页头、会员中心、付费内容都读这里。
import { readonly, ref } from "vue";
import { fetchMe, logout as apiLogout, MEMBERSHIP_ENABLED, type Me } from "@/api/member";

const user = ref<Me | null>(null);
const loaded = ref(false);
const loading = ref(false);
let pending: Promise<void> | null = null;

async function refresh(): Promise<void> {
  if (!MEMBERSHIP_ENABLED) {
    loaded.value = true;
    return;
  }
  if (pending) return pending;
  loading.value = true;
  pending = (async () => {
    try {
      user.value = await fetchMe();
    } catch {
      user.value = null;
    } finally {
      loaded.value = true;
      loading.value = false;
      pending = null;
    }
  })();
  return pending;
}

async function logout(): Promise<void> {
  try {
    await apiLogout();
  } finally {
    user.value = null;
  }
}

export function useSession() {
  if (!loaded.value && !pending) void refresh();
  return { user: readonly(user), loaded: readonly(loaded), loading: readonly(loading), refresh, logout };
}
