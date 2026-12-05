<script setup lang="ts">
// 更新日志：日期倒序，含类型、变更前后、起草方式与条目链接；草稿变更不可见。
// 署名不再写具体 AI 产品名，改为流程说明（AI 起草，维护者对照原文核验）；人工起草的记录照常显示维护者。
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import PaginationBar from "@/components/PaginationBar.vue";
import { CHANGE_TYPE_LABELS, FIRST_PUBLISH } from "@/composables/review";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const router = useRouter();
const page = computed(() => Math.max(1, Number(route.query.page ?? 1) || 1));

const { data, status, error, reload } = useAsyncData(
  (signal) => api.changelogs({ page: page.value, page_size: 20 }, signal),
  { watch: () => page.value },
);

// 数据里记录的起草方是 AI 工具时，统一显示为“AI 起草”
const AI_DRAFTERS = new Set(["kimi", "claude", "chatgpt", "gpt", "deepseek", "ai"]);
function drafterLabel(editor: string): string {
  return AI_DRAFTERS.has(editor.trim().toLowerCase()) ? "AI 起草" : editor;
}

function changePage(next: number): void {
  void router.push({ path: "/changelog/", query: { ...route.query, page: String(next) } });
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        可追溯变更
      </p>
      <h1>更新日志</h1>
      <p>
        所有记录来自站内更新数据，按日期倒序排列；这是内容维护记录，不是政策实时监测。各国监管机构的新通知见<RouterLink to="/updates/">
          官方动态
        </RouterLink>（每日自动抓取，待核实）。
      </p>
      <p data-changelog-process>
        维护流程：AI 起草，维护者对照官方原文核验后发布。每个条目实际核对的日期以条目页的“核验日期”为准。
      </p>
    </header>

    <section
      class="trust-section"
      aria-label="条目更新记录"
    >
      <AsyncState
        :status="status"
        :error="error"
        loading-text="正在读取更新日志…"
        @retry="reload"
      >
        <template v-if="data">
          <ol class="change-list changelog-list">
            <li
              v-for="change in data.items"
              :key="change.id"
              :data-changelog-entry="change.id"
            >
              <div class="change-list__meta">
                <time :datetime="change.date">{{ change.date }}</time>
                <span>{{ CHANGE_TYPE_LABELS[change.change_type] }}</span>
              </div>
              <div>
                <h2>
                  <RouterLink :to="`/e/${change.entry_slug}/`">
                    {{ change.entry_title }}
                  </RouterLink>
                </h2>
                <dl class="change-details">
                  <div>
                    <dt>变更前</dt>
                    <dd>{{ change.before ?? FIRST_PUBLISH }}</dd>
                  </div>
                  <div>
                    <dt>变更后</dt>
                    <dd>{{ change.after }}</dd>
                  </div>
                  <div>
                    <dt>起草</dt>
                    <dd>{{ drafterLabel(change.editor) }}</dd>
                  </div>
                </dl>
              </div>
            </li>
          </ol>
          <PaginationBar
            :page="data.page"
            :page-size="data.page_size"
            :total="data.total"
            @change="changePage"
          />
        </template>
      </AsyncState>
    </section>
  </main>
</template>
