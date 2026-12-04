import { describe, expect, it, vi } from "vitest";
import { nextTick, ref } from "vue";
import { ApiError } from "@/api/client";
import { useAsyncData } from "@/composables/useAsyncData";

async function flush(): Promise<void> {
  await nextTick();
  await Promise.resolve();
  await nextTick();
}

describe("useAsyncData", () => {
  it("成功后暴露数据与 success 状态", async () => {
    const { data, status } = useAsyncData(async () => ({ total: 6 }));
    expect(status.value).toBe("loading");
    await flush();
    expect(status.value).toBe("success");
    expect(data.value).toEqual({ total: 6 });
  });

  it("404 走 notfound，其它错误走 error", async () => {
    const notFound = useAsyncData(async () => {
      throw new ApiError(404, { code: "NOT_FOUND", message: "没有", fields: {} });
    });
    await flush();
    expect(notFound.status.value).toBe("notfound");

    const failed = useAsyncData(async () => {
      throw new ApiError(503, { code: "SERVICE_UNAVAILABLE", message: "不可用", fields: {} });
    });
    await flush();
    expect(failed.status.value).toBe("error");
    expect(failed.error.value?.code).toBe("SERVICE_UNAVAILABLE");
  });

  it("网络异常转成可重试的错误状态", async () => {
    const loader = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    const { status, error, reload } = useAsyncData(loader);
    await flush();
    expect(status.value).toBe("error");
    expect(error.value?.code).toBe("NETWORK_ERROR");
    reload();
    await flush();
    expect(loader).toHaveBeenCalledTimes(2);
  });

  it("筛选变化时取消旧请求并只采用最新响应", async () => {
    const key = ref(1);
    const seen: number[] = [];
    const { data } = useAsyncData(
      async (signal) => {
        const current = key.value;
        seen.push(current);
        await new Promise((resolve) => setTimeout(resolve, current === 1 ? 20 : 0));
        if (signal.aborted) throw new DOMException("aborted", "AbortError");
        return current;
      },
      { watch: () => key.value },
    );
    key.value = 2;
    await new Promise((resolve) => setTimeout(resolve, 40));
    expect(seen).toEqual([1, 2]);
    expect(data.value).toBe(2);
  });

  it("enabled 为 false 时不发起请求并保持 idle 状态", async () => {
    const query = ref("");
    const loader = vi.fn(async () => ({ items: [query.value] }));
    const { data, status } = useAsyncData(loader, {
      watch: () => query.value,
      enabled: () => Boolean(query.value),
    });
    await flush();
    expect(loader).not.toHaveBeenCalled();
    expect(status.value).toBe("idle");
    expect(data.value).toBeNull();

    query.value = "PVoC";
    await flush();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(status.value).toBe("success");
    expect(data.value).toEqual({ items: ["PVoC"] });

    query.value = "";
    await flush();
    expect(loader).toHaveBeenCalledTimes(1);
    expect(status.value).toBe("idle");
    expect(data.value).toBeNull();
  });
});
