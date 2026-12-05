<script setup lang="ts">
// 首页：主搜索框、各国核心管控卡、12 个分类、3 条精选路径、近 7 天站内变更、最新核验前 5 条。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import SearchBox from "@/components/SearchBox.vue";
import { CHANGE_TYPE_LABELS } from "@/composables/review";
import { computed } from "vue";
import { useAsyncData } from "@/composables/useAsyncData";
import AppIcon from "@/components/AppIcon.vue";
import CountryControlCards from "@/components/CountryControlCards.vue";

const { data, status, error, reload } = useAsyncData((signal) => api.home(signal));

// 首屏“各国核心管控”：读取失败时整块不显示，不影响下方内容
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const { data: ports } = useAsyncData((signal) => api.ports(signal));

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
      <h1 id="home-title">
        非洲建材出海决策知识库
      </h1>
      <p class="home-hero__intro">
        查询非洲建材准入、清关与合规要求；每项结论均保留原文出处、适用范围和核验日期。以官方来源为依据的决策参考。
      </p>
      <SearchBox />
    </section>

    <section
      v-if="controls && controls.length > 0"
      class="home-controls"
      aria-labelledby="controls-title"
    >
      <div class="section-heading">
        <h2 id="controls-title">
          各国核心管控
        </h2>
        <p class="section-heading__note">
          先选目的国，看清必须办的认证、单据和放行环节
        </p>
      </div>
      <CountryControlCards
        :controls="controls"
        :ports="ports"
        scroll
      />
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
            <h2 id="category-title">
              分类目录
            </h2>
            <p class="section-heading__note">
              按事项浏览
            </p>
          </div>
          <ul class="category-index">
            <li
              v-for="category in data.categories"
              :key="category.id"
            >
              <RouterLink :to="`/c/${category.slug}/`">
                {{ category.name }}
                <AppIcon
                  name="arrow-right"
                  :size="16"
                />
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
            <h2 id="path-title">
              精选路径
            </h2>
            <p class="section-heading__note">
              按办理顺序浏览
            </p>
          </div>
          <div class="path-index">
            <article
              v-for="path in data.featured_paths"
              :key="path.slug"
              class="glow glow--plum"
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
            <h2 id="changes-title">
              近 7 天政策变更
            </h2>
            <p class="section-heading__note">
              内容更新记录
            </p>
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
            <AppIcon
              name="arrow-right"
              :size="16"
            />
          </RouterLink>
        </section>

        <section
          class="home-section"
          aria-labelledby="latest-title"
        >
          <div class="section-heading">
            <h2 id="latest-title">
              最新核验条目
            </h2>
            <p class="section-heading__note">
              按核验日期排序
            </p>
          </div>
          <div data-home-latest>
            <RegisterTable :entries="data.latest_entries" />
          </div>
        </section>
      </template>
    </AsyncState>
  </main>
</template>
