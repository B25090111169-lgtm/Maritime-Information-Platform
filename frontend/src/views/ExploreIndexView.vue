<script setup lang="ts">
// 国别 / 路径总览：主导航“国别内容”“路径”的落地页，列出全部国别或全部办理路径。
// 数据来自 /catalog，与页头快捷入口同源。
import { computed } from "vue";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import CountryControlCards from "@/components/CountryControlCards.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const props = defineProps<{ kind: "country" | "path" }>();

const { data, status, error, reload } = useAsyncData((signal) => api.catalog(signal));
// 国别总览用核心管控卡；读取失败时退回简单的国家列表
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const { data: ports } = useAsyncData((signal) => api.ports(signal));

const heading = computed(() =>
  props.kind === "country"
    ? {
        eyebrow: "按国家浏览",
        title: "国别内容",
        intro: "每个国家的监管机构、必须办的认证与单据、放行环节和主要进口港；点进国家查看全部条目。",
      }
    : {
        eyebrow: "按办理顺序浏览",
        title: "办理路径",
        intro: "把多个条目串成一条从准备到放行的办理顺序，适合第一次进入该市场时按步骤查看。",
      },
);
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        {{ heading.eyebrow }}
      </p>
      <h1>{{ heading.title }}</h1>
      <p>{{ heading.intro }}</p>
    </header>
    <AsyncState
      :status="status"
      :error="error"
      @retry="reload"
    >
      <div
        v-if="data && props.kind === 'country'"
        class="country-controls"
        data-country-index
      >
        <CountryControlCards
          v-if="controls && controls.length > 0"
          :controls="controls"
          :ports="ports"
        />
        <div
          v-else
          class="path-index explore-index"
        >
          <article
            v-for="country in data.countries"
            :key="country.code"
          >
            <h2>
              <RouterLink :to="`/country/${country.code}/`">
                {{ country.name }}
              </RouterLink>
            </h2>
          </article>
        </div>
      </div>
      <div
        v-else-if="data"
        class="path-index explore-index"
        data-path-index
      >
        <article
          v-for="path in data.paths"
          :key="path.slug"
          class="glow glow--plum"
        >
          <h2>
            <RouterLink :to="`/p/${path.slug}/`">
              {{ path.title }}
            </RouterLink>
          </h2>
          <p>{{ path.summary }}</p>
        </article>
      </div>
    </AsyncState>
  </main>
</template>
