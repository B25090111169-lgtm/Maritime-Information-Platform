import { describe, expect, test } from "vitest";
import { api, BASE, login, uniqueEmail } from "./helpers";

describe("email code login", () => {
  test("full login flow", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    expect(cookie.startsWith("sid=")).toBe(true);
    const me = await api("/api/me", { cookie });
    expect(me.status).toBe(200);
    expect(await me.json()).toEqual({ email, membership: { active: false, plan: null, expiresAt: null } });
  });

  test("session cookie flags", async () => {
    const email = uniqueEmail();
    const r1 = await api("/api/auth/request-code", { body: { email } });
    const { devCode } = (await r1.json()) as { devCode: string };
    const r2 = await api("/api/auth/verify", { body: { email, code: devCode } });
    const sc = r2.headers.get("set-cookie") ?? "";
    expect(sc).toMatch(/HttpOnly/i);
    expect(sc).toMatch(/Secure/i);
    expect(sc).toMatch(/SameSite=Lax/i);
  });

  test("normalizes email", async () => {
    const email = uniqueEmail();
    const cookie = await login(`  ${email.toUpperCase()} `);
    const me = (await (await api("/api/me", { cookie })).json()) as { email: string };
    expect(me.email).toBe(email);
  });

  test("invalid email is 400", async () => {
    const r = await api("/api/auth/request-code", { body: { email: "not-an-email" } });
    expect(r.status).toBe(400);
  });

  test("wrong code 5 times locks code", async () => {
    const email = uniqueEmail();
    const { devCode } = (await (await api("/api/auth/request-code", { body: { email } })).json()) as { devCode: string };
    const wrong = devCode === "000000" ? "111111" : "000000";
    for (let i = 0; i < 5; i++) {
      expect((await api("/api/auth/verify", { body: { email, code: wrong } })).status).toBe(400);
    }
    expect((await api("/api/auth/verify", { body: { email, code: devCode } })).status).toBe(400);
  });

  test("resend within 60s is 429", async () => {
    const email = uniqueEmail();
    expect((await api("/api/auth/request-code", { body: { email } })).status).toBe(200);
    expect((await api("/api/auth/request-code", { body: { email } })).status).toBe(429);
  });

  test("expired code rejected", async () => {
    const email = uniqueEmail();
    const t0 = Date.now();
    const { devCode } = (await (await api("/api/auth/request-code", { body: { email }, now: t0 })).json()) as {
      devCode: string;
    };
    const r = await api("/api/auth/verify", { body: { email, code: devCode }, now: t0 + 11 * 60 * 1000 });
    expect(r.status).toBe(400);
  });

  test("logout clears session", async () => {
    const cookie = await login(uniqueEmail());
    expect((await api("/api/auth/logout", { body: {}, cookie })).status).toBe(204);
    expect((await api("/api/me", { cookie })).status).toBe(401);
  });

  test("cross-origin POST is 403", async () => {
    const r = await api("/api/auth/request-code", { body: { email: uniqueEmail() }, headers: { origin: "https://evil.example" } });
    expect(r.status).toBe(403);
  });

  test("missing origin POST is 403", async () => {
    const r = await fetch(`${BASE}/api/auth/request-code`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ email: uniqueEmail() }),
    });
    expect(r.status).toBe(403);
  });
});
