<script setup lang="ts">
// 双国对比表：固定 5 维度横向比较，保留“资料不足 / 未能直接复核 / 官方来源未说明”语义，并支持单元格原文展开。
import { computed } from "vue";
import type { ComparisonCellStatus, ComparisonRow } from "@/api/types";
import AssistantCitationList from "@/components/AssistantCitationList.vue";

const props = defineProps<{
  rows: ComparisonRow[];
}>();

const columns = computed(() => props.rows[0]?.cells ?? []);

const STATUS_LABELS: Record<ComparisonCellStatus, string> = {
  supported: "有原文依据",
  insufficient_data: "资料不足",
  unverified_source: "未能直接复核",
  due_review: "待复核",
};
</script>

<template>
  <section
    v-if="props.rows.length > 0"
    class="assistant-section"
    data-assistant-compare
    aria-labelledby="assistant-compare-heading"
  >
    <p class="eyebrow">
      国别对比
    </p>
    <h2 id="assistant-compare-heading">
      双国合规与准入对比
    </h2>

    <div
      class="assistant-compare__scroll"
      tabindex="0"
      role="region"
      aria-labelledby="assistant-compare-heading"
    >
      <table class="assistant-compare__table">
        <caption class="visually-hidden">
          双国合规与装运前要求五维对比表
        </caption>
        <thead>
          <tr>
            <th scope="col">
              对比维度
            </th>
            <th
              v-for="col in columns"
              :key="col.country_code"
              scope="col"
            >
              {{ col.country_name }} ({{ col.country_code }})
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in props.rows"
            :key="row.dimension"
            :data-compare-dimension="row.dimension"
          >
            <th scope="row">
              {{ row.dimension }}
            </th>
            <td
              v-for="cell in row.cells"
              :key="`${row.dimension}-${cell.country_code}`"
              :data-compare-cell="cell.country_code"
            >
              <div class="compare-cell__header">
                <span
                  class="compare-status-badge"
                  :class="`compare-status-badge--${cell.status}`"
                >
                  {{ STATUS_LABELS[cell.status] }}
                </span>
              </div>
              <p class="compare-cell__summary">
                {{ cell.summary || (cell.status === "insufficient_data" ? "资料不足" : "官方来源未说明") }}
              </p>
              <AssistantCitationList
                :citations="cell.citations"
                compact
              />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
