<script setup lang="ts">
// 国别页：固定顺序展示准入认证、税务关务、物流仓储、支付回流四组，空组独立提示。
// 国别代码大写为规范，小写可兼容；没有公开条目的代码走站内 404。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import AppIcon from "@/components/AppIcon.vue";
import RiskText from "@/components/RiskText.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const code = computed(() => String(route.params.code ?? "").toUpperCase());

const { data, status, error, reload } = useAsyncData(
  (signal) => api.country(code.value, signal),
  { watch: () => code.value },
);
// 该国的核心管控与主要进口港（读取失败时不显示）
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const { data: ports } = useAsyncData((signal) => api.ports(signal));
const control = computed(() => controls.value?.find((item) => item.code === code.value) ?? null);
// 摘要区入口：带入本国与常用港口；多港（内陆国）写成“比较两港”
const checkLink = computed(() => ({
  path: "/check/",
  query: { to: code.value, ...(control.value?.ports.length ? { ports: control.value.ports.join(",") } : {}) },
}));
const checkLabel = computed(() =>
  countryPorts.value.length > 1
    ? `比较${countryPorts.value.map((p) => p.name.replace(/港$/, "")).join("与")}`
    : `带入${data.value?.name ?? ""}开始核查`,
);
const countryPorts = computed(() =>
  (ports.value ?? []).filter((port) => control.value?.ports.includes(port.slug)),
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
          <h1>{{ data.name }}建材出运核查要点</h1>
          <p>内容按四个办理主题归组；没有公开依据的主题保留明确空状态。</p>
        </header>
        <section
          v-if="control"
          class="country-summary"
          aria-label="核心管控"
          data-country-summary
        >
          <p class="country-summary__regulator">
            <RiskText :text="control.regulator" /> · {{ control.mode }}
          </p>
          <dl class="control-card__rows">
            <div
              v-for="row in control.controls"
              :key="row.label"
              :class="{ 'is-attention': row.label === '注意' }"
              :data-risk-high="row.label === '注意' ? '' : undefined"
            >
              <dt>{{ row.label }}</dt>
              <dd>
                <RouterLink
                  class="control-card__inner-link"
                  :to="`/e/${row.entry_slug}/`"
                >
                  {{ row.text }}
                </RouterLink>
              </dd>
            </div>
            <div v-if="countryPorts.length > 0">
              <dt>港口</dt>
              <dd>
                <template
                  v-for="(port, index) in countryPorts"
                  :key="port.slug"
                >
                  <span
                    v-if="index > 0"
                    aria-hidden="true"
                  > · </span>
                  <RouterLink
                    class="control-card__inner-link"
                    :to="`/port/${port.slug}/`"
                  >
                    {{ port.name }}
                  </RouterLink>
                </template>
              </dd>
            </div>
          </dl>
          <RouterLink
            class="button-link button-link--quiet country-summary__check"
            :to="checkLink"
            data-country-check
          >
            <AppIcon
              name="list-checks"
              :size="20"
            />
            {{ checkLabel }}
          </RouterLink>
        </section>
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
