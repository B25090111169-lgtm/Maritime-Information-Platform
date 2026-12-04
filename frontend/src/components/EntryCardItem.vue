<script setup lang="ts">
// 核验登记簿一行：事项与摘要、国别、分类、行业、核验日期、状态。
import type { EntryCard } from "@/api/types";
import ReviewBadge from "./ReviewBadge.vue";

const props = defineProps<{ entry: EntryCard }>();
</script>

<template>
  <article
    class="entry-card"
    data-entry-card
  >
    <RouterLink
      class="entry-card__link"
      :to="`/e/${props.entry.slug}/`"
    >
      <div class="entry-card__title">
        <h2>{{ props.entry.title }}</h2>
        <p>{{ props.entry.summary }}</p>
      </div>
      <div class="entry-card__field entry-card__country">
        <span class="entry-card__label">国别</span>
        <span class="metadata">{{ props.entry.countries.join(" / ") }}</span>
      </div>
      <div class="entry-card__field entry-card__category">
        <span class="entry-card__label">分类</span>
        <span class="metadata">{{ props.entry.category.name }}</span>
      </div>
      <div class="entry-card__field entry-card__industry">
        <span class="entry-card__label">行业</span>
        <span class="metadata">{{ props.entry.industries.join(" / ") }}</span>
      </div>
      <div class="entry-card__field entry-card__date">
        <span class="entry-card__label">核验日期</span>
        <time
          class="metadata"
          :datetime="props.entry.last_verified"
        >
          {{ props.entry.last_verified }}
        </time>
      </div>
      <div class="entry-card__field entry-card__status">
        <span class="entry-card__label">核验状态</span>
        <ReviewBadge
          :state="props.entry.review_state"
          :last-verified="props.entry.last_verified"
          :show-date="false"
        />
      </div>
    </RouterLink>
  </article>
</template>
