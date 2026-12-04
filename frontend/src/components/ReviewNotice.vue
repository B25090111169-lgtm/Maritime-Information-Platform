<script setup lang="ts">
// 失效与待复核的文字说明：待复核不等于失效，失效条目保留供历史追溯。
import type { ReviewState } from "@/api/types";

const props = defineProps<{ state: ReviewState; reviewDueDate: string }>();
</script>

<template>
  <p
    v-if="props.state === 'expired'"
    class="entry-meta-note"
    data-review-notice="expired"
  >
    此条目已标记为「已失效」，仅保留供历史追溯，不应作为现行结论使用。
  </p>
  <p
    v-else-if="props.state === 'due'"
    class="entry-meta-note"
    data-review-notice="due"
  >
    此条目已到复核时点（应复核日期 {{ props.reviewDueDate }}），内容未必反映最新要求；状态为待复核，并非失效。
  </p>
</template>
