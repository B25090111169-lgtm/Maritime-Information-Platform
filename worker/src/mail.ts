import { isDev, type Env } from "./env";

export class MailError extends Error {}

/** 发送登录验证码。生产环境走 Resend；开发环境未配置时只打印到日志。 */
export async function sendLoginCode(env: Env, email: string, code: string): Promise<void> {
  if (!env.RESEND_API_KEY) {
    if (isDev(env)) {
      console.log(`[dev] 登录验证码 ${email}: ${code}`);
      return;
    }
    throw new MailError("发信服务未配置");
  }
  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: env.MAIL_FROM ?? "出海指南 <noreply@example.com>",
      to: [email],
      subject: `登录验证码：${code}`,
      text: `你的登录验证码是 ${code}，10 分钟内有效。\n\n如果不是你本人操作，请忽略这封邮件。`,
      html: `<p>你的登录验证码是</p><p style="font-size:28px;font-weight:700;letter-spacing:4px">${code}</p><p>10 分钟内有效。如果不是你本人操作，请忽略这封邮件。</p>`,
    }),
  });
  if (!response.ok) {
    console.error("发信失败", response.status);
    throw new MailError("验证码发送失败");
  }
}
