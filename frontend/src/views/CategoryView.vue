<script setup lang="ts">
// 分类页：已知分类即便无公开内容也正常返回并显示空状态；
// 五种筛选条件 AND 组合写入 URL，刷新、后退、分享都能还原。
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import EntryFilters from "@/components/EntryFilters.vue";
import PaginationBar from "@/components/PaginationBar.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const router = useRouter();

const slug = computed(() => String(route.params.slug ?? ""));
const filters = computed(() => ({
  country: (route.query.country as string) || null,
  industry: (route.query.industry as string) || null,
  audience: (route.query.audience as string) || null,
  cost: (route.query.cost as string) || null,
  updated: (route.query.updated as string) || null,
}));
const page = computed(() => Math.max(1, Number(route.query.page ?? 1) || 1));

const { data, status, error, reload } = useAsyncData(
  (signal) =>
    api.entries(
      {
        category: slug.value,
        ...filters.value,
        page: page.value,
        page_size: 20,
      },
      signal,
    ),
  { watch: () => [slug.value, filters.value, page.value] },
);

const categoryName = computed(() => {
  const first = data.value?.items[0];
  return first ? first.category.name : slug.value;
});

function applyFilter(field: string, value: string): void {
  const query = { ...route.query };
  if (!value || (field === "updated" && value === "all")) delete query[field];
  else query[field] = value;
  delete query.page; // 改变筛选回到第 1 页
  void router.push({ path: route.path, query });
}

function clearFilters(): void {
  void router.push({ path: `/c/${slug.value}/` });
}

function changePage(next: number): void {
  void router.push({ path: route.path, query: { ...route.query, page: String(next) } });
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        分类目录
      </p>
      <h1>{{ categoryName }}</h1>
      <p>按国别、行业、适用对象、费用类型和核验时间缩小范围。</p>
    </header>

    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取分类条目…"
      @retry="reload"
    >
      <div
        v-if="data"
        class="catalog-layout"
      >
        <EntryFilters
          :facets="data.facets"
          :selected="filters"
          @change="applyFilter"
          @clear="clearFilters"
        />
        <div data-category-results>
          <p
            class="result-count"
            aria-live="polite"
          >
            当前显示 {{ data.total }} 条
          </p>
          <template v-if="data.items.length > 0">
            <RegisterTable :entries="data.items" />
            <PaginationBar
              :page="data.page"
              :page-size="data.page_size"
              :total="data.total"
              @change="changePage"
            />
          </template>
          <section
            v-else
            class="empty-state"
            data-category-empty
          >
            <h2>该分类暂无公开条目</h2>
            <p>分类存在但目前没有符合条件的公开内容；这不是页面错误。</p>
            <button
              class="empty-state__clear"
              type="button"
              @click="clearFilters"
            >
              清除筛选
            </button>
          </section>
        </div>
      </div>
    </AsyncState>
  </main>
</template>
