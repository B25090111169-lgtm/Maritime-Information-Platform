// 启动真实的本地 Worker（wrangler dev + 本地 D1），测试通过 HTTP 访问。
import { spawn, execFileSync, type ChildProcess } from "node:child_process";
import { mkdirSync, rmSync } from "node:fs";
import { resolve } from "node:path";

export const PORT = 8788;
const root = resolve(import.meta.dirname, "..");
const persist = resolve(root, ".test-state");
let child: ChildProcess | undefined;

export async function setup() {
  rmSync(persist, { recursive: true, force: true });
  mkdirSync(resolve(root, "../frontend/dist"), { recursive: true });
  const wrangler = resolve(root, "node_modules/.bin/wrangler");
  execFileSync(wrangler, ["d1", "migrations", "apply", "DB", "--local", "--persist-to", persist], {
    cwd: root,
    stdio: "ignore",
    env: { ...process.env, CI: "1" },
  });
  const vars = {
    ENVIRONMENT: "development",
    ADMIN_KEY: "test-admin-key-0123456789abcdef",
    AFDIAN_USER_ID: "u-test",
    AFDIAN_TOKEN: "t-test",
    AFDIAN_API_BASE: `http://localhost:${PORT}/api/__test/afdian`,
  };
  const args = ["dev", "--port", String(PORT), "--persist-to", persist, "--show-interactive-dev-session=false"];
  for (const [k, v] of Object.entries(vars)) args.push("--var", `${k}:${v}`);
  child = spawn(wrangler, args, { cwd: root, stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, CI: "1" } });
  let log = "";
  child.stdout?.on("data", (d) => (log += d));
  child.stderr?.on("data", (d) => (log += d));
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    try {
      const r = await fetch(`http://localhost:${PORT}/api/health`);
      if (r.ok) return;
    } catch {
      /* not ready */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`wrangler dev 未能启动:\n${log}`);
}

export async function teardown() {
  child?.kill("SIGTERM");
}
