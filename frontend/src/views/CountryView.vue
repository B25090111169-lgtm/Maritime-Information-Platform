<script setup lang="ts">
// 国别页：固定顺序展示准入认证、税务关务、物流仓储、支付回流四组，空组独立提示。
// 国别代码大写为规范，小写可兼容；没有公开条目的代码走站内 404。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const code = computed(() => String(route.params.code ?? "").toUpperCase());

const { data, status, error, reload } = useAsyncData(
  (signal) => api.country(code.value, signal),
  { watch: () => code.value },
);
</script>

<template>
  <main class="page-shell">
    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取国别内容…"
      @retry="reload"
    >
      <template v-if="data">
        <header class="page-heading">
          <p class="eyebrow">
            国别内容 · {{ data.code }}
          </p>
          <h1>{{ data.name }}建材出海决策参考</h1>
          <p>内容按四个办理主题归组；没有公开依据的主题保留明确空状态。</p>
        </header>
        <section
          v-for="section in data.sections"
          :key="section.key"
          class="country-section"
          :data-country-section="section.key"
          :aria-labelledby="`country-${section.key}`"
        >
          <h2 :id="`country-${section.key}`">
            {{ section.title }}
          </h2>
          <RegisterTable
            v-if="section.entries.length > 0"
            :entries="section.entries"
          />
          <section
            v-else
            class="empty-state"
          >
            <h3>该主题暂无公开条目</h3>
            <p>本站尚未收录{{ data.name }}在「{{ section.title }}」下有官方依据的条目。</p>
          </section>
        </section>
      </template>
    </AsyncState>
  </main>
</template>
