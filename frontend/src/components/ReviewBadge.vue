<script setup lang="ts">
// 复核状态徽标：文字 + 颜色双重区分，状态由后端统一业务时钟计算。
// showDate 必须显式默认为 true：Vue 会把缺省的 Boolean prop 转成 false。
import { computed } from "vue";
import type { ReviewState } from "@/api/types";
import { REVIEW_LABELS } from "@/composables/review";

const props = withDefaults(
  defineProps<{
    state: ReviewState;
    lastVerified: string;
    showDate?: boolean;
  }>(),
  { showDate: true },
);

const label = computed(() => REVIEW_LABELS[props.state]);
</script>

<template>
  <span
    class="review-badge"
    :class="`review-badge--${props.state}`"
    data-review-badge
  >
    <span class="review-badge__status">{{ label }}</span>
    <time
      v-if="props.showDate"
      class="review-badge__date"
      :datetime="props.lastVerified"
    >
      核验日期 {{ props.lastVerified }}
    </time>
  </span>
</template>
