import { describe, expect, test } from "vitest";
import { admin, api, login, uniqueEmail } from "./helpers";

describe("admin", () => {
  test("wrong key 401", async () => {
    const r = await api("/api/admin/users", { headers: { authorization: "Bearer wrong-key-wrong-key-wrong-key" } });
    expect(r.status).toBe(401);
  });

  test("empty admin key never authorizes", async () => {
    expect((await api("/api/admin/users", { headers: { authorization: "Bearer " } })).status).toBe(401);
    expect((await api("/api/admin/users")).status).toBe(401);
  });

  test("grant then user sees active, and extends from current expiry", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    const r = await admin("/memberships", { body: { email, plan: "年度", days: 365 } });
    expect(r.status).toBe(200);
    const me = (await (await api("/api/me", { cookie })).json()) as { membership: { active: boolean; plan: string; expiresAt: string } };
    expect(me.membership.active).toBe(true);
    expect(me.membership.plan).toBe("年度");
    const first = Date.parse(me.membership.expiresAt);
    await admin("/memberships", { body: { email, plan: "年度", days: 10 } });
    const me2 = (await (await api("/api/me", { cookie })).json()) as { membership: { expiresAt: string } };
    expect(Date.parse(me2.membership.expiresAt) - first).toBe(10 * 24 * 3600 * 1000);
  });

  test("invalid days rejected", async () => {
    expect((await admin("/memberships", { body: { email: uniqueEmail(), days: 0 } })).status).toBe(400);
  });

  test("revoke membership", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    await admin("/memberships", { body: { email, days: 30 } });
    expect((await admin(`/memberships/${encodeURIComponent(email)}`, { method: "DELETE" })).status).toBe(204);
    const me = (await (await api("/api/me", { cookie })).json()) as { membership: { active: boolean } };
    expect(me.membership.active).toBe(false);
  });

  test("users search finds user", async () => {
    const email = uniqueEmail();
    await login(email);
    const r = (await (await admin(`/users?q=${encodeURIComponent(email)}`)).json()) as { users: { email: string }[] };
    expect(r.users.map((u) => u.email)).toContain(email);
  });

  test("bad slug rejected", async () => {
    expect((await admin("/paid/Bad Slug", { method: "PUT", body: { title: "x", bodyMd: "y" } })).status).toBe(400);
  });
});
