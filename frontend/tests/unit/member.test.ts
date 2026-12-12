import { afterEach, describe, expect, it, vi } from "vitest";
import { mount } from "@vue/test-utils";
import { fetchMe, fetchPaid, MEMBERSHIP_ENABLED, requestCode } from "@/api/member";
import PaidSection from "@/components/PaidSection.vue";

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn(async () => new Response(status === 204 ? null : JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("会员接口客户端", () => {
  it("membership disabled without api：未设 VITE_MEMBERSHIP 时不渲染会员内容、不发请求", () => {
    expect(MEMBERSHIP_ENABLED).toBe(false);
    const fetchSpy = mockFetch(200, { items: [] });
    const wrapper = mount(PaidSection, { props: { slug: "kenya-pvoc-building-materials" } });
    expect(wrapper.find("[data-entry-section='paid']").exists()).toBe(false);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("付费内容：401 → 需要登录，403 → 需要开通，404 → 不存在", async () => {
    mockFetch(401, { code: "UNAUTHENTICATED", message: "请先登录" });
    expect(await fetchPaid("x")).toEqual({ status: "login" });
    mockFetch(403, { code: "MEMBERSHIP_REQUIRED", message: "开通会员后可阅读" });
    expect(await fetchPaid("x")).toEqual({ status: "member" });
    mockFetch(404, { code: "NOT_FOUND", message: "内容不存在" });
    expect(await fetchPaid("x")).toEqual({ status: "missing" });
  });

  it("未登录时 fetchMe 返回 null", async () => {
    mockFetch(401, { code: "UNAUTHENTICATED", message: "请先登录" });
    expect(await fetchMe()).toBeNull();
  });

  it("后端错误信息原样带给用户", async () => {
    mockFetch(429, { code: "TOO_MANY_REQUESTS", message: "发送太频繁，请 1 分钟后再试" });
    await expect(requestCode("a@qq.com")).rejects.toThrow("发送太频繁");
  });

  it("写请求带 JSON 头并发到同源 /api", async () => {
    const fn = mockFetch(200, { ok: true });
    await requestCode("a@qq.com");
    const [url, init] = fn.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/auth/request-code");
    expect(new Headers(init.headers).get("content-type")).toBe("application/json");
    expect(init.credentials).toBe("same-origin");
  });
});
