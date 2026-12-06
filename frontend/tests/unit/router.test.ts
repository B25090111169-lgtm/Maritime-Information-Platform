import { describe, expect, it } from "vitest";
import { normalizeTrailingSlash, router } from "@/router";

describe("路由与旧地址兼容", () => {
  it("国别与路径总览页和具体国别、路径页分属不同路由", () => {
    expect(router.resolve("/country/").name).toBe("countries");
    expect(router.resolve("/country/NG/").name).toBe("country");
    expect(router.resolve("/p/").name).toBe("paths");
    expect(router.resolve("/p/kenya-building-materials-clearance/").name).toBe("path");
  });

  it("带尾斜杠与不带尾斜杠都能解析到同一页面", () => {
    for (const [withSlash, withoutSlash] of [
      ["/c/product-certification/", "/c/product-certification"],
      ["/e/kenya-customs-clearance/", "/e/kenya-customs-clearance"],
      ["/country/", "/country"],
      ["/country/NG/", "/country/NG"],
      ["/p/", "/p"],
      ["/p/kenya-building-materials-clearance/", "/p/kenya-building-materials-clearance"],
      ["/providers/", "/providers"],
      ["/search/", "/search"],
      ["/sources/", "/sources"],
      ["/changelog/", "/changelog"],
      ["/updates/", "/updates"],
      ["/about/", "/about"],
      ["/submit/", "/submit"],
      ["/check/", "/check"],
      ["/tools/fx/", "/tools/fx"],
      ["/login/", "/login"],
      ["/account/", "/account"],
      ["/admin/", "/admin"],
    ]) {
      const slashed = router.resolve(withSlash);
      const bare = router.resolve(withoutSlash);
      expect(slashed.name, withSlash).not.toBe("not-found");
      // 两种写法都能路由到同一页面；站内链接统一生成带尾斜杠的旧格式。
      expect(bare.name, withoutSlash).toBe(slashed.name);
      expect(normalizeTrailingSlash(bare as never)).toBe(withSlash);
      expect(normalizeTrailingSlash(slashed as never)).toBeNull();
    }
  });

  it("规范化无尾斜杠地址时保留 query 与 hash", () => {
    const bare = router.resolve({
      path: "/c/product-certification",
      query: { country: "KE" },
      hash: "#results",
    });
    expect(normalizeTrailingSlash(bare as never)).toBe(
      "/c/product-certification/?country=KE#results",
    );
  });

  it("生成站内链接时使用带尾斜杠的旧格式", () => {
    const resolved = router.resolve({
      path: "/c/product-certification/",
      query: { country: "KE", updated: "30" },
      hash: "#results",
    });
    expect(resolved.fullPath).toBe("/c/product-certification/?country=KE&updated=30#results");
  });

  it("首页不带尾斜杠", () => {
    expect(router.resolve("/").name).toBe("home");
  });

  it("未知路径走站内 404", () => {
    expect(router.resolve("/no/such/page/").name).toBe("not-found");
  });
});
