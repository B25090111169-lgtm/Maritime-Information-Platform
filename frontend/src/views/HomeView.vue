<script setup lang="ts">
// 首页：编辑型分带结构。深海蓝首屏（眉标、衬线标题、搜索、常用查询、三条核验原则）之后，
// 白底与浅灰底通栏分带交替：各国核心管控（白）→ 分类目录（灰）→ 精选路径（白）→ 近 7 天变更（灰）→ 最新核验（白）。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import SearchBox from "@/components/SearchBox.vue";
import { CHANGE_TYPE_LABELS } from "@/composables/review";
import { computed } from "vue";
import { useAsyncData } from "@/composables/useAsyncData";
import AppIcon from "@/components/AppIcon.vue";
import CountryControlCards from "@/components/CountryControlCards.vue";
import { EXAMPLE_QUERY } from "@/check/engine";

const { data, status, error, reload } = useAsyncData((signal) => api.home(signal));

// 搜索框下方的常用查询：直达最常被问到的认证条目与港口页
const QUICK_LINKS = [
  { label: "尼日利亚 SONCAP", to: "/e/nigeria-soncap-building-materials/" },
  { label: "肯尼亚 PVoC", to: "/e/kenya-pvoc-building-materials/" },
  { label: "加纳进口检验", to: "/e/ghana-building-materials-conformity/" },
  { label: "蒙巴萨港", to: "/port/mombasa/" },
];

// 首屏“各国核心管控”：读取失败时整块不显示，不影响下方内容
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const { data: ports } = useAsyncData((signal) => api.ports(signal));

// 变更记录与“最新核验条目”多半是同一批条目，首页只放最近 3 条，其余去更新日志看
const RECENT_LIMIT = 3;

// 首屏底部的三条核验原则（与关于页、来源规则口径一致）
const PRINCIPLES = ["一手官方来源引用", "定期复核与状态标注", "覆盖非洲重点建材准入市场"];

// 首屏背景的细线波纹：纯色 1px 线条斜向掠过（不用渐变），只做装饰
const HERO_LINES = Array.from({ length: 16 }, (_, i) => ({
  d: `M ${-80 + i * 36} 640 C ${260 + i * 26} ${470 - i * 9}, ${560 + i * 18} ${250 - i * 11}, ${1240 + i * 20} ${-40 + i * 7}`,
  tone: i % 4 === 3 ? "cyan" : "electric",
}));
const recentChanges = computed(() => data.value?.recent_changes.slice(0, RECENT_LIMIT) ?? []);
const moreChanges = computed(() =>
  Math.max(0, (data.value?.recent_changes.length ?? 0) - RECENT_LIMIT),
);
</script>

<template>
  <main class="home-page">
    <section
      class="home-hero"
      aria-labelledby="home-title"
    >
      <svg
        class="home-hero__lines"
        viewBox="0 0 1200 600"
        preserveAspectRatio="xMaxYMid slice"
        aria-hidden="true"
        focusable="false"
      >
        <path
          v-for="(line, index) in HERO_LINES"
          :key="index"
          :d="line.d"
          :class="`home-hero__line home-hero__line--${line.tone}`"
        />
      </svg>
      <div class="home-hero__inner">
        <p class="home-hero__eyebrow">
          以官方来源为依据的决策参考
        </p>
        <h1 id="home-title">
          <span>查清非洲建材的</span><span>准入、清关与港口要求</span>
        </h1>
        <p class="home-hero__intro">
          每项结论都附官方原文出处、适用范围和核验日期，按国家和办理顺序整理。
        </p>
        <SearchBox />
        <nav
          class="home-hero__quick"
          aria-label="常用查询"
        >
          <RouterLink
            class="home-hero__check"
            to="/check/"
            data-home-check
          >
            <AppIcon
              name="list-checks"
              :size="20"
            />
            查一票货能否装船
          </RouterLink>
          <RouterLink
            class="home-hero__example"
            :to="{ path: '/check/', query: EXAMPLE_QUERY }"
            data-home-check-example
          >
            示例：瓷砖 → 乌干达
          </RouterLink>
          <RouterLink
            v-for="link in QUICK_LINKS"
            :key="link.to"
            :to="link.to"
          >
            {{ link.label }}
          </RouterLink>
        </nav>
      </div>
      <div class="home-hero__principles">
        <ul class="home-hero__principles-list">
          <li
            v-for="(item, index) in PRINCIPLES"
            :key="item"
          >
            <span
              class="home-hero__principle-no"
              aria-hidden="true"
            >{{ String(index + 1).padStart(2, "0") }}</span>
            {{ item }}
          </li>
        </ul>
      </div>
    </section>

    <section
      v-if="controls && controls.length > 0"
      class="home-band home-controls"
      aria-labelledby="controls-title"
    >
      <div class="page-shell">
        <div class="section-heading">
          <h2 id="controls-title">
            各国核心管控
          </h2>
          <p class="section-heading__note">
            六国速览
          </p>
        </div>
        <CountryControlCards
          :controls="controls"
          :ports="ports"
          scroll
        />
      </div>
    </section>

    <AsyncState
      :status="status"
      :error="error"
      @retry="reload"
    >
      <template v-if="data">
        <section
          class="home-band home-band--subtle home-section"
          aria-labelledby="category-title"
        >
          <div class="page-shell">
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
                    name="chevron-right"
                    :size="20"
                  />
                </RouterLink>
              </li>
            </ul>
          </div>
        </section>

        <section
          class="home-band home-section"
          data-home-paths
          aria-labelledby="path-title"
        >
          <div class="page-shell">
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
              >
                <h3>
                  <RouterLink :to="`/p/${path.slug}/`">
                    {{ path.title }}
                    <AppIcon
                      name="chevron-right"
                      :size="20"
                    />
                  </RouterLink>
                </h3>
                <p>{{ path.summary }}</p>
              </article>
            </div>
          </div>
        </section>

        <section
          class="home-band home-band--subtle home-band--ruled home-section"
          data-home-changes
          aria-labelledby="changes-title"
        >
          <div class="page-shell">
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
                      <AppIcon
                        name="chevron-right"
                        :size="16"
                      />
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
          </div>
        </section>

        <section
          class="home-band home-section"
          aria-labelledby="latest-title"
        >
          <div class="page-shell">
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
          </div>
        </section>
      </template>
    </AsyncState>
  </main>
</template>
