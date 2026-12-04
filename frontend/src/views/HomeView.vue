<script setup lang="ts">
// 首页：主搜索框、12 个分类、3 条精选路径、近 7 天站内变更、最新核验前 5 条。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import SearchBox from "@/components/SearchBox.vue";
import { CHANGE_TYPE_LABELS } from "@/composables/review";
import { computed } from "vue";
import { useAsyncData } from "@/composables/useAsyncData";

const { data, status, error, reload } = useAsyncData((signal) => api.home(signal));

// 变更记录与“最新核验条目”多半是同一批条目，首页只放最近 3 条，其余去更新日志看
const RECENT_LIMIT = 3;
const recentChanges = computed(() => data.value?.recent_changes.slice(0, RECENT_LIMIT) ?? []);
const moreChanges = computed(() =>
  Math.max(0, (data.value?.recent_changes.length ?? 0) - RECENT_LIMIT),
);
</script>

<template>
  <main class="page-shell">
    <section
      class="home-hero"
      aria-labelledby="home-title"
    >
      <p class="eyebrow">
        以官方来源为依据的决策参考
      </p>
      <h1 id="home-title">
        非洲建材出海决策知识库
      </h1>
      <p class="home-hero__intro">
        查询非洲建材准入、清关与合规要求；每项结论均保留原文出处、适用范围和核验日期。
      </p>
      <SearchBox />
      <ul
        class="home-hero__pillars"
        aria-label="内容核验原则"
      >
        <li>一手官方来源引用</li>
        <li>定期复核与状态标注</li>
        <li>覆盖非洲重点建材准入市场</li>
      </ul>
    </section>

    <AsyncState
      :status="status"
      :error="error"
      @retry="reload"
    >
      <template v-if="data">
        <section
          class="home-section"
          aria-labelledby="category-title"
        >
          <div class="section-heading">
            <p class="eyebrow">
              按事项浏览
            </p>
            <h2 id="category-title">
              分类目录
            </h2>
          </div>
          <ul class="category-index">
            <li
              v-for="category in data.categories"
              :key="category.id"
            >
              <RouterLink :to="`/c/${category.slug}/`">
                {{ category.name }}
              </RouterLink>
            </li>
          </ul>
        </section>

        <section
          class="home-section"
          data-home-paths
          aria-labelledby="path-title"
        >
          <div class="section-heading">
            <p class="eyebrow">
              按办理顺序浏览
            </p>
            <h2 id="path-title">
              精选路径
            </h2>
          </div>
          <div class="path-index">
            <article
              v-for="path in data.featured_paths"
              :key="path.slug"
            >
              <h3>
                <RouterLink :to="`/p/${path.slug}/`">
                  {{ path.title }}
                </RouterLink>
              </h3>
              <p>{{ path.summary }}</p>
            </article>
          </div>
        </section>

        <section
          class="home-section"
          data-home-changes
          aria-labelledby="changes-title"
        >
          <div class="section-heading">
            <p class="eyebrow">
              内容更新记录
            </p>
            <h2 id="changes-title">
              近 7 天政策变更
            </h2>
          </div>
          <p class="entry-meta-note">
            此处只统计本站内容的变更记录，不是对政策的实时监测；请以主管机构发布为准。
          </p>
          <ol
            v-if="recentChanges.length > 0"
            class="change-list"
          >
            <li
              v-for="change in recentChanges"
              :key="change.id"
            >
              <div class="change-list__meta">
                <time :datetime="change.date">{{ change.date }}</time>
                <span>{{ CHANGE_TYPE_LABELS[change.change_type] }}</span>
              </div>
              <div>
                <h3>
                  <RouterLink :to="`/e/${change.entry_slug}/`">
                    {{ change.entry_title }}
                  </RouterLink>
                </h3>
                <p>{{ change.after }}</p>
              </div>
            </li>
          </ol>
          <p v-else>
            近 7 天没有已记录的内容变更。
          </p>
          <RouterLink
            class="section-more"
            to="/changelog/"
          >
            {{ moreChanges > 0 ? `查看全部更新日志（另有 ${moreChanges} 条）` : "查看全部更新日志" }}
          </RouterLink>
        </section>

        <section
          class="home-section"
          aria-labelledby="latest-title"
        >
          <div class="section-heading">
            <p class="eyebrow">
              按核验日期排序
            </p>
            <h2 id="latest-title">
              最新核验条目
            </h2>
          </div>
          <div data-home-latest>
            <RegisterTable :entries="data.latest_entries" />
          </div>
        </section>
      </template>
    </AsyncState>
  </main>
</template>
