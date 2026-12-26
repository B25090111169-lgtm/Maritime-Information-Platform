import { describe, expect, test } from "vitest";
import { admin, api, login, uniqueEmail } from "./helpers";

function push(outTradeNo: string, remark = "") {
  return api("/api/afdian/webhook", {
    body: { ec: 200, em: "ok", data: { type: "order", order: { out_trade_no: outTradeNo, remark, status: 2, month: 1 } } },
    headers: { origin: "https://afdian.com" },
  });
}

async function me(cookie: string) {
  return (await (await api("/api/me", { cookie })).json()) as { membership: { active: boolean; expiresAt: string | null } };
}

describe("afdian webhook", () => {
  test("order with email in remark grants membership", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    const r = await push(`ok-${Date.now()}~登录邮箱：${email}`);
    expect(await r.json()).toEqual({ ec: 200, em: "" });
    expect((await me(cookie)).membership.active).toBe(true);
  });

  test("duplicate order is idempotent", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    const id = `ok-dup${Date.now()}~${email}`;
    await push(id);
    const first = (await me(cookie)).membership.expiresAt;
    await push(id);
    expect((await me(cookie)).membership.expiresAt).toBe(first);
  });

  test("order without email is stored only", async () => {
    const id = `ok-noemail${Date.now()}`;
    await push(id);
    const orders = (await (await admin("/orders")).json()) as { orders: { outTradeNo: string; applied: number }[] };
    const row = orders.orders.find((o) => o.outTradeNo === id);
    expect(row?.applied).toBe(0);
  });

  test("order not confirmed by api is ignored", async () => {
    const email = uniqueEmail();
    const cookie = await login(email);
    await push(`fake-${Date.now()}`, email);
    expect((await me(cookie)).membership.active).toBe(false);
  });

  test("sign matches known vector", async () => {
    const r = (await (await api("/api/__test/afdian/sign-vector")).json()) as { sign: string };
    expect(r.sign).toBe("a4acc28b81598b7e5d84ebdc3e91710c");
  });

  test("test fakes are dev only route but webhook rejects garbage gracefully", async () => {
    const r = await api("/api/afdian/webhook", { body: { nonsense: true }, headers: { origin: "https://afdian.com" } });
    expect(await r.json()).toEqual({ ec: 200, em: "" });
  });
});
