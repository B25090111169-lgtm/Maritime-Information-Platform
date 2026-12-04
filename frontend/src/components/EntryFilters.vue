<script setup lang="ts">
// 五种筛选器：国别、行业、适用对象、费用类型、核验时间，多条件 AND。
// 选择值写入 URL；清除筛选回到当前作用域（搜索页保留 q）。
import AppIcon from "@/components/AppIcon.vue";
import { computed } from "vue";
import type { Facets } from "@/api/types";
import { COST_OPTIONS, UPDATED_OPTIONS } from "@/composables/review";

const props = defineProps<{
  facets: Facets;
  selected: {
    country?: string | null;
    industry?: string | null;
    audience?: string | null;
    cost?: string | null;
    updated?: string | null;
  };
  legend?: string;
}>();

const emit = defineEmits<{
  change: [field: "country" | "industry" | "audience" | "cost" | "updated", value: string];
  clear: [];
}>();

const activeCount = computed(() => {
  let count = 0;
  if (props.selected.country) count += 1;
  if (props.selected.industry) count += 1;
  if (props.selected.audience) count += 1;
  if (props.selected.cost) count += 1;
  if (props.selected.updated && props.selected.updated !== "all") count += 1;
  return count;
});

const hasActive = computed(() => activeCount.value > 0);

function onChange(
  field: "country" | "industry" | "audience" | "cost" | "updated",
  event: Event,
): void {
  emit("change", field, (event.target as HTMLSelectElement).value);
}
</script>

<template>
  <aside
    class="catalog-filters"
    :aria-label="props.legend ?? '条目筛选'"
  >
    <details :open="hasActive">
      <summary>
        <span class="catalog-filters__title">筛选条目</span>
        <span
          v-if="activeCount > 0"
          class="filter-badge"
          data-filter-count
        >已选 {{ activeCount }} 项</span>
        <AppIcon
          class="catalog-filters__chevron"
          name="chevron-down"
          :size="20"
        />
      </summary>
      <div class="filter-form">
        <label>
          国别
          <select
            name="country"
            :value="props.selected.country ?? ''"
            @change="onChange('country', $event)"
          >
            <option value="">全部国别</option>
            <option
              v-for="code in props.facets.countries"
              :key="code"
              :value="code"
            >
              {{ code }}
            </option>
          </select>
        </label>
        <label>
          行业
          <select
            name="industry"
            :value="props.selected.industry ?? ''"
            @change="onChange('industry', $event)"
          >
            <option value="">全部行业</option>
            <option
              v-for="item in props.facets.industries"
              :key="item"
              :value="item"
            >
              {{ item }}
            </option>
          </select>
        </label>
        <label>
          适用对象
          <select
            name="audience"
            :value="props.selected.audience ?? ''"
            @change="onChange('audience', $event)"
          >
            <option value="">全部对象</option>
            <option
              v-for="item in props.facets.audiences"
              :key="item"
              :value="item"
            >
              {{ item }}
            </option>
          </select>
        </label>
        <label>
          费用
          <select
            name="cost"
            :value="props.selected.cost ?? ''"
            @change="onChange('cost', $event)"
          >
            <option value="">全部费用类型</option>
            <option
              v-for="option in COST_OPTIONS"
              :key="option.value"
              :value="option.value"
            >
              {{ option.label }}
            </option>
          </select>
        </label>
        <label>
          核验时间
          <select
            name="updated"
            :value="props.selected.updated ?? 'all'"
            @change="onChange('updated', $event)"
          >
            <option
              v-for="option in UPDATED_OPTIONS"
              :key="option.value"
              :value="option.value"
            >
              {{ option.label }}
            </option>
          </select>
        </label>
        <button
          type="button"
          data-clear-filters
          :disabled="!hasActive"
          @click="emit('clear')"
        >
          清除筛选
        </button>
      </div>
    </details>
  </aside>
</template>
