import { Hono } from "hono";
import { afdianSign } from "./afdian";
import { isDev, type AppEnv } from "./env";

// 仅开发/测试环境：模拟爱发电 query-order。生产环境一律 404。
// 订单号以 "ok-" 开头视为成功订单，remark 取订单号里 "~" 之后的部分。
export const devFakes = new Hono<AppEnv>();

devFakes.use("*", async (c, next) => {
  if (!isDev(c.env)) return c.json({ code: "NOT_FOUND", message: "接口不存在" }, 404);
  await next();
});

devFakes.post("/afdian/query-order", async (c) => {
  const body = (await c.req.json()) as { params: string };
  const { out_trade_no: id } = JSON.parse(body.params) as { out_trade_no: string };
  if (!id.startsWith("ok-")) return c.json({ ec: 200, em: "", data: { list: [] } });
  const remark = id.includes("~") ? id.slice(id.indexOf("~") + 1) : "";
  return c.json({ ec: 200, em: "", data: { list: [{ out_trade_no: id, plan_id: "p1", month: 1, total_amount: "39.00", remark, status: 2 }] } });
});

/** 官方文档的签名示例，用来核对签名算法。 */
devFakes.get("/afdian/sign-vector", async (c) => c.json({ sign: await afdianSign("123", "abc", '{"a":333}', 1624339905) }));
