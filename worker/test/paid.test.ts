import { beforeAll, describe, expect, test } from "vitest";
import { admin, api, login, uniqueEmail } from "./helpers";

const SLUG = "kenya-pvoc-building-materials";

beforeAll(async () => {
  const r = await admin(`/paid/${SLUG}`, { method: "PUT", body: { title: "会员深度：清关费用测算", bodyMd: "## 费用\n\n秘密正文" } });
  expect(r.status).toBe(200);
});

describe("paid content", () => {
  test("anonymous gets 401", async () => {
    expect((await api(`/api/paid/${SLUG}`)).status).toBe(401);
  });

  test("non member gets 403", async () => {
    const cookie = await login(uniqueEmail());
    const r = await api(`/api/paid/${SLUG}`, { cookie });
    expect(r.status).toBe(403);
    expect(((await r.json()) as { code: string }).code).toBe("MEMBERSHIP_REQUIRED");
  });

  test("member gets content", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    await admin("/memberships", { body: { email, days: 30 } });
    const r = await api(`/api/paid/${SLUG}`, { cookie });
    expect(r.status).toBe(200);
    expect(((await r.json()) as { bodyMd: string }).bodyMd).toContain("秘密正文");
    expect(r.headers.get("cache-control")).toContain("no-store");
  });

  test("expired membership is rejected", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    await admin("/memberships", { body: { email, days: 1 } });
    const r = await api(`/api/paid/${SLUG}`, { cookie, now: Date.now() + 2 * 24 * 3600 * 1000 });
    expect(r.status).toBe(403);
  });

  test("missing slug is 404 for member", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    await admin("/memberships", { body: { email, days: 30 } });
    expect((await api("/api/paid/no-such-entry", { cookie })).status).toBe(404);
  });

  test("paid-index has no body", async () => {
    const r = await api("/api/paid-index");
    const text = await r.text();
    expect(text).toContain(SLUG);
    expect(text).not.toContain("秘密正文");
  });
});
