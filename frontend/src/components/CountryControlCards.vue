<script setup lang="ts">
// 各国核心管控卡：监管机构与制度、2～4 行要点（每行链接到对应条目）、相关港口。
// 整张卡点进国别页；行内条目和港口链接浮在卡片链接之上，可单独点击。
// 只有需要留意近期变化的国家加 ember 角光（每张卡至多一处角光）。
import { computed } from "vue";
import type { CountryControl, PortCard } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";

const props = defineProps<{
  controls: CountryControl[];
  ports?: PortCard[] | null;
  /** 手机上横向滑动（首页）；默认在窄屏单列排列（国别总览页） */
  scroll?: boolean;
}>();

const portNames = computed(
  () => new Map((props.ports ?? []).map((port) => [port.slug, port.name])),
);
</script>

<template>
  <ul
    class="control-cards"
    :class="{ 'control-cards--scroll': props.scroll }"
    data-control-cards
  >
    <li
      v-for="country in props.controls"
      :key="country.code"
      class="control-card"
      :class="{ 'glow glow--ember': country.attention }"
      :data-control-card="country.code"
    >
      <div class="control-card__head">
        <h3 class="control-card__name">
          <RouterLink
            class="control-card__link"
            :to="`/country/${country.code}/`"
          >
            {{ country.name }}
          </RouterLink>
        </h3>
        <span class="control-card__code">{{ country.code }}</span>
        <span class="control-card__mode">{{ country.mode }}</span>
      </div>
      <p class="control-card__regulator">
        {{ country.regulator }}
      </p>
      <dl class="control-card__rows">
        <div
          v-for="row in country.controls"
          :key="row.label"
          :class="{ 'is-attention': row.label === '注意' }"
        >
          <dt>{{ row.label }}</dt>
          <dd>
            <RouterLink
              class="control-card__inner-link"
              :to="`/e/${row.entry_slug}/`"
              :title="row.entry_title"
            >
              {{ row.text }}
            </RouterLink>
          </dd>
        </div>
        <div v-if="country.ports.length > 0 && portNames.size > 0">
          <dt>港口</dt>
          <dd>
            <template
              v-for="(slug, index) in country.ports"
              :key="slug"
            >
              <span
                v-if="index > 0"
                aria-hidden="true"
              > · </span>
              <RouterLink
                class="control-card__inner-link"
                :to="`/port/${slug}/`"
              >
                {{ portNames.get(slug) ?? slug }}
              </RouterLink>
            </template>
          </dd>
        </div>
      </dl>
      <p class="control-card__foot">
        <span>{{ country.entry_count }} 条条目<template v-if="country.last_verified"> · 核验 {{ country.last_verified }}</template></span>
        <AppIcon
          name="arrow-right"
          :size="16"
        />
      </p>
    </li>
  </ul>
</template>
