<script setup lang="ts">
// AI 建材出海决策助手页面：三种模式（单票决策/双国比较/装运前清单）、动态国别目录、
// 示例场景快捷填充、商秘提醒、条件补充重算、结构化结果与可展开原文证据卡。
import { computed, nextTick, onUnmounted, ref } from "vue";
import { AGENT_ENABLED, ApiError, ASSISTANT_AVAILABLE, api } from "@/api/client";
import type {
  AgentMode,
  DecisionAssistantData,
  DecisionConditionsInput,
  DecisionMode,
} from "@/api/types";
import AgentStepsTimeline from "@/components/AgentStepsTimeline.vue";
import AssistantChecklistSection from "@/components/AssistantChecklistSection.vue";
import AssistantCompareTable from "@/components/AssistantCompareTable.vue";
import AssistantConditionsPanel, {
  type ConditionFormState,
} from "@/components/AssistantConditionsPanel.vue";
import AssistantFactsSection from "@/components/AssistantFactsSection.vue";
import AssistantOverview from "@/components/AssistantOverview.vue";
import { useCatalog } from "@/composables/useCatalog";
import { useDecisionAgent } from "@/composables/useDecisionAgent";

const MAX_QUESTION_CHARS = 2000;

const MODE_TABS: Array<{ value: DecisionMode; label: string; desc: string }> = [
  { value: "single", label: "单票决策", desc: "判断单票出货的合规要求、过境归属与装运前风险" },
  { value: "compare", label: "双国比较", desc: "按五个维度对比两个非洲目的国的准入与单证差异" },
  { value: "checklist", label: "装运前清单", desc: "生成按步骤排列的装运前核验与单证准备清单" },
];

const EXAMPLE_PROMPTS: Array<{ mode: DecisionMode; label: string; question: string }> = [
  {
    mode: "single",
    label: "肯尼亚先装船再补证",
    question: "中国出口瓷砖到肯尼亚蒙巴萨，客户要求先装船到港再补证，可以吗？",
  },
  {
    mode: "single",
    label: "经蒙巴萨过境乌干达",
    question: "瓷砖经蒙巴萨到坎帕拉，按哪个国家办？",
  },
  {
    mode: "compare",
    label: "肯尼亚 vs 尼日利亚",
    question: "出口瓷砖到肯尼亚和尼日利亚，合规和装运前要求有什么区别？",
  },
  {
    mode: "checklist",
    label: "乌干达装运前清单",
    question: "准备把瓷砖出货到乌干达，请给出装运前需要准备什么清单？",
  },
  {
    mode: "single",
    label: "蒙巴萨港实时拥堵边界",
    question: "蒙巴萨港目前实时拥堵排队几天？",
  },
];

function createEmptyConditions(): ConditionFormState {
  return {
    destination_country: "",
    compare_country_a: "",
    compare_country_b: "",
    origin_country: "",
    transit_port: "",
    product: "",
    shipment_stage: "",
    hs_code: "",
    certificate_status: "",
  };
}

const { catalog } = useCatalog();
const catalogCountries = computed(() => catalog.value?.countries ?? []);
const catalogFailed = computed(() => catalog.value === null);

const mode = ref<DecisionMode>("single");
const question = ref("");
const conditions = ref<ConditionFormState>(createEmptyConditions());
const loading = ref(false);
// 免费托管的后端闲置后会休眠，首个请求需几十秒唤醒：超过阈值时提示用户耐心等待
const SLOW_WAKE_MS = 6000;
const slowWake = ref(false);
let slowWakeTimer: ReturnType<typeof setTimeout> | null = null;
function clearSlowWake(): void {
  if (slowWakeTimer) clearTimeout(slowWakeTimer);
  slowWakeTimer = null;
  slowWake.value = false;
}
const result = ref<DecisionAssistantData | null>(null);
const fieldErrors = ref<Record<string, string>>({});
const errorState = ref<{
  kind: "rate_limited" | "service_unavailable" | "validation" | "network";
  message: string;
} | null>(null);

const conditionsPanelRef = ref<InstanceType<typeof AssistantConditionsPanel> | null>(null);
const questionRef = ref<HTMLTextAreaElement | null>(null);
const resultsRef = ref<HTMLElement | null>(null);
const tabRefs = ref<HTMLButtonElement[]>([]);
// 结果更新时只播报一句简短状态，避免读屏把整块结果当作实时区域朗读。
const resultAnnouncement = ref("");
let activeController: AbortController | null = null;

onUnmounted(() => {
  activeController?.abort();
  activeController = null;
  clearSlowWake();
  abortConversation();
});

const questionLength = computed(() => question.value.length);
const activeModeDesc = computed(
  () => MODE_TABS.find((tab) => tab.value === mode.value)?.desc ?? "",
);

function cancelInFlightAndReset(): void {
  activeController?.abort();
  activeController = null;
  loading.value = false;
  clearSlowWake();
  result.value = null;
  fieldErrors.value = {};
  errorState.value = null;
}

function selectMode(nextMode: DecisionMode): void {
  if (nextMode === mode.value) return;
  mode.value = nextMode;
  cancelInFlightAndReset();
}

// WAI-ARIA 标签页键盘模式：左右方向键/Home/End 在模式间移动并激活。
function handleTabKeydown(event: KeyboardEvent, index: number): void {
  const last = MODE_TABS.length - 1;
  let next: number | null = null;
  if (event.key === "ArrowRight") next = index === last ? 0 : index + 1;
  else if (event.key === "ArrowLeft") next = index === 0 ? last : index - 1;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = last;
  if (next === null) return;
  event.preventDefault();
  selectMode(MODE_TABS[next].value);
  tabRefs.value[next]?.focus();
}

// 新结果到达后把焦点与视口移到结果区：手机上结果位于表单下方首屏之外，否则用户会以为没有反应。
async function revealResults(): Promise<void> {
  await nextTick();
  const el = resultsRef.value;
  if (!el) return;
  el.focus({ preventScroll: true });
  const reduceMotion =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (typeof el.scrollIntoView === "function") {
    el.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
  }
}

function applyExample(example: { mode: DecisionMode; question: string }): void {
  mode.value = example.mode;
  question.value = example.question;
  cancelInFlightAndReset();
}

function resetConditions(): void {
  conditions.value = createEmptyConditions();
  fieldErrors.value = {};
}

function normalizeOptional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function buildPayload(): { ok: true; payloadConditions: DecisionConditionsInput } | { ok: false } {
  const errors: Record<string, string> = {};
  const trimmedQuestion = question.value.trim();

  if (!trimmedQuestion) {
    errors.question = "请输入具体的建材出海业务问题";
  } else if (trimmedQuestion.length > MAX_QUESTION_CHARS) {
    errors.question = `问题长度不能超过 ${MAX_QUESTION_CHARS} 字`;
  }

  let compareCountries: string[] = [];
  if (mode.value === "compare") {
    const a = conditions.value.compare_country_a.trim().toUpperCase();
    const b = conditions.value.compare_country_b.trim().toUpperCase();
    if ((a && !b) || (!a && b)) {
      errors.compare_countries = "双国比较若手动选择国家，请同时选择两个不同的国家，或均保留“自动识别”。";
    } else if (a && b && a === b) {
      errors.compare_countries = "请选择两个不同的国家进行对比。";
    } else if (a && b) {
      compareCountries = [a, b];
    }
  }

  if (Object.keys(errors).length > 0) {
    fieldErrors.value = errors;
    errorState.value = {
      kind: "validation",
      message: errors.question ?? errors.compare_countries ?? "请检查输入条件",
    };
    if (errors.question) {
      questionRef.value?.focus();
    } else if (errors.compare_countries) {
      void conditionsPanelRef.value?.focusField("compare_countries");
    }
    return { ok: false };
  }

  const payloadConditions: DecisionConditionsInput = {
    destination_country:
      mode.value === "compare" ? null : normalizeOptional(conditions.value.destination_country),
    compare_countries: mode.value === "compare" ? compareCountries : [],
    origin_country: normalizeOptional(conditions.value.origin_country),
    transit_port: normalizeOptional(conditions.value.transit_port),
    product: normalizeOptional(conditions.value.product),
    shipment_stage: normalizeOptional(conditions.value.shipment_stage),
    hs_code: normalizeOptional(conditions.value.hs_code),
    certificate_status: normalizeOptional(conditions.value.certificate_status),
  };

  return { ok: true, payloadConditions };
}

async function runRequest(): Promise<void> {
  fieldErrors.value = {};
  errorState.value = null;

  const built = buildPayload();
  if (!built.ok) return;

  activeController?.abort();
  const controller = new AbortController();
  activeController = controller;
  loading.value = true;
  clearSlowWake();
  slowWakeTimer = setTimeout(() => {
    if (activeController === controller) slowWake.value = true;
  }, SLOW_WAKE_MS);

  try {
    const response = await api.decisionAssistant(
      {
        mode: mode.value,
        question: question.value.trim(),
        conditions: built.payloadConditions,
      },
      controller.signal,
    );
    if (controller.signal.aborted || activeController !== controller) return;
    result.value = response;
    resultAnnouncement.value = response.mode === "compare"
      ? "双国比较结果已更新"
      : response.mode === "checklist"
        ? "装运前清单已更新"
        : "决策建议已更新";
    void revealResults();
  } catch (caught) {
    if (controller.signal.aborted || activeController !== controller) return;
    if (caught instanceof DOMException && caught.name === "AbortError") return;

    if (caught instanceof ApiError) {
      if (caught.status === 429) {
        errorState.value = {
          kind: "rate_limited",
          message: `${caught.message}；您的输入与已选条件已保留，请稍后再试。`,
        };
      } else if (caught.status === 503) {
        errorState.value = {
          kind: "service_unavailable",
          message: `${caught.message}。这不代表知识库没有依据，请稍后重试。`,
        };
      } else if (caught.status === 422) {
        fieldErrors.value = caught.fields ?? {};
        errorState.value = {
          kind: "validation",
          message: caught.message || "提交参数未通过校验，请修改后重试。",
        };
      } else {
        errorState.value = {
          kind: "network",
          message: caught.message || "决策助手请求失败，请稍后重试。",
        };
      }
    } else {
      errorState.value = {
        kind: "network",
        message: "无法连接决策助手接口，请检查网络或服务状态后重试。",
      };
    }
  } finally {
    if (activeController === controller) {
      activeController = null;
      loading.value = false;
      clearSlowWake();
    }
  }
}

function handleSubmit(event: Event): void {
  event.preventDefault();
  void runRequest();
}

function handleJumpToCondition(key: string): void {
  void conditionsPanelRef.value?.focusField(key);
}

// ---------------------------------------------------------------- 对话模式
// 开关由构建变量 VITE_AGENT_ENABLED 控制：未开启时本页与纯表单模式完全一致。
const uiMode = ref<"form" | "chat">("form");
const {
  messages: chatMessages,
  loading: chatLoading,
  slowWake: chatSlowWake,
  errorState: chatError,
  stateToken: chatState,
  send: sendAgentMessage,
  retry: retryAgentMessage,
  reset: resetConversation,
  abort: abortConversation,
} = useDecisionAgent();
const chatInput = ref("");
const chatInputRef = ref<HTMLTextAreaElement | null>(null);
// 对话模式只支持单票决策与装运前清单：双国比较需要成对候选，留待后续版本。
const agentMode = computed<AgentMode>(() => (mode.value === "checklist" ? "checklist" : "single"));
const compareDisabledInChat = computed(() => uiMode.value === "chat");

function selectUiMode(next: "form" | "chat"): void {
  if (next === uiMode.value) return;
  uiMode.value = next;
  cancelInFlightAndReset();
  if (next === "chat") {
    if (mode.value === "compare") mode.value = "single";
    void nextTick(() => chatInputRef.value?.focus());
  } else {
    abortConversation();
  }
}

function sendChat(): void {
  const text = chatInput.value.trim();
  if (!text || chatLoading.value) return;
  chatInput.value = "";
  void sendAgentMessage(text, { mode: agentMode.value });
}

function handleChatSubmit(event: Event): void {
  event.preventDefault();
  sendChat();
}

function retryChat(): void {
  void retryAgentMessage({ mode: agentMode.value });
}

function startNewConversation(): void {
  resetConversation();
  chatInput.value = "";
  void nextTick(() => chatInputRef.value?.focus());
}

const CHAT_STATUS_LABELS: Record<string, string> = {
  answered: "已按原文依据给出核查结果",
  needs_input: "需要补充条件后继续",
  insufficient_evidence: "知识库证据不足",
  refused: "超出首版范围",
};
</script>

<template>
  <main class="page-shell assistant-page">
    <header class="page-heading">
      <p class="eyebrow">
        AI 合规与出货决策辅助
      </p>
      <h1>非洲建材出海决策助手</h1>
      <p>
        基于知识库已核验官方条目提供结构化建议；严格区分过境港与最终进口国，所有关键事实附带原文依据与核验日期。
      </p>
    </header>

    <section
      class="assistant-workspace"
      aria-label="决策问答与条件设置"
    >
      <div
        class="assistant-tabs"
        role="tablist"
        aria-label="决策模式切换"
      >
        <button
          v-for="(tab, tabIndex) in MODE_TABS"
          :key="tab.value"
          ref="tabRefs"
          type="button"
          role="tab"
          class="assistant-tab"
          :class="{ 'is-active': mode === tab.value }"
          :aria-selected="mode === tab.value"
          :tabindex="mode === tab.value ? 0 : -1"
          :data-mode-tab="tab.value"
          :disabled="compareDisabledInChat && tab.value === 'compare'"
          :title="compareDisabledInChat && tab.value === 'compare' ? '对话模式暂不支持双国比较，请切回表单模式' : undefined"
          @click="selectMode(tab.value)"
          @keydown="handleTabKeydown($event, tabIndex)"
        >
          {{ tab.label }}
        </button>
      </div>
      <p class="field-hint assistant-mode-desc">
        {{ activeModeDesc }}
      </p>

      <div
        v-if="AGENT_ENABLED"
        class="assistant-uimode"
        role="group"
        aria-label="提问方式切换"
      >
        <button
          type="button"
          class="assistant-pill-btn"
          :class="{ 'is-active': uiMode === 'form' }"
          :aria-pressed="uiMode === 'form'"
          data-uimode-form
          @click="selectUiMode('form')"
        >
          表单模式
        </button>
        <button
          type="button"
          class="assistant-pill-btn"
          :class="{ 'is-active': uiMode === 'chat' }"
          :aria-pressed="uiMode === 'chat'"
          data-uimode-chat
          @click="selectUiMode('chat')"
        >
          对话模式
        </button>
        <span class="field-hint">
          对话模式会多轮追问缺失条件，并显示每一轮的检索轨迹；结论与依据的呈现方式与表单模式一致。
        </span>
      </div>

      <p
        v-if="!ASSISTANT_AVAILABLE"
        class="assistant-service-note"
        data-assistant-not-configured
        role="note"
      >
        本站静态页面暂未接入决策助手后端，提交后会提示“后端尚未接入”。部署好后端并配置地址后即可使用。
      </p>

      <div
        class="review-notice assistant-privacy"
        data-privacy-notice
        role="note"
      >
        <p>请勿输入客户名称、联系方式、合同号或订单号等敏感商秘信息。</p>
      </div>

      <div
        class="assistant-examples"
        aria-label="常见业务场景示例"
      >
        <span class="assistant-examples__label">常用场景示例：</span>
        <div class="assistant-examples__pills">
          <button
            v-for="example in EXAMPLE_PROMPTS"
            :key="example.label"
            type="button"
            class="assistant-pill-btn"
            data-example-pill
            @click="applyExample(example)"
          >
            {{ example.label }}
          </button>
        </div>
      </div>

      <form
        v-if="uiMode === 'form'"
        class="assistant-form"
        novalidate
        @submit="handleSubmit"
      >
        <div class="form-field">
          <div class="assistant-question-header">
            <label for="assistant-question">业务问题</label>
            <span
              class="metadata assistant-char-counter"
              data-question-counter
            >
              {{ questionLength }} / {{ MAX_QUESTION_CHARS }}
            </span>
          </div>
          <textarea
            id="assistant-question"
            ref="questionRef"
            v-model="question"
            name="question"
            rows="4"
            :maxlength="MAX_QUESTION_CHARS"
            required
            placeholder="例如：中国出口瓷砖到肯尼亚蒙巴萨，客户要求先装船到港再补证，可以吗？"
            :aria-invalid="Boolean(fieldErrors.question)"
            :aria-describedby="fieldErrors.question ? 'assistant-question-error' : 'assistant-question-hint'"
          />
          <p
            id="assistant-question-hint"
            class="field-hint"
          >
            建议说明起运地、目的国（或过境港/最终目的地）、产品品类及当前装运阶段。
          </p>
          <p
            v-if="fieldErrors.question"
            id="assistant-question-error"
            class="form-error"
          >
            {{ fieldErrors.question }}
          </p>
        </div>

        <AssistantConditionsPanel
          ref="conditionsPanelRef"
          v-model="conditions"
          :mode="mode"
          :countries="catalogCountries"
          :catalog-failed="catalogFailed"
          :field-errors="fieldErrors"
          :has-result="Boolean(result)"
          :loading="loading"
          @recalculate="runRequest"
          @reset="resetConditions"
        />

        <div class="assistant-submit-row">
          <button
            type="submit"
            class="button-link"
            data-assistant-submit
            :disabled="loading"
          >
            {{ loading ? "正在分析知识库依据…" : "生成决策建议" }}
          </button>
        </div>
      </form>

      <form
        v-else
        class="assistant-form agent-chat-form"
        novalidate
        @submit="handleChatSubmit"
      >
        <div class="form-field">
          <label for="agent-message">对话提问</label>
          <textarea
            id="agent-message"
            ref="chatInputRef"
            v-model="chatInput"
            name="message"
            rows="3"
            :maxlength="MAX_QUESTION_CHARS"
            placeholder="例如：瓷砖出口肯尼亚，现在到了订舱阶段，需要先办哪些手续？"
          />
          <p class="field-hint">
            可以分多轮补充条件；助手只按知识库中已公开的官方条目作答，缺条件时会先追问。
          </p>
        </div>
        <div class="assistant-submit-row">
          <button
            type="submit"
            class="button-link"
            data-agent-send
            :disabled="chatLoading"
          >
            {{ chatLoading ? "正在检索知识库…" : "发送" }}
          </button>
          <button
            type="button"
            data-agent-reset
            :disabled="chatMessages.length === 0 && !chatState"
            @click="startNewConversation"
          >
            新对话
          </button>
        </div>
      </form>

      <div
        v-if="uiMode === 'chat' && chatError"
        class="async-state async-state--error assistant-error"
        :data-agent-error="chatError.kind"
        role="alert"
      >
        <h2>对话未能完成</h2>
        <p>{{ chatError.message }}</p>
        <div
          v-if="chatError.kind === 'service_unavailable' || chatError.kind === 'network'"
          class="async-state__actions"
        >
          <button
            type="button"
            data-agent-retry
            @click="retryChat"
          >
            重试发送
          </button>
        </div>
      </div>

      <div
        v-if="uiMode === 'form' && errorState"
        class="async-state async-state--error assistant-error"
        :data-assistant-error="errorState.kind"
        role="alert"
      >
        <h2>
          {{
            errorState.kind === "rate_limited"
              ? "请求过于频繁"
              : errorState.kind === "service_unavailable"
                ? "服务暂时不可用"
                : errorState.kind === "validation"
                  ? "输入条件需调整"
                  : "请求未能完成"
          }}
        </h2>
        <p>{{ errorState.message }}</p>
        <div
          v-if="errorState.kind === 'service_unavailable' || errorState.kind === 'network'"
          class="async-state__actions"
        >
          <button
            type="button"
            data-assistant-retry
            @click="runRequest"
          >
            重试请求
          </button>
        </div>
      </div>
    </section>

    <section
      v-if="uiMode === 'chat'"
      class="agent-conversation"
      data-agent-conversation
      aria-label="对话记录"
    >
      <p
        v-if="chatMessages.length === 0 && !chatLoading"
        class="field-hint"
        data-agent-empty
      >
        还没有对话。描述你的出货场景后发送，助手会先检索知识库，再按官方原文逐条核对。
      </p>

      <article
        v-for="message in chatMessages"
        :key="message.id"
        class="agent-turn"
        :class="`agent-turn--${message.role}`"
        :data-agent-role="message.role"
      >
        <p
          v-if="message.role === 'user'"
          class="agent-turn__user"
        >
          {{ message.text }}
        </p>

        <template v-else-if="message.turn">
          <p
            class="metadata agent-turn__status"
            :data-agent-status="message.turn.status"
          >
            {{ CHAT_STATUS_LABELS[message.turn.status] ?? message.turn.status }}
          </p>
          <AgentStepsTimeline :steps="message.turn.steps" />
          <div class="assistant-results">
            <AssistantOverview
              :data="message.turn.data"
              @jump-to-condition="handleJumpToCondition"
            />
            <AssistantChecklistSection :items="message.turn.data.checklist" />
            <AssistantFactsSection :facts="message.turn.data.facts" />
          </div>
        </template>
      </article>

      <div
        v-if="chatLoading"
        class="skeleton-card"
        data-agent-loading
        role="status"
        aria-live="polite"
      >
        <p class="skeleton-card__label">
          正在检索知识库并核验原文依据…
        </p>
        <p
          v-if="chatSlowWake"
          class="assistant-service-note"
          data-agent-slow-wake
        >
          后端服务可能正在从休眠中唤醒，首次请求最长约需 1 分钟，请勿重复发送。
        </p>
        <div
          class="skeleton-lines"
          aria-hidden="true"
        >
          <div class="skeleton-bar skeleton-bar--title" />
          <div class="skeleton-bar skeleton-bar--wide" />
        </div>
      </div>
    </section>

    <div
      v-if="uiMode === 'form' && loading && !result"
      class="skeleton-card"
      data-assistant-loading
      role="status"
      aria-live="polite"
    >
      <p class="skeleton-card__label">
        正在检索知识库并核验原文依据…
      </p>
      <p
        v-if="slowWake"
        class="assistant-service-note"
        data-assistant-slow-wake
      >
        后端服务可能正在从休眠中唤醒，首次请求最长约需 1 分钟，请勿重复提交。
      </p>
      <div
        class="skeleton-lines"
        aria-hidden="true"
      >
        <div class="skeleton-bar skeleton-bar--title" />
        <div class="skeleton-bar skeleton-bar--wide" />
        <div class="skeleton-bar skeleton-bar--medium" />
      </div>
    </div>

    <p
      class="visually-hidden"
      role="status"
      aria-live="polite"
      data-result-announcement
    >
      {{ resultAnnouncement }}
    </p>

    <section
      v-if="uiMode === 'form' && result"
      ref="resultsRef"
      class="assistant-results"
      :class="{ 'is-stale': loading }"
      data-assistant-results
      tabindex="-1"
      aria-label="决策建议结果"
      :aria-busy="loading"
    >
      <AssistantOverview
        :data="result"
        @jump-to-condition="handleJumpToCondition"
      />

      <AssistantCompareTable
        v-if="result.mode === 'compare'"
        :rows="result.comparison_rows"
      />

      <AssistantChecklistSection :items="result.checklist" />

      <AssistantFactsSection :facts="result.facts" />
    </section>
  </main>
</template>
