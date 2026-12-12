import { Hono } from "hono";
import { admin } from "./admin";
import { afdian } from "./afdian";
import { auth, meHandler } from "./auth";
import { isDev, type AppEnv } from "./env";
import { paid } from "./paid";
import { requireSameOrigin } from "./security";
import { devFakes } from "./dev-fakes";

const app = new Hono<AppEnv>();

app.use("/api/*", async (c, next) => {
  await next();
  c.header("x-content-type-options", "nosniff");
  if (!c.res.headers.has("cache-control")) c.header("cache-control", "no-store");
});

app.get("/api/health", (c) => c.json({ ok: true }));
// 爱发电回调来自第三方，不做同源检查（靠开放接口复核订单）
app.route("/api/afdian", afdian);
app.route("/api/__test", devFakes);
app.use("/api/*", requireSameOrigin);
app.route("/api/auth", auth);
app.get("/api/me", meHandler);
app.route("/api", paid);
app.route("/api/admin", admin);

app.notFound((c) => {
  if (new URL(c.req.url).pathname.startsWith("/api/")) {
    return c.json({ code: "NOT_FOUND", message: "接口不存在" }, 404);
  }
  return c.env.ASSETS.fetch(c.req.raw);
});

app.onError((error, c) => {
  console.error(error);
  return c.json({ code: "SERVER_ERROR", message: isDev(c.env) ? String(error) : "服务器出错了，请稍后再试" }, 500);
});

export default app;
