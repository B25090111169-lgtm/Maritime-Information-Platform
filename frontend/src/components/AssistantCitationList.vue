<script setup lang="ts">
// 原文证据卡列表：默认折叠，按需就地展开；展示引文、三类分离日期、复核状态与未能直接复核提示。
// 所有模型或后端文本只通过 Vue 插值渲染，绝不使用 v-html；外链经安全协议校验后才绑定 :href。
import { computed, ref, watch } from "vue";
import type { DecisionCitation } from "@/api/types";
import ReviewBadge from "@/components/ReviewBadge.vue";
import { isSafeExternalUrl } from "@/composables/markdown";
import { UNDATED } from "@/composables/review";
import { formatCountry } from "@/composables/useCatalog";

const props = withDefaults(
  defineProps<{
    citations: DecisionCitation[];
    compact?: boolean;
    /** 默认直接列出的依据条数；其余折叠在“显示其余 N 条”按钮后，避免同一来源的多段引文刷屏。 */
    initialVisible?: number;
  }>(),
  { compact: false, initialVisible: 3 },
);

const openMap = ref<Record<number, boolean>>({});
const showAll = ref(false);

watch(
  () => props.citations,
  () => {
    openMap.value = {};
    showAll.value = false;
  },
);

const limit = computed(() => Math.max(1, props.initialVisible));
const hiddenCount = computed(() => Math.max(0, props.citations.length - limit.value));
const visibleCitations = computed(() =>
  showAll.value ? props.citations : props.citations.slice(0, limit.value),
);
const sourceCount = computed(
  () => new Set(props.citations.map((c) => `${c.publisher}|${c.title}`)).size,
);

// 折叠行里附一小段原文预览，让同一来源标题下的多段引文可以区分。
function quotePreview(quote: string): string {
  const flat = quote
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/[*_`#|]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return flat.length > 42 ? `${flat.slice(0, 42)}…` : flat;
}

function isOpen(index: number): boolean {
  return Boolean(openMap.value[index]);
}

function toggle(index: number): void {
  openMap.value = {
    ...openMap.value,
    [index]: !openMap.value[index],
  };
}
</script>

<template>
  <div
    v-if="props.citations.length > 0"
    class="assistant-citations"
    :class="{ 'assistant-citations--compact': props.compact }"
  >
    <p
      v-if="props.citations.length > 1"
      class="assistant-citations__summary metadata"
      data-citations-summary
    >
      原文依据 {{ props.citations.length }} 段，来自 {{ sourceCount }} 份来源
    </p>
    <div
      v-for="(citation, index) in visibleCitations"
      :key="`${citation.entry_slug}-${citation.source_id}-${index}`"
      class="assistant-citation-item"
    >
      <div class="assistant-citation-item__row">
        <button
          type="button"
          class="evidence-toggle"
          data-evidence-toggle
          :aria-expanded="isOpen(index)"
          @click="toggle(index)"
        >
          {{ isOpen(index) ? "收起原文依据" : "展开原文依据" }}
        </button>
        <span class="evidence-toggle__meta">
          {{ citation.publisher }} · {{ citation.title }}
          <span
            v-if="!isOpen(index) && citation.quote"
            class="evidence-toggle__preview"
            data-quote-preview
          >“{{ quotePreview(citation.quote) }}”</span>
        </span>
      </div>

      <article
        v-if="isOpen(index)"
        class="evidence-card"
        data-evidence-card
      >
        <div class="evidence-card__header">
          <div>
            <p class="evidence-card__publisher">
              {{ citation.publisher }} · {{ formatCountry(citation.country_code) }}
            </p>
            <h4 class="evidence-card__title">
              {{ citation.title }}
            </h4>
          </div>
          <ReviewBadge
            :state="citation.review_state"
            :last-verified="citation.last_verified"
            :show-date="false"
          />
        </div>

        <dl class="evidence-card__dates">
          <div>
            <dt>来源发布日期</dt>
            <dd>
              <time
                v-if="citation.published_at"
                :datetime="citation.published_at"
              >{{ citation.published_at }}</time>
              <span v-else>{{ UNDATED }}</span>
            </dd>
          </div>
          <div>
            <dt>条目核验日期</dt>
            <dd>
              <time :datetime="citation.last_verified">{{ citation.last_verified }}</time>
            </dd>
          </div>
          <div>
            <dt>规则生效日期</dt>
            <dd>
              <time
                v-if="citation.effective_from"
                :datetime="citation.effective_from"
              >{{ citation.effective_from }}</time>
              <span v-else>生效日期未注明</span>
            </dd>
          </div>
        </dl>

        <blockquote class="evidence-card__quote">
          <span class="source-list__quote-label">原文引用</span>
          <p>{{ citation.quote }}</p>
        </blockquote>

        <p
          v-if="citation.unverified_source_note"
          class="review-notice"
          data-unverified-note
          role="note"
        >
          {{ citation.unverified_source_note }}
        </p>

        <div class="evidence-card__links">
          <RouterLink :to="`/e/${citation.entry_slug}/`">
            查看站内条目：{{ citation.entry_title }}
          </RouterLink>
          <a
            v-if="isSafeExternalUrl(citation.url)"
            :href="citation.url"
            target="_blank"
            rel="noopener noreferrer"
          >
            查看原文出处
            <span class="visually-hidden">（在新标签页打开）</span>
          </a>
          <span
            v-else
            class="metadata"
            data-unsafe-url
          >
            原文链接未通过安全协议校验（{{ citation.url }}）
          </span>
        </div>
      </article>
    </div>
    <button
      v-if="hiddenCount > 0"
      type="button"
      class="assistant-citations__more"
      data-citations-more
      :aria-expanded="showAll"
      @click="showAll = !showAll"
    >
      {{ showAll ? "收起多余依据" : `显示其余 ${hiddenCount} 段原文依据` }}
    </button>
  </div>
</template>
