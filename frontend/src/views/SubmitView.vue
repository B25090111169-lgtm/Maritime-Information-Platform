<script setup lang="ts">
// 投稿页（静态站版本）：GitHub Pages 没有后端，表单校验后打开预填好的
// GitHub Issue 页面，由投稿人在 GitHub 上确认提交；维护者在 Issue 里人工处理。
// Issue 是公开的，所以不再收集联系方式。“复制草稿”保留为不用 GitHub 时的兜底。
import { computed, nextTick, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AppIcon from "@/components/AppIcon.vue";
import { isSafeHttpsUrl } from "@/composables/markdown";
import { issueUrl } from "@/composables/issue";

const route = useRoute();

interface SubmitForm {
  type: "correction" | "entry";
  entry_slug: string;
  description: string;
  suggestion: string;
  source_url: string;
}

const form = ref<SubmitForm>({
  type: "correction",
  entry_slug: "",
  description: "",
  suggestion: "",
  source_url: "",
});

const fieldErrors = ref<Record<string, string>>({});
const statusMessage = ref("");
const opened = ref(false);
const openedUrl = ref("");
const draft = ref("");
const draftCopied = ref(false);

const descriptionRef = ref<HTMLTextAreaElement | null>(null);
const entryRef = ref<HTMLInputElement | null>(null);
const sourceRef = ref<HTMLInputElement | null>(null);

// 预先读取公开条目列表，提交时同步校验 slug，保证 window.open 不被拦截。
const publicSlugs = ref<Set<string> | null>(null);

onMounted(() => {
  api
    .entries({ page_size: 1000 })
    .then((data) => {
      publicSlugs.value = new Set(data.items.map((item) => item.slug));
    })
    .catch(() => {
      publicSlugs.value = null; // 读取失败时不阻塞提交，由维护者人工核对
    });
  const type = route.query.type === "entry" ? "entry" : "correction";
  form.value.type = type;
  form.value.entry_slug = (route.query.entry as string) ?? "";
});

const submitDisabled = computed(() => !form.value.description.trim());

function focusField(field: string): void {
  void nextTick(() => {
    if (field === "description") descriptionRef.value?.focus();
    else if (field === "entry_slug") entryRef.value?.focus();
    else if (field === "source_url") sourceRef.value?.focus();
  });
}

function validateLocally(): boolean {
  const errors: Record<string, string> = {};
  if (!form.value.description.trim()) errors.description = "请填写问题或内容说明";
  else if (form.value.description.trim().length > 4000) errors.description = "说明不得超过 4000 字";
  if (form.value.suggestion.trim().length > 4000) errors.suggestion = "建议不得超过 4000 字";
  if (form.value.type === "correction" && !form.value.entry_slug.trim()) {
    errors.entry_slug = "纠错必须填写已公开条目的 slug";
  } else if (
    form.value.entry_slug.trim() &&
    publicSlugs.value &&
    !publicSlugs.value.has(form.value.entry_slug.trim())
  ) {
    errors.entry_slug = "该条目不存在或未公开，请核对 slug";
  }
  const url = form.value.source_url.trim();
  if (url && !isSafeHttpsUrl(url)) errors.source_url = "来源链接必须使用 HTTPS，且不得内嵌账号密码";
  fieldErrors.value = errors;
  const first = Object.keys(errors)[0];
  if (first) focusField(first);
  return Object.keys(errors).length === 0;
}

function buildTitle(): string {
  const entry = form.value.entry_slug.trim();
  const head = form.value.description.trim().split("\n")[0]!.slice(0, 40);
  return form.value.type === "correction" ? `[纠错] ${entry}：${head}` : `[新条目] ${head}`;
}

function buildDraft(): string {
  const entry = form.value.entry_slug.trim() || "（未填写）";
  return [
    `**类型**：${form.value.type === "correction" ? "纠错" : "新条目建议"}`,
    `**关联条目**：${entry}`,
    "",
    "### 问题或内容说明",
    form.value.description.trim(),
    "",
    "### 修改建议",
    form.value.suggestion.trim() || "（未填写）",
    "",
    `**来源链接**：${form.value.source_url.trim() || "（未填写）"}`,
  ].join("\n");
}

async function copyDraft(): Promise<void> {
  draft.value = buildDraft();
  draftCopied.value = false;
  try {
    await navigator.clipboard.writeText(draft.value);
    draftCopied.value = true;
    statusMessage.value = "草稿已复制到剪贴板——尚未提交。";
  } catch {
    statusMessage.value = "无法访问剪贴板，草稿显示在下方——尚未提交。";
  }
}

function submit(event: Event): void {
  event.preventDefault();
  statusMessage.value = "";
  if (!validateLocally()) return;
  const url = issueUrl({
    title: buildTitle(),
    body: buildDraft(),
    labels: [form.value.type === "correction" ? "纠错" : "新条目"],
  });
  openedUrl.value = url;
  opened.value = true;
  window.open(url, "_blank", "noopener");
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        公开参与
      </p>
      <h1>提交纠错或新条目</h1>
      <p>
        填写后点击“去 GitHub 提交”，会在新窗口打开预填好的 GitHub Issue，
        你确认后提交即可；维护者人工核对，不会自动发布或修改条目。
      </p>
    </header>

    <section
      class="submit-section"
      aria-label="投稿表单"
    >
      <p class="submit-explanation">
        提交需要 GitHub 账号，Issue 内容公开可见，请勿填写联系方式等个人信息。
        没有 GitHub 账号时，可以用“复制草稿”保存内容，再通过其他渠道发给维护者。
      </p>

      <div
        v-if="opened"
        class="submit-result--ok"
        data-submit-success
      >
        <p role="status">
          已在新窗口打开 GitHub Issue 页面，请在那里确认并点击 “Submit new issue”。
        </p>
        <p class="field-hint">
          没有弹出新窗口？
          <a
            :href="openedUrl"
            target="_blank"
            rel="noopener noreferrer"
            data-issue-link
          >点这里打开 GitHub Issue</a>。
          <button
            type="button"
            class="link-button"
            @click="opened = false"
          >
            返回修改
          </button>
        </p>
      </div>

      <form
        v-else
        class="submit-form"
        novalidate
        @submit="submit"
      >
        <div class="form-field">
          <label for="submit-type">提交类型</label>
          <select
            id="submit-type"
            v-model="form.type"
            name="type"
          >
            <option value="correction">
              纠错
            </option>
            <option value="entry">
              新条目
            </option>
          </select>
        </div>

        <div class="form-field">
          <label for="submit-entry">关联条目（slug）</label>
          <input
            id="submit-entry"
            ref="entryRef"
            v-model="form.entry_slug"
            name="entry_slug"
            type="text"
            :aria-invalid="Boolean(fieldErrors.entry_slug)"
            :aria-describedby="fieldErrors.entry_slug ? 'entry-error' : 'entry-hint'"
          >
          <p
            id="entry-hint"
            class="field-hint"
          >
            纠错必填，且必须是已公开条目；新条目建议可留空。
          </p>
          <p
            v-if="fieldErrors.entry_slug"
            id="entry-error"
            class="form-error"
          >
            {{ fieldErrors.entry_slug }}
          </p>
        </div>

        <div class="form-field">
          <label for="submit-description">问题或内容说明</label>
          <textarea
            id="submit-description"
            ref="descriptionRef"
            v-model="form.description"
            name="description"
            rows="5"
            required
            :aria-invalid="Boolean(fieldErrors.description)"
            :aria-describedby="fieldErrors.description ? 'description-error' : undefined"
          />
          <p
            v-if="fieldErrors.description"
            id="description-error"
            class="form-error"
          >
            {{ fieldErrors.description }}
          </p>
        </div>

        <div class="form-field">
          <label for="submit-suggestion">修改建议</label>
          <textarea
            id="submit-suggestion"
            v-model="form.suggestion"
            name="suggestion"
            rows="4"
            :aria-invalid="Boolean(fieldErrors.suggestion)"
          />
          <p
            v-if="fieldErrors.suggestion"
            class="form-error"
          >
            {{ fieldErrors.suggestion }}
          </p>
        </div>

        <div class="form-field">
          <label for="submit-source">来源链接</label>
          <input
            id="submit-source"
            ref="sourceRef"
            v-model="form.source_url"
            name="source_url"
            type="url"
            inputmode="url"
            :aria-invalid="Boolean(fieldErrors.source_url)"
            :aria-describedby="fieldErrors.source_url ? 'source-error' : 'source-hint'"
          >
          <p
            id="source-hint"
            class="field-hint"
          >
            只接受 HTTPS 链接；本站不会访问该链接，也不接收文件。
          </p>
          <p
            v-if="fieldErrors.source_url"
            id="source-error"
            class="form-error"
          >
            {{ fieldErrors.source_url }}
          </p>
        </div>

        <div class="async-state__actions">
          <button
            type="submit"
            :disabled="submitDisabled"
            data-submit-button
          >
            去 GitHub 提交
            <AppIcon
              name="external-link"
              :size="16"
            />
          </button>
          <button
            type="button"
            data-copy-draft
            @click="copyDraft"
          >
            复制草稿（不提交）
          </button>
        </div>
      </form>

      <div
        v-if="statusMessage && !opened"
        class="submit-result--pending"
        data-submit-status
      >
        <p role="status">
          {{ statusMessage }}
        </p>
        <div
          v-if="draft && !draftCopied"
          class="form-field"
        >
          <label for="manual-draft">手动复制草稿（尚未提交）</label>
          <textarea
            id="manual-draft"
            rows="12"
            readonly
            :value="draft"
          />
        </div>
      </div>
    </section>
  </main>
</template>
