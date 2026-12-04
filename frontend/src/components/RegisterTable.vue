<script setup lang="ts">
// 登记簿容器：保留原型的表头与分栏，窄屏由 CSS 降级为卡片堆叠。
import type { EntryCard } from "@/api/types";
import EntryCardItem from "./EntryCardItem.vue";

const props = defineProps<{ entries: EntryCard[] }>();
</script>

<template>
  <div class="verification-register">
    <div
      class="verification-register__header"
      aria-hidden="true"
    >
      <span>事项与摘要</span>
      <span>国别</span>
      <span>分类</span>
      <span>行业</span>
      <span>核验日期</span>
      <span>状态</span>
    </div>
    <EntryCardItem
      v-for="entry in props.entries"
      :key="entry.slug"
      :entry="entry"
    />
  </div>
</template>
