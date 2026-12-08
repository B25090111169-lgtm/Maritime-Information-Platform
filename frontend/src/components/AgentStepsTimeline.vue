<script setup lang="ts">
// 对话模式的检索轨迹：把本轮调用过的工具、新增与累计条目数如实列出，
// 让用户看到结论是基于哪几次知识库检索，而不是凭空生成。
import { computed } from "vue";
import type { AgentStep } from "@/api/types";

const props = defineProps<{
  steps: AgentStep[];
}>();

const TOOL_LABELS: Record<string, string> = {
  search_entries: "按国家检索知识库",
  get_entry: "读取条目原文",
  ask_user: "需要补充条件",
  plan: "检索规划",
};

function label(step: AgentStep): string {
  return TOOL_LABELS[step.tool] ?? `未支持的工具（${step.tool}）`;
}

function detail(step: AgentStep): string {
  if (step.note) return step.note;
  return `新增 ${step.added} 条 · 台账 ${step.total} 条`;
}

const hasSteps = computed(() => props.steps.length > 0);
</script>

<template>
  <section
    v-if="hasSteps"
    class="agent-steps"
    data-agent-steps
    aria-labelledby="agent-steps-heading"
  >
    <h3
      id="agent-steps-heading"
      class="agent-steps__heading"
    >
      本轮检索轨迹
    </h3>
    <ol class="agent-steps__list">
      <li
        v-for="step in props.steps"
        :key="step.index"
        class="agent-steps__item"
        data-agent-step
      >
        <span class="agent-steps__index">{{ step.index }}</span>
        <span class="agent-steps__label">{{ label(step) }}</span>
        <span class="agent-steps__detail metadata">{{ detail(step) }}</span>
      </li>
    </ol>
  </section>
</template>
