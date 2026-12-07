<script setup lang="ts">
// 各国核心管控卡：监管机构与制度、2～4 行要点（每行链接到对应条目）、相关港口。
// 整张卡点进国别页；行内条目和港口链接浮在卡片链接之上，可单独点击。
// 需要留意近期变化的国家加 is-attention：卡片顶边一条橙色细线。
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import type { CountryControl, PortCard } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import RiskText from "@/components/RiskText.vue";

const props = defineProps<{
  controls: CountryControl[];
  ports?: PortCard[] | null;
  /** 横向滚动（首页，所有宽度），配左右翻页按钮；默认按网格排列（国别总览页） */
  scroll?: boolean;
}>();

// 横向滚动：左右按钮按一屏宽翻页，滚到头的一侧按钮置灰
const scroller = ref<HTMLElement | null>(null);
const atStart = ref(true);
const atEnd = ref(false);

function updateEdges() {
  const el = scroller.value;
  if (!el) return;
  atStart.value = el.scrollLeft <= 4;
  atEnd.value = el.scrollLeft + el.clientWidth >= el.scrollWidth - 4;
}

function page(direction: 1 | -1) {
  const el = scroller.value;
  if (!el) return;
  el.scrollBy({ left: direction * el.clientWidth * 0.9, behavior: "smooth" });
}

let ro: ResizeObserver | null = null;
onMounted(() => {
  if (!props.scroll) return;
  updateEdges();
  if ("ResizeObserver" in window) {
    ro = new ResizeObserver(updateEdges);
    if (scroller.value) ro.observe(scroller.value);
  }
});
onBeforeUnmount(() => ro?.disconnect());

const portNames = computed(
  () => new Map((props.ports ?? []).map((port) => [port.slug, port.name])),
);
</script>

<template>
  <ul
    ref="scroller"
    class="control-cards"
    :class="{ 'control-cards--scroll': props.scroll }"
    data-control-cards
    @scroll.passive="updateEdges"
  >
    <li
      v-for="country in props.controls"
      :key="country.code"
      class="control-card"
      :class="{ 'is-attention': country.attention }"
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
        <RiskText :text="country.regulator" />
      </p>
      <dl class="control-card__rows">
        <div
          v-for="row in country.controls"
          :key="row.label"
          :class="{ 'is-attention': row.label === '注意' }"
          :data-risk-high="row.label === '注意' ? '' : undefined"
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
  <div
    v-if="props.scroll"
    class="control-scroller__nav"
  >
    <button
      type="button"
      class="control-scroller__btn"
      :disabled="atStart"
      aria-label="上一组国家"
      data-control-prev
      @click="page(-1)"
    >
      <AppIcon
        name="chevron-right"
        :size="20"
        class="control-scroller__prev-icon"
      />
    </button>
    <button
      type="button"
      class="control-scroller__btn"
      :disabled="atEnd"
      aria-label="下一组国家"
      data-control-next
      @click="page(1)"
    >
      <AppIcon
        name="chevron-right"
        :size="20"
      />
    </button>
  </div>
</template>
