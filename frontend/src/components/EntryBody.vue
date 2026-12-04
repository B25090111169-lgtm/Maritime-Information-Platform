<script setup lang="ts">
// 正文 Markdown：支持列表、表格、引用、链接；禁用原始 HTML 并经 DOMPurify 净化。
import { computed, onMounted, ref, watch } from "vue";
import { hardenExternalLinks, renderMarkdown } from "@/composables/markdown";

const props = defineProps<{ bodyMd: string }>();
const container = ref<HTMLElement | null>(null);
const html = computed(() => renderMarkdown(props.bodyMd));

function harden(): void {
  hardenExternalLinks(container.value);
}

onMounted(harden);
watch(html, () => window.setTimeout(harden, 0));
</script>

<template>
  <!-- eslint-disable vue/no-v-html -->
  <div
    ref="container"
    class="entry-body entry-body__scroll"
    data-entry-body
    v-html="html"
  />
</template>
