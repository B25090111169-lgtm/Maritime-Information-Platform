<script setup lang="ts">
// 官方动态：每天定时抓取各国监管机构的通知页和条目引用的官方来源页（policy_watch/feed.json）。
// 只展示抓到的标题、链接和日期，明确标注“自动抓取，未经人工核实”；抓不到的站点如实显示原因。
// 不据此改写条目，条目的核验日期仍以人工核对为准。
import { computed, ref } from "vue";
import { api } from "@/api/client";
import AppIcon from "@/components/AppIcon.vue";
import AsyncState from "@/components/AsyncState.vue";
import FlagIcon from "@/components/FlagIcon.vue";
import { useAsyncData } from "@/composables/useAsyncData";
import {
  changedPages,
  dateLabel,
  failureText,
  fetchSummary,
  formatRunTime,
  itemsOfSource,
  newItems,
} from "@/composables/policy";
import { countryChinese } from "@/data/countries";

const { data, status, error, reload } = useAsyncData((signal) => api.policy(signal));

const country = ref("");
const countries = computed(() => {
  const codes = new Set<string>();
  for (const s of data.value?.sources ?? []) codes.add(s.country);
  for (const p of data.value?.pages ?? []) p.countries.forEach((c) => codes.add(c));
  return [...codes];
});

const fresh = computed(() => (data.value ? newItems(data.value, country.value) : []));
const changed = computed(() => (data.value ? changedPages(data.value, country.value) : []));
const sources = computed(() =>
  (data.value?.sources ?? []).filter((s) => !country.value || s.country === country.value),
);
const pages = computed(() =>
  (data.value?.pages ?? []).filter((p) => !country.value || p.countries.includes(country.value)),
);
const sourceStats = computed(() => fetchSummary(data.value?.sources ?? []));
const pageStats = computed(() => fetchSummary(data.value?.pages ?? []));
</script>

<template>
  <main class="page-shell updates-page">
    <header class="page-heading">
      <p class="eyebrow">
        自动抓取 · 待人工核实
      </p>
      <h1>官方动态</h1>
      <p>
        每天定时查看各国监管机构的通知页（含安哥拉、莫桑比克、佛得角、几内亚比绍、圣多美和普林西比等非洲葡语国家），以及条目里引用的官方页面。发现新通知或页面内容变化就列在这里，并在 GitHub 上开一个待核对事项。
      </p>
    </header>

    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取官方动态…"
      @retry="reload"
    >
      <template v-if="data">
        <div
          class="updates-notice"
          role="note"
        >
          <AppIcon
            name="triangle-alert"
            :size="20"
          />
          <p>
            以下内容由程序自动抓取，<strong>未经人工核实</strong>，只记录官方页面上出现了什么，不代表本站条目已经更新。办理前请打开原文，并以条目页的核验日期和主管机构发布为准。
          </p>
        </div>

        <dl
          class="updates-stats"
          data-updates-stats
        >
          <div>
            <dt>最近一次抓取</dt>
            <dd>{{ formatRunTime(data.generatedAt) }}<small>北京时间</small></dd>
          </div>
          <div>
            <dt>机构通知页</dt>
            <dd>{{ sourceStats.ok }} / {{ sourceStats.total }}<small>本次抓到</small></dd>
          </div>
          <div>
            <dt>条目来源页</dt>
            <dd>{{ pageStats.ok }} / {{ pageStats.total }}<small>本次抓到</small></dd>
          </div>
          <div>
            <dt>开始监测</dt>
            <dd>{{ data.baselineAt ?? "—" }}</dd>
          </div>
        </dl>

        <div
          v-if="countries.length > 1"
          class="updates-filter"
          role="group"
          aria-label="按国家筛选"
        >
          <button
            type="button"
            :aria-pressed="country === ''"
            @click="country = ''"
          >
            全部
          </button>
          <button
            v-for="code in countries"
            :key="code"
            type="button"
            :aria-pressed="country === code"
            :data-updates-country="code"
            @click="country = code"
          >
            <FlagIcon
              :code="code"
              :width="20"
            />
            {{ countryChinese(code) }}
          </button>
        </div>

        <section
          class="trust-section"
          aria-labelledby="updates-new"
          data-updates-new
        >
          <h2 id="updates-new">
            新发现的通知
          </h2>
          <p>标题里出现 SONCAP、PVoC、进口、关税、费用、建材等词的标为“可能相关”，只是关键词提示，是否影响办理请看原文。</p>
          <ol
            v-if="fresh.length > 0"
            class="updates-list"
          >
            <li
              v-for="item in fresh"
              :key="item.id"
            >
              <div class="updates-list__meta">
                <time :datetime="item.firstSeen">{{ item.firstSeen }} 发现</time>
                <span>{{ countryChinese(item.country) }} · {{ item.agency }}</span>
                <span
                  v-if="item.relevant"
                  class="updates-tag"
                >可能相关</span>
              </div>
              <a
                :href="item.url"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ item.title }}
                <AppIcon
                  name="external-link"
                  :size="16"
                />
              </a>
              <p v-if="item.publishedAt">
                官方页面标注发布日期 {{ item.publishedAt }}
              </p>
            </li>
          </ol>
          <p
            v-else
            class="updates-empty"
          >
            自 {{ data.baselineAt ?? "开始监测" }} 起还没有发现新通知。建立监测时各机构页面上已有的通知列在下方“各机构通知页”。
          </p>
        </section>

        <section
          class="trust-section"
          aria-labelledby="updates-changed"
          data-updates-changed
        >
          <h2 id="updates-changed">
            条目引用的官方页面有变化
          </h2>
          <ol
            v-if="changed.length > 0"
            class="updates-list"
          >
            <li
              v-for="page in changed"
              :key="page.url"
            >
              <div class="updates-list__meta">
                <time :datetime="page.lastChangedAt ?? ''">{{ page.lastChangedAt }} 发现变化</time>
                <span>{{ page.publisher }}</span>
              </div>
              <a
                :href="page.url"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ page.title }}
                <AppIcon
                  name="external-link"
                  :size="16"
                />
              </a>
              <p
                v-if="page.entries.length === 0"
                class="updates-entries"
              >
                额外监测的官方页面，本站还没有对应条目。
              </p>
              <p
                v-else
                class="updates-entries"
              >
                涉及条目：
                <RouterLink
                  v-for="slug in page.entries"
                  :key="slug"
                  :to="`/e/${slug}/`"
                >
                  {{ slug }}
                </RouterLink>
              </p>
            </li>
          </ol>
          <p
            v-else
            class="updates-empty"
          >
            还没有发现条目来源页的内容变化。
          </p>
        </section>

        <section
          class="trust-section"
          aria-labelledby="updates-sources"
        >
          <h2 id="updates-sources">
            各机构通知页
          </h2>
          <div class="updates-sources">
            <article
              v-for="source in sources"
              :key="source.id"
              class="updates-source"
              :class="{ 'is-failed': source.status !== 'ok' }"
              :data-updates-source="source.id"
            >
              <header>
                <p class="updates-source__country">
                  <FlagIcon
                    :code="source.country"
                    :width="20"
                  />
                  {{ countryChinese(source.country) }}
                </p>
                <h3>{{ source.agency }}</h3>
                <p
                  class="updates-status"
                  :class="source.status === 'ok' ? 'updates-status--ok' : 'updates-status--failed'"
                >
                  {{ source.status === "ok" ? "本次抓到" : "本次没抓到" }}
                </p>
              </header>
              <p
                v-if="source.status !== 'ok'"
                class="updates-source__error"
              >
                {{ failureText(source) }}
              </p>
              <ul
                v-if="itemsOfSource(data, source.id).length > 0"
                class="updates-source__items"
              >
                <li
                  v-for="item in itemsOfSource(data, source.id)"
                  :key="item.id"
                >
                  <a
                    :href="item.url"
                    target="_blank"
                    rel="noopener noreferrer"
                  >{{ item.title }}</a>
                  <span>
                    {{ dateLabel(item) }}
                    <em
                      v-if="item.relevant"
                      class="updates-tag"
                    >可能相关</em>
                  </span>
                </li>
              </ul>
              <a
                class="updates-source__link"
                :href="source.homepage ?? source.url"
                target="_blank"
                rel="noopener noreferrer"
              >
                打开官方页面
                <AppIcon
                  name="external-link"
                  :size="16"
                />
              </a>
            </article>
          </div>
        </section>

        <section
          class="trust-section"
          aria-labelledby="updates-pages"
        >
          <h2 id="updates-pages">
            正在监测的条目来源页
          </h2>
          <p>条目里引用的官方页面，以及几个还没有条目的国家（如几内亚比绍海关）的办事页面，每天比对一次正文；PDF 只比对文件是否变化。葡语、英语页面保留原文标题。</p>
          <div class="updates-table-wrap">
            <table class="updates-table">
              <thead>
                <tr>
                  <th scope="col">
                    页面
                  </th>
                  <th scope="col">
                    状态
                  </th>
                  <th scope="col">
                    最近变化
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="page in pages"
                  :key="page.url"
                >
                  <td>
                    <a
                      :href="page.url"
                      target="_blank"
                      rel="noopener noreferrer"
                    >{{ page.title }}</a>
                    <small>{{ page.publisher }}{{ page.kind === "pdf" ? " · PDF" : "" }}</small>
                  </td>
                  <td>
                    <span
                      class="updates-status"
                      :class="page.status === 'ok' ? 'updates-status--ok' : 'updates-status--failed'"
                    >
                      {{ page.status === "ok" ? "抓到" : "没抓到" }}
                    </span>
                    <small v-if="page.status !== 'ok'">{{ failureText(page) }}</small>
                  </td>
                  <td>{{ page.lastChangedAt ?? "未发现变化" }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </template>
    </AsyncState>
  </main>
</template>
