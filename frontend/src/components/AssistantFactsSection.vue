<script setup lang="ts">
// 依据事实清单：逐条展示国别归属、复核提醒、事实陈述及就地可展开原文依据。
import type { DecisionFact } from "@/api/types";
import AssistantCitationList from "@/components/AssistantCitationList.vue";
import { formatCountry } from "@/composables/useCatalog";

const props = defineProps<{
  facts: DecisionFact[];
}>();
</script>

<template>
  <section
    v-if="props.facts.length > 0"
    class="assistant-section"
    data-assistant-facts
    aria-labelledby="assistant-facts-heading"
  >
    <p class="eyebrow">
      原文依据
    </p>
    <h2 id="assistant-facts-heading">
      核心合规事实与原文依据
    </h2>
    <ol class="assistant-facts-list">
      <li
        v-for="(fact, index) in props.facts"
        :key="`${fact.country_code}-${index}`"
        class="assistant-card"
        data-assistant-fact
      >
        <div class="assistant-fact__header">
          <span class="assistant-pill">{{ formatCountry(fact.country_code) }}</span>
        </div>
        <p class="assistant-fact__statement">
          {{ fact.statement }}
        </p>
        <p
          v-if="fact.review_warning"
          class="review-notice"
          role="note"
        >
          {{ fact.review_warning }}
        </p>
        <AssistantCitationList :citations="fact.citations" />
      </li>
    </ol>
  </section>
</template>
