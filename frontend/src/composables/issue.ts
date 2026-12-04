// 生成预填好的 GitHub “新建 Issue” 链接。仓库由构建环境变量 VITE_GITHUB_REPO
// 指定（GitHub Actions 里自动取当前仓库），本地默认指向项目仓库。

export const GITHUB_REPO: string =
  (import.meta.env.VITE_GITHUB_REPO as string | undefined) ||
  "B25090111169-lgtm/Maritime-Information-Platform";

// GitHub 对过长的 URL 会报错；正文超过此长度时截断并提示。
const MAX_BODY = 6000;

export function issueUrl(input: { title: string; body: string; labels?: string[] }): string {
  const body =
    input.body.length > MAX_BODY
      ? `${input.body.slice(0, MAX_BODY)}\n\n（内容过长已截断，请在此补充其余部分）`
      : input.body;
  const params = new URLSearchParams({ title: input.title, body });
  if (input.labels?.length) params.set("labels", input.labels.join(","));
  return `https://github.com/${GITHUB_REPO}/issues/new?${params.toString()}`;
}
