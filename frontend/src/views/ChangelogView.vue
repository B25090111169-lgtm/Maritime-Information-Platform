<script setup lang="ts">
// 更新日志：日期倒序，含类型、编辑者、变更前后与条目链接；草稿变更不可见。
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
      <p>所有记录来自站内更新数据，按日期倒序排列；这是内容维护记录，不是政策实时监测。</p>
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
                    <dt>编辑者</dt>
                    <dd>{{ change.editor }}</dd>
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
