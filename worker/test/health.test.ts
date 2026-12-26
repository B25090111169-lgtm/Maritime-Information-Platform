import { expect, test } from "vitest";
import { api } from "./helpers";

test("health ok", async () => {
  const r = await api("/api/health");
  expect(r.status).toBe(200);
  expect(await r.json()).toEqual({ ok: true });
});

test("unknown api is json 404", async () => {
  const r = await api("/api/nope");
  expect(r.status).toBe(404);
  expect(((await r.json()) as { code: string }).code).toBe("NOT_FOUND");
});
