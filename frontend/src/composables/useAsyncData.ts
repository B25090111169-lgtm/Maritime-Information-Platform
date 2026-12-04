// 统一的请求状态机：加载 / 成功 / 空 / 失败可重试，并丢弃过期响应。

import { getCurrentScope, onScopeDispose, ref, shallowRef, watch, type Ref } from "vue";
import { ApiError } from "@/api/client";

export type AsyncStatus = "idle" | "loading" | "success" | "error" | "notfound";

export interface AsyncResult<T> {
  data: Ref<T | null>;
  status: Ref<AsyncStatus>;
  error: Ref<ApiError | null>;
  reload: () => void;
}

export function useAsyncData<T>(
  loader: (signal: AbortSignal) => Promise<T>,
  options: { watch?: () => unknown; immediate?: boolean; enabled?: () => boolean } = {},
): AsyncResult<T> {
  const data = shallowRef<T | null>(null);
  const status = ref<AsyncStatus>("idle");
  const error = ref<ApiError | null>(null);
  let controller: AbortController | null = null;
  let requestId = 0;

  async function run(): Promise<void> {
    controller?.abort();
    controller = null;
    if (options.enabled && !options.enabled()) {
      ++requestId;
      data.value = null;
      error.value = null;
      status.value = "idle";
      return;
    }
    controller = new AbortController();
    const current = ++requestId;
    status.value = "loading";
    error.value = null;
    try {
      const result = await loader(controller.signal);
      if (current !== requestId) return;
      data.value = result;
      status.value = "success";
    } catch (caught) {
      if (current !== requestId) return;
      if (caught instanceof DOMException && caught.name === "AbortError") return;
      if (caught instanceof ApiError) {
        error.value = caught;
        status.value = caught.isNotFound ? "notfound" : "error";
        return;
      }
      error.value = new ApiError(0, {
        code: "NETWORK_ERROR",
        message: "无法连接后端接口，请检查服务是否在运行。",
        fields: {},
      });
      status.value = "error";
    }
  }

  if (getCurrentScope()) {
    onScopeDispose(() => {
      controller?.abort();
    });
  }

  if (options.watch) {
    watch(options.watch, () => void run(), { immediate: options.immediate ?? true });
  } else if (options.immediate ?? true) {
    void run();
  }

  return { data, status, error, reload: () => void run() };
}
