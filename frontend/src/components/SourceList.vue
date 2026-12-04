<script setup lang="ts">
// 来源清单：发布方、标题、HTTPS 原文地址、原文引用与发布日期；同链接不同引文分别显示。
import type { SourceRecord, SourceRecordWithEntry } from "@/api/types";
import { UNDATED } from "@/composables/review";

const props = defineProps<{
  sources: (SourceRecord | SourceRecordWithEntry)[];
  showEntry?: boolean;
}>();

function entryTitle(source: SourceRecord | SourceRecordWithEntry): string | null {
  return "entry_title" in source ? source.entry_title : null;
}
</script>

<template>
  <ol class="source-list">
    <li
      v-for="source in props.sources"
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
        <span class="source-list__quote-label">原文引用</span>
        <p>{{ source.quote }}</p>
      </blockquote>
    </li>
  </ol>
</template>
