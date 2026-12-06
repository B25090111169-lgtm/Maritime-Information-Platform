<script setup lang="ts">
// 装运前检查清单：按顺序呈现动作、责任方、所需单证、未满足影响与原文依据；
// “已准备”勾选仅保存在组件内存态，绝不写入 localStorage/sessionStorage，且明确提示仅代表用户自述。
import { ref, watch } from "vue";
import type { ChecklistItem, ChecklistRequirementType } from "@/api/types";
import AssistantCitationList from "@/components/AssistantCitationList.vue";
import { formatCountry } from "@/composables/useCatalog";

const props = defineProps<{
  items: ChecklistItem[];
}>();

const checkedOrders = ref<Record<number, boolean>>({});

watch(
  () => props.items,
  () => {
    checkedOrders.value = {};
  },
);

const REQUIREMENT_LABELS: Record<ChecklistRequirementType, string> = {
  official_required: "官方明确要求",
  conditional: "仅特定条件适用",
  recommended_verify: "助手建议核实",
};
</script>

<template>
  <section
    v-if="props.items.length > 0"
    class="assistant-section"
    data-assistant-checklist
    aria-labelledby="assistant-checklist-heading"
  >
    <p class="eyebrow">
      出货准备
    </p>
    <h2 id="assistant-checklist-heading">
      装运前自查清单
    </h2>

    <div
      class="review-notice"
      data-checklist-notice
      role="note"
    >
      <p>
        仅代表用户自述，不等于机构已受理或已签发（勾选状态仅保留在当前页面内存中，刷新或重新计算后重置）。
      </p>
    </div>

    <ol class="assistant-checklist__list">
      <li
        v-for="item in props.items"
        :key="item.order"
        class="assistant-card assistant-checklist__item"
        :class="{ 'is-checked': Boolean(checkedOrders[item.order]) }"
        data-checklist-item
      >
        <div class="assistant-checklist__top">
          <label class="assistant-checklist__check">
            <input
              v-model="checkedOrders[item.order]"
              type="checkbox"
              :name="`checklist-order-${item.order}`"
            >
            <span>已准备</span>
          </label>
          <span class="step-number">第 {{ item.order }} 项</span>
          <span
            class="requirement-badge"
            :class="`requirement-badge--${item.requirement_type}`"
          >
            {{ REQUIREMENT_LABELS[item.requirement_type] }}
          </span>
          <span class="assistant-pill">{{ formatCountry(item.country_code) }}</span>
        </div>

        <h3 class="assistant-checklist__action">
          {{ item.action }}
        </h3>

        <dl class="assistant-checklist__details">
          <div>
            <dt>责任方</dt>
            <dd>{{ item.owner }}</dd>
          </div>
          <div>
            <dt>所需单证 / 材料</dt>
            <dd>{{ item.evidence_needed }}</dd>
          </div>
          <div>
            <dt>未满足影响</dt>
            <dd>{{ item.blocks_next_step }}</dd>
          </div>
        </dl>

        <AssistantCitationList :citations="item.citations" />
      </li>
    </ol>
  </section>
</template>
