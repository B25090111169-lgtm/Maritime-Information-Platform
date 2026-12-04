<script setup lang="ts">
// 分页：展示真实总数，越过最后一页不伪造数据。
import { computed } from "vue";

const props = defineProps<{ page: number; pageSize: number; total: number }>();
const emit = defineEmits<{ change: [page: number] }>();

const lastPage = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)));
</script>

<template>
  <nav
    v-if="props.total > props.pageSize"
    class="pagination"
    aria-label="分页"
  >
    <button
      type="button"
      :disabled="props.page <= 1"
      @click="emit('change', props.page - 1)"
    >
      上一页
    </button>
    <span
      class="pagination__status"
      aria-live="polite"
    >
      第 {{ props.page }} / {{ lastPage }} 页，共 {{ props.total }} 条
    </span>
    <button
      type="button"
      :disabled="props.page >= lastPage"
      @click="emit('change', props.page + 1)"
    >
      下一页
    </button>
  </nav>
</template>
