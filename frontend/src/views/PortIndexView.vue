<script setup lang="ts">
// 港口总览：五国主要进口港，每个港口一页，写清清关单据、到港办理顺序与转运安排。
import { api } from "@/api/client";
import AppIcon from "@/components/AppIcon.vue";
import AsyncState from "@/components/AsyncState.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const { data, status, error, reload } = useAsyncData((signal) => api.ports(signal));
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        按港口浏览
      </p>
      <h1>港口</h1>
      <p>建材到港后的清关单据、办理顺序和转运安排；每项要求都附官方原文，并链接到对应国家的合规条目。</p>
      <p class="port-index__external">
        其他港口可在
        <a
          href="https://www.trackipi.com/zh/ports/list/global/"
          target="_blank"
          rel="noopener noreferrer"
        >TrackiPi 全球港口列表<AppIcon
          name="external-link"
          :size="16"
        /></a>
        查询，船舶动态与航线见
        <a
          href="https://www.hifleet.com/"
          target="_blank"
          rel="noopener noreferrer"
        >HiFleet<AppIcon
          name="external-link"
          :size="16"
        /></a>。
      </p>
    </header>
    <AsyncState
      :status="status"
      :error="error"
      @retry="reload"
    >
      <ul
        v-if="data"
        class="port-index"
        data-port-index
      >
        <li
          v-for="port in data"
          :key="port.slug"
          class="port-index__item"
        >
          <p class="port-index__meta">
            <AppIcon
              name="anchor"
              :size="16"
            />
            {{ port.country }} · {{ port.role }}
          </p>
          <h2>
            <RouterLink
              class="port-index__link"
              :to="`/port/${port.slug}/`"
            >
              {{ port.name }}
            </RouterLink>
          </h2>
          <p class="port-index__en">
            {{ port.name_en }}
          </p>
          <p>{{ port.summary }}</p>
          <p class="port-index__foot">
            服务 {{ port.serves.join("、") }} · 核验 {{ port.last_verified }}
          </p>
        </li>
      </ul>
    </AsyncState>
  </main>
</template>
