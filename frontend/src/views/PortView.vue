<script setup lang="ts">
// 港口详情：一句话要点、主管机构、常见单据、到港办理顺序、转运安排、关联条目与官方来源。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AppIcon from "@/components/AppIcon.vue";
import RiskText from "@/components/RiskText.vue";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import SourceList from "@/components/SourceList.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const slug = computed(() => String(route.params.slug ?? ""));

const { data, status, error, reload } = useAsyncData(
  (signal) => api.port(slug.value, signal),
  { watch: () => slug.value },
);
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const servedCountries = computed(() =>
  (controls.value ?? []).filter((country) => data.value?.serves.includes(country.code)),
);
</script>

<template>
  <main class="page-shell">
    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取港口信息…"
      @retry="reload"
    >
      <article
        v-if="data"
        class="port-page"
      >
        <header class="page-heading">
          <p class="eyebrow">
            <RouterLink to="/port/">
              港口
            </RouterLink>
            · {{ data.country }}
          </p>
          <h1>{{ data.name }}</h1>
          <p class="port-page__en">
            {{ data.name_en }} · {{ data.role }}
          </p>
          <p class="metadata">
            核验日期 {{ data.last_verified }}
          </p>
        </header>

        <section
          class="port-page__summary"
          aria-label="要点"
        >
          <p>{{ data.summary }}</p>
        </section>

        <section
          v-if="servedCountries.length > 0"
          class="port-page__section"
          aria-labelledby="port-controls"
        >
          <h2 id="port-controls">
            对应国家的核心管控
          </h2>
          <ul class="port-page__controls">
            <li
              v-for="country in servedCountries"
              :key="country.code"
            >
              <RouterLink :to="`/country/${country.code}/`">
                {{ country.name }}
              </RouterLink>
              <span><RiskText :text="country.regulator" /> · {{ country.mode }}</span>
            </li>
          </ul>
          <RouterLink
            class="button-link button-link--quiet port-page__check"
            :to="{ path: '/check/', query: { ports: data.slug } }"
            data-port-check
          >
            <AppIcon
              name="list-checks"
              :size="20"
            />
            以本港为候选开始核查
          </RouterLink>
          <p class="check-hint">
            只带入港口，不预填进口国：进入后先确认货物最终在哪国进口。
          </p>
        </section>

        <section
          class="port-page__section"
          aria-labelledby="port-authorities"
        >
          <h2 id="port-authorities">
            主管机构
          </h2>
          <dl class="port-page__authorities">
            <div
              v-for="authority in data.authorities"
              :key="authority.name"
            >
              <dt>{{ authority.name }}</dt>
              <dd><RiskText :text="authority.duty" /></dd>
            </div>
          </dl>
        </section>

        <section
          v-for="(section, index) in data.sections"
          :key="section.title"
          class="port-page__section"
          :aria-labelledby="`port-section-${index}`"
          :data-port-section="section.kind"
        >
          <h2 :id="`port-section-${index}`">
            {{ section.title }}
          </h2>
          <ol
            v-if="section.kind === 'steps'"
            class="procedure-list"
          >
            <li
              v-for="(item, step) in section.items"
              :key="item.title"
            >
              <span class="step-number">第 {{ step + 1 }} 步</span>
              <h3>{{ item.title }}</h3>
              <p v-if="item.detail">
                {{ item.detail }}
              </p>
            </li>
          </ol>
          <ul
            v-else
            class="port-page__list"
          >
            <li
              v-for="item in section.items"
              :key="item.title"
            >
              <AppIcon
                name="check"
                :size="16"
              />
              <div>
                <strong>{{ item.title }}</strong>
                <span v-if="item.detail">{{ item.detail }}</span>
              </div>
            </li>
          </ul>
        </section>

        <section
          v-if="data.notes.length > 0"
          class="port-page__section"
          aria-labelledby="port-notes"
        >
          <h2 id="port-notes">
            说明
          </h2>
          <ul class="port-page__notes">
            <li
              v-for="note in data.notes"
              :key="note"
            >
              {{ note }}
            </li>
          </ul>
        </section>

        <section
          v-if="data.related_entries.length > 0"
          class="port-page__section port-page__section--wide"
          aria-labelledby="port-related"
        >
          <h2 id="port-related">
            关联条目
          </h2>
          <RegisterTable :entries="data.related_entries" />
        </section>

        <section
          class="port-page__section"
          aria-labelledby="port-sources"
        >
          <h2 id="port-sources">
            官方来源
          </h2>
          <SourceList
            :sources="data.sources"
            :initial-count="4"
          />
        </section>
      </article>
    </AsyncState>
  </main>
</template>
