<script setup lang="ts">
// 决策总览：状态/降级提示、首屏核心建议、已知条件（用户自述 vs 规则识别）、
// 最多 2 个待确认问题与快捷补充按钮、适用范围与免责声明。
import { computed } from "vue";
import type { DecisionAssistantData, DegradedReason } from "@/api/types";

const props = defineProps<{
  data: DecisionAssistantData;
}>();

const emit = defineEmits<{
  jumpToCondition: [key: string];
}>();

const DEGRADED_REASON_TEXT: Record<DegradedReason, string> = {
  missing_api_key: "当前未配置模型密钥，已降级为纯检索模式；以下仅展示命中原文与规则整理结果。",
  llm_timeout: "模型调用超时，已降级为纯检索模式；以下仅展示命中原文与规则整理结果。",
  llm_upstream_error: "外部模型接口暂不可用，已降级为纯检索模式；以下仅展示命中原文与规则整理结果。",
  invalid_model_output: "模型返回格式未通过服务端校验，已降级为纯检索模式。",
  citation_validation_failed: "模型引文未通过核验（可能存在跨国错配或未命中来源），已拦截并降级为纯检索模式。",
};

const bannerInfo = computed(() => {
  const { status, degraded_reason: reason } = props.data;
  if (status === "retrieval_only") {
    return {
      variant: "degraded",
      title: "纯检索降级模式",
      text: reason
        ? DEGRADED_REASON_TEXT[reason]
        : "当前处于纯检索模式，以下仅展示命中原文与规则整理结果。",
    };
  }
  if (status === "insufficient_evidence") {
    return {
      variant: "insufficient",
      title: "知识库依据不足",
      text: "当前知识库未覆盖该问题或缺乏有效依据，系统不会补充或猜测未核实结论。",
    };
  }
  if (status === "needs_clarification") {
    return {
      variant: "clarify",
      title: "需要补充关键条件",
      text: "缺少决定适用的关键条件，请先查看下方待确认问题并补充条件后重新计算。",
    };
  }
  return {
    variant: "answered",
    title: "结构化核验建议",
    text: "以下建议基于站内已公开核验条目生成，请结合原文依据确认具体办理要求。",
  };
});

const visibleQuestions = computed(() => props.data.open_questions.slice(0, 2));
</script>

<template>
  <section
    class="assistant-overview"
    aria-labelledby="assistant-overview-heading"
  >
    <div
      class="assistant-banner"
      :class="`assistant-banner--${bannerInfo.variant}`"
      :data-status-banner="props.data.status"
      role="status"
    >
      <p class="assistant-banner__title">
        {{ bannerInfo.title }}
      </p>
      <p>{{ bannerInfo.text }}</p>
    </div>

    <article
      class="assistant-headline-card"
      data-headline-recommendation
    >
      <p class="eyebrow">
        首屏操作建议
      </p>
      <h2 id="assistant-overview-heading">
        {{ props.data.headline_recommendation }}
      </h2>
    </article>

    <div
      v-if="props.data.known_conditions.length > 0"
      class="assistant-card"
      data-known-conditions
    >
      <h3>已识别业务条件</h3>
      <ul class="assistant-condition-tags">
        <li
          v-for="item in props.data.known_conditions"
          :key="`${item.key}-${item.source}`"
        >
          <span class="assistant-condition-tags__label">{{ item.label }}：</span>
          <span class="assistant-condition-tags__value">{{ item.value }}</span>
          <span
            class="condition-badge"
            :class="`condition-badge--${item.source}`"
          >
            {{ item.source === "user" ? "用户自述" : "规则识别" }}
          </span>
        </li>
      </ul>
    </div>

    <div
      v-if="visibleQuestions.length > 0"
      class="assistant-card assistant-open-questions"
      data-open-questions
    >
      <h3>待确认问题（最多 2 项）</h3>
      <ol class="assistant-question-list">
        <li
          v-for="question in visibleQuestions"
          :key="question.key"
        >
          <div class="assistant-question-list__content">
            <p class="assistant-question-list__title">
              {{ question.question }}
            </p>
            <p class="field-hint">
              影响说明：{{ question.why_it_matters }}
            </p>
          </div>
          <button
            type="button"
            class="assistant-btn-secondary"
            data-jump-condition
            @click="emit('jumpToCondition', question.key)"
          >
            去补充条件
          </button>
        </li>
      </ol>
    </div>

    <div
      class="assistant-card assistant-scope"
      data-applicability-scope
    >
      <h3>适用范围与核验边界</h3>
      <p>{{ props.data.applicability_scope.summary }}</p>

      <div
        v-if="props.data.applicability_scope.countries.length > 0"
        class="assistant-scope__countries"
      >
        <span class="assistant-scope__label">涉及国别：</span>
        <span
          v-for="country in props.data.applicability_scope.countries"
          :key="country.code"
          class="assistant-pill"
        >
          {{ country.name }} ({{ country.code }})
        </span>
      </div>

      <div
        v-if="props.data.applicability_scope.transit_notes.length > 0"
        class="assistant-scope__group"
      >
        <h4>过境与目的国说明</h4>
        <ul>
          <li
            v-for="(note, idx) in props.data.applicability_scope.transit_notes"
            :key="idx"
          >
            {{ note }}
          </li>
        </ul>
      </div>

      <div
        v-if="props.data.applicability_scope.review_warnings.length > 0"
        class="assistant-scope__group review-notice"
        role="note"
      >
        <h4>时效与复核提醒</h4>
        <ul>
          <li
            v-for="(warning, idx) in props.data.applicability_scope.review_warnings"
            :key="idx"
          >
            {{ warning }}
          </li>
        </ul>
      </div>

      <div
        v-if="props.data.applicability_scope.source_limitations.length > 0"
        class="assistant-scope__group review-notice"
        data-source-limitations
        role="note"
      >
        <h4>来源核验限制（未能直接复核）</h4>
        <ul>
          <li
            v-for="(item, idx) in props.data.applicability_scope.source_limitations"
            :key="idx"
          >
            {{ item }}
          </li>
        </ul>
      </div>

      <div
        v-if="props.data.applicability_scope.boundaries.length > 0"
        class="assistant-scope__group"
        data-scope-boundaries
      >
        <h4>能力边界与不支持事项</h4>
        <ul>
          <li
            v-for="(boundary, idx) in props.data.applicability_scope.boundaries"
            :key="idx"
          >
            {{ boundary }}
          </li>
        </ul>
      </div>
    </div>

    <p
      class="entry-meta-note assistant-meta-line"
      data-decision-meta
    >
      请求编号：{{ props.data.meta.request_id }} · 命中候选条目：{{ props.data.meta.candidate_count }} 条 ·
      {{ props.data.meta.llm_used ? "模型辅助整理（引文已核验）" : "纯规则与知识库检索" }}
      <br>
      {{ props.data.meta.disclaimer }}
    </p>
  </section>
</template>
