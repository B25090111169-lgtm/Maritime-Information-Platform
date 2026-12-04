<script setup lang="ts">
// 来源清单：发布方、标题、HTTPS 原文地址、原文引用与发布日期；同链接不同引文分别显示。
import AppIcon from "@/components/AppIcon.vue";
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import type { SourceRecord, SourceRecordWithEntry } from "@/api/types";
import { UNDATED } from "@/composables/review";

const props = defineProps<{
  sources: (SourceRecord | SourceRecordWithEntry)[];
  showEntry?: boolean;
  /** 先显示几条，其余折叠到“显示全部”按钮后；不传则全部显示 */
  initialCount?: number;
}>();

const showAll = ref(false);
const hiddenCount = computed(() =>
  props.initialCount && !showAll.value
    ? Math.max(0, props.sources.length - props.initialCount)
    : 0,
);

function isCollapsed(index: number): boolean {
  return hiddenCount.value > 0 && index >= (props.initialCount ?? 0);
}

async function revealAll() {
  showAll.value = true;
  await nextTick();
  measure();
}

// 长引文默认只露出前三行，点“展开原文”再看全部；只有真的被截断时才显示按钮（随屏宽重新测量）
const expanded = reactive(new Set<number>());
const truncated = reactive(new Set<number>());
const listEl = ref<HTMLElement | null>(null);

function measure() {
  listEl.value?.querySelectorAll<HTMLElement>("[data-quote-id]").forEach((el) => {
    const id = Number(el.dataset.quoteId);
    if (expanded.has(id)) return;
    if (el.scrollHeight > el.clientHeight + 1) truncated.add(id);
    else truncated.delete(id);
  });
}

function isFolded(id: number): boolean {
  return !expanded.has(id);
}

function toggle(id: number) {
  if (expanded.has(id)) expanded.delete(id);
  else expanded.add(id);
}

let resizeTimer: ReturnType<typeof setTimeout> | undefined;
function onResize() {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(measure, 150);
}

onMounted(() => {
  measure();
  window.addEventListener("resize", onResize);
});
onBeforeUnmount(() => {
  window.removeEventListener("resize", onResize);
  clearTimeout(resizeTimer);
});
watch(
  () => props.sources,
  async () => {
    expanded.clear();
    showAll.value = false;
    await nextTick();
    measure();
  },
);

function entryTitle(source: SourceRecord | SourceRecordWithEntry): string | null {
  return "entry_title" in source ? source.entry_title : null;
}
</script>

<template>
  <ol
    ref="listEl"
    class="source-list"
  >
    <li
      v-for="(source, index) in props.sources"
      v-show="!isCollapsed(index)"
      :key="source.id"
      data-source-record
    >
      <div class="source-list__heading">
        <div>
          <p class="source-list__publisher">
            {{ source.publisher }}
          </p>
          <a
            :href="source.url"
            target="_blank"
            rel="noopener noreferrer"
          >
            {{ source.title }}
            <AppIcon
              class="source-list__external"
              name="external-link"
              :size="16"
            />
            <span class="visually-hidden">（在新标签页打开原文）</span>
          </a>
        </div>
        <time
          v-if="source.published_at"
          class="metadata"
          :datetime="source.published_at"
        >
          {{ source.published_at }}
        </time>
        <span
          v-else
          class="metadata"
        >{{ UNDATED }}</span>
      </div>
      <p v-if="props.showEntry && entryTitle(source)">
        关联条目：
        <RouterLink :to="`/e/${source.entry_slug}/`">
          {{ entryTitle(source) }}
        </RouterLink>
      </p>
      <blockquote>
        <span class="source-list__quote-label">
          <AppIcon
            name="quote"
            :size="16"
          />
          原文引用
        </span>
        <p
          :id="`quote-${source.id}`"
          :data-quote-id="source.id"
          :class="{ 'is-folded': isFolded(source.id) }"
        >
          {{ source.quote }}
        </p>
        <button
          v-if="truncated.has(source.id)"
          type="button"
          class="source-list__toggle"
          :aria-expanded="expanded.has(source.id)"
          :aria-controls="`quote-${source.id}`"
          @click="toggle(source.id)"
        >
          {{ expanded.has(source.id) ? "收起" : "展开原文" }}
          <AppIcon
            class="source-list__toggle-icon"
            :class="{ 'is-open': expanded.has(source.id) }"
            name="chevron-down"
            :size="16"
          />
        </button>
      </blockquote>
    </li>
  </ol>
  <button
    v-if="hiddenCount > 0"
    type="button"
    class="button-secondary source-list__more"
    @click="revealAll"
  >
    显示其余 {{ hiddenCount }} 条来源
  </button>
</template>
