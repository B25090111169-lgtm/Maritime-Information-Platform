<script setup lang="ts">
// 搜索页：URL 以 q 保存关键词，只搜公开条目；沿用分类的五种筛选，清除筛选保留 q。
// 高亮由后端返回的结构化片段 + <mark> 渲染，不使用 v-html。
import { computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import EntryFilters from "@/components/EntryFilters.vue";
import PaginationBar from "@/components/PaginationBar.vue";
import SearchBox from "@/components/SearchBox.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const router = useRouter();

const query = computed(() => String(route.query.q ?? "").trim());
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
    api.search(
      { q: query.value, ...filters.value, page: page.value, page_size: 20 },
      signal,
    ),
  {
    watch: () => [query.value, filters.value, page.value],
    enabled: () => Boolean(query.value),
  },
);

function applyFilter(field: string, value: string): void {
  const next = { ...route.query };
  if (!value || (field === "updated" && value === "all")) delete next[field];
  else next[field] = value;
  delete next.page;
  void router.push({ path: "/search/", query: next });
}

function clearFilters(): void {
  void router.push({ path: "/search/", query: query.value ? { q: query.value } : {} });
}

function changePage(next: number): void {
  void router.push({ path: "/search/", query: { ...route.query, page: String(next) } });
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        知识库检索
      </p>
      <h1>全文搜索</h1>
      <p>搜索公开条目，并用筛选条件缩小结果范围。</p>
    </header>

    <div class="search-page">
      <SearchBox :initial-query="query" />

      <p
        v-if="!query"
        class="search-prompt"
        role="status"
        data-search-prompt
      >
        输入关键词开始搜索。空关键词不会检索全库。
      </p>

      <AsyncState
        v-else
        :status="status"
        :error="error"
        loading-text="正在搜索…"
        @retry="reload"
      >
        <div
          v-if="data"
          class="catalog-layout search-layout"
        >
          <EntryFilters
            :facets="data.facets"
            :selected="filters"
            legend="搜索结果筛选"
            @change="applyFilter"
            @clear="clearFilters"
          />
          <section
            class="search-results"
            data-search-results
            aria-label="搜索结果"
          >
            <p
              class="result-count"
              aria-live="polite"
            >
              找到 {{ data.total }} 条与“{{ query }}”相关的公开内容
            </p>
            <template v-if="data.items.length > 0">
              <article
                v-for="hit in data.items"
                :key="hit.entry.slug"
                class="search-result"
                data-search-result
              >
                <h2>
                  <RouterLink :to="`/e/${hit.entry.slug}/`">
                    {{ hit.entry.title }}
                  </RouterLink>
                </h2>
                <p class="search-result__meta">
                  {{ hit.entry.countries.join(" / ") }} · 核验于 {{ hit.entry.last_verified }} ·
                  {{ hit.entry.category.name }}
                </p>
                <p class="search-result__excerpt">
                  <template
                    v-for="(segment, index) in hit.excerpt"
                    :key="index"
                  >
                    <mark v-if="segment.matched">{{ segment.text }}</mark>
                    <span v-else>{{ segment.text }}</span>
                  </template>
                </p>
              </article>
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
              data-search-empty
            >
              <h2>没有找到匹配内容</h2>
              <p>可更换关键词，或清除筛选条件后重新查看。</p>
              <button
                class="empty-state__clear"
                type="button"
                @click="clearFilters"
              >
                清除筛选
              </button>
            </section>
            <p
              v-if="data.total < 3"
              class="search-check-hint"
              data-search-check-hint
            >
              不确定该看哪条？
              <RouterLink to="/check/">
                用出运核查按这票货整理
              </RouterLink>
            </p>
          </section>
        </div>
      </AsyncState>
    </div>
  </main>
</template>
