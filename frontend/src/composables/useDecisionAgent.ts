// 决策助手对话模式：多轮状态保存在后端返回的签名令牌里，前端只负责原样回传。
// 每轮返回的 data 与表单模式同构，因此结果区组件（概览 / 清单 / 事实）完全复用。
import { ref } from "vue";
import { ApiError, api } from "@/api/client";
import type {
  AgentMode,
  DecisionAgentTurn,
  DecisionConditionsInput,
} from "@/api/types";

export type AgentErrorKind =
  | "rate_limited"
  | "service_unavailable"
  | "validation"
  | "network";

export interface AgentErrorState {
  kind: AgentErrorKind;
  message: string;
}

export interface AgentMessage {
  id: number;
  role: "user" | "agent";
  /** 用户消息正文；agent 消息为空。 */
  text: string;
  /** agent 轮次结果；用户消息为空。 */
  turn: DecisionAgentTurn | null;
}

/** 免费实例闲置后会休眠，首个请求需几十秒唤醒：超过阈值就提示用户不要重复提交。 */
const SLOW_WAKE_MS = 6000;

export function useDecisionAgent() {
  const messages = ref<AgentMessage[]>([]);
  const loading = ref(false);
  const slowWake = ref(false);
  const errorState = ref<AgentErrorState | null>(null);
  /** 最近一轮的签名状态令牌：失效或被篡改时后端按新会话处理，不会报错。 */
  const stateToken = ref<string | null>(null);

  let nextId = 1;
  let controller: AbortController | null = null;
  let slowWakeTimer: ReturnType<typeof setTimeout> | null = null;
  let lastMessage = "";

  function clearSlowWake(): void {
    if (slowWakeTimer) clearTimeout(slowWakeTimer);
    slowWakeTimer = null;
    slowWake.value = false;
  }

  function abort(): void {
    controller?.abort();
    controller = null;
    loading.value = false;
    clearSlowWake();
  }

  function reset(): void {
    abort();
    messages.value = [];
    errorState.value = null;
    stateToken.value = null;
    lastMessage = "";
  }

  function describe(caught: unknown): AgentErrorState {
    if (caught instanceof ApiError) {
      if (caught.status === 429) {
        return {
          kind: "rate_limited",
          message: `${caught.message}；对话内容已保留，请稍后再发送。`,
        };
      }
      if (caught.status === 503) {
        return {
          kind: "service_unavailable",
          message: `${caught.message}。可切回表单模式继续查询。`,
        };
      }
      if (caught.status === 422) {
        return {
          kind: "validation",
          message: caught.message || "消息未通过校验，请修改后重试。",
        };
      }
      return { kind: "network", message: caught.message || "对话请求失败，请稍后重试。" };
    }
    return { kind: "network", message: "无法连接决策助手接口，请检查网络或服务状态后重试。" };
  }

  async function send(
    message: string,
    options?: { mode?: AgentMode; conditions?: DecisionConditionsInput },
  ): Promise<void> {
    const text = message.trim();
    if (!text || loading.value) return;

    errorState.value = null;
    lastMessage = text;
    messages.value = [
      ...messages.value,
      { id: nextId++, role: "user", text, turn: null },
    ];

    const current = new AbortController();
    controller = current;
    loading.value = true;
    clearSlowWake();
    slowWakeTimer = setTimeout(() => {
      if (controller === current) slowWake.value = true;
    }, SLOW_WAKE_MS);

    try {
      const turn = await api.decisionAgent(
        {
          message: text,
          state: stateToken.value,
          mode: options?.mode ?? "single",
          conditions: options?.conditions,
        },
        current.signal,
      );
      if (current.signal.aborted || controller !== current) return;
      stateToken.value = turn.state;
      messages.value = [
        ...messages.value,
        { id: nextId++, role: "agent", text: "", turn },
      ];
    } catch (caught) {
      if (current.signal.aborted || controller !== current) return;
      if (caught instanceof DOMException && caught.name === "AbortError") return;
      errorState.value = describe(caught);
    } finally {
      if (controller === current) {
        controller = null;
        loading.value = false;
        clearSlowWake();
      }
    }
  }

  /** 重试上一条用户消息：失败的那条已经在列表里，这里不再重复追加。 */
  async function retry(options?: { mode?: AgentMode; conditions?: DecisionConditionsInput }): Promise<void> {
    if (!lastMessage || loading.value) return;
    const pending = lastMessage;
    const trail = messages.value;
    const last = trail[trail.length - 1];
    if (last && last.role === "user" && last.text === pending) {
      messages.value = trail.slice(0, -1);
    }
    await send(pending, options);
  }

  return {
    messages,
    loading,
    slowWake,
    errorState,
    stateToken,
    send,
    retry,
    reset,
    abort,
  };
}
