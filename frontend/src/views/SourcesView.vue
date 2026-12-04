<script setup lang="ts">
// 来源页：一手来源优先与 null 规则说明，加上当前公开条目的实际来源记录（分页）。
// 同一链接的不同引文分别显示，不按 URL 去重。
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import PaginationBar from "@/components/PaginationBar.vue";
import SourceList from "@/components/SourceList.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const router = useRouter();
const page = computed(() => Math.max(1, Number(route.query.page ?? 1) || 1));
const entrySlug = computed(() => (route.query.entry as string) || null);

const { data, status, error, reload } = useAsyncData(
  (signal) =>
    api.sources({ entry_slug: entrySlug.value, page: page.value, page_size: 20 }, signal),
  { watch: () => [page.value, entrySlug.value] },
);

function changePage(next: number): void {
  void router.push({ path: "/sources/", query: { ...route.query, page: String(next) } });
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        证据与边界
      </p>
      <h1>来源与引文规则</h1>
      <p>结论应能回到原始出处；来源没有说明的事项保持未知，不作补全或猜测。</p>
    </header>

    <section
      class="trust-section"
      aria-labelledby="source-priority"
    >
      <h2 id="source-priority">
        一手来源优先
      </h2>
      <p>
        优先采用监管机构、标准机构、海关及其他主管机构发布的法规、公告、指南和办理说明。认证机构或服务商材料用于补充其受授权范围内的操作细节，不替代主管机构原文。
      </p>
    </section>

    <section
      class="trust-section"
      aria-labelledby="source-quotes"
    >
      <h2 id="source-quotes">
        引文与 null 规则
      </h2>
      <ul class="rule-list">
        <li>每条来源记录保留发布方、标题、链接和原文引用，便于核对结论的上下文。</li>
        <li>引文只支持其明确表达的结论；发布日期缺失时显示“发布日期未注明”。</li>
        <li>
          内容数据中的 <code>null</code> 表示来源未明确说明。费用或周期为空时显示“官方来源未说明”，不能据此推断为免费、即时或没有要求。
        </li>
        <li>同一发布链接可以对应多段不同引文，各自独立列出，不按链接去重。</li>
      </ul>
    </section>

    <section
      class="trust-section"
      aria-labelledby="source-register"
    >
      <h2 id="source-register">
        当前来源记录
      </h2>
      <AsyncState
        :status="status"
        :error="error"
        loading-text="正在读取来源记录…"
        @retry="reload"
      >
        <template v-if="data">
          <p>以下 {{ data.total }} 条记录直接来自当前公开条目。</p>
          <SourceList
            :sources="data.items"
            show-entry
          />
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
