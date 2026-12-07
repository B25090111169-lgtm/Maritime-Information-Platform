<script setup lang="ts">
// 把文字里的“高风险”字样标红（.risk-high），其余原样输出。
import { computed } from "vue";

const props = defineProps<{ text: string }>();

const parts = computed(() =>
  props.text.split(/(高风险)/).filter((part) => part !== ""),
);
</script>

<template>
  <template
    v-for="(part, index) in parts"
    :key="index"
  >
    <strong
      v-if="part === '高风险'"
      class="risk-high"
      data-risk-high
    >{{ part }}</strong>
    <template v-else>
      {{ part }}
    </template>
  </template>
</template>
