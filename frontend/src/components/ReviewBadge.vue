<script setup lang="ts">
// 复核状态徽标：文字 + 颜色双重区分，状态由后端统一业务时钟计算。
// showDate 必须显式默认为 true：Vue 会把缺省的 Boolean prop 转成 false。
import { computed } from "vue";
import type { ReviewState } from "@/api/types";
import AppIcon, { type IconName } from "@/components/AppIcon.vue";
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
// 状态不只靠颜色：已核验用对勾，待复核 / 草稿用时钟，已失效用警示三角
const icon = computed<IconName>(() =>
  props.state === "current" ? "check" : props.state === "expired" ? "triangle-alert" : "clock",
);
</script>

<template>
  <span
    class="review-badge"
    :class="`review-badge--${props.state}`"
    data-review-badge
  >
    <span class="review-badge__status">
      <AppIcon
        :name="icon"
        :size="16"
      />
      {{ label }}
    </span>
    <time
      v-if="props.showDate"
      class="review-badge__date"
      :datetime="props.lastVerified"
    >
      核验日期 {{ props.lastVerified }}
    </time>
  </span>
</template>
