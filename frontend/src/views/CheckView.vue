<script setup lang="ts">
// 出运核查：录入一票货 → 规则核查（非 AI）→ 三栏结论、目的国要求、两港共用与分港差异、暂缺事项、可复制清单。
// 条件全部写进 URL query，刷新、分享、返回都不丢；只读站内公开静态数据，不上传、不保存用户输入。
import { computed, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api/client";
import type { CountryControl, EntryDetail, PortCard, PortDetail } from "@/api/types";
import AppIcon from "@/components/AppIcon.vue";
import AsyncState from "@/components/AsyncState.vue";
import CheckTaskList from "@/components/CheckTaskList.vue";
import {
  CERT_LABELS,
  EXAMPLE_QUERY,
  STAGE_LABELS,
  checklistText,
  parseQuery,
  runCheck,
  toQuery,
  type CheckInput,
  type CheckResult,
} from "@/check/engine";
import { compareQuotes, emptyQuote, type QuoteInput } from "@/check/quotes";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const router = useRouter();

const input = computed(() => parseQuery(route.query));
const hasQuery = computed(() => Object.keys(route.query).length > 0);

interface Loaded {
  controls: CountryControl[];
  portCards: PortCard[];
  result: CheckResult;
}

const { data, status, error, reload } = useAsyncData<Loaded>(
  async (signal) => {
    const current = input.value;
    const [controls, portCards] = await Promise.all([api.controls(signal), api.ports(signal)]);
    const control = current.to ? controls.find((c) => c.code === current.to) : undefined;
    const slugs = current.ports ?? control?.ports ?? [];
    const settledPorts = await Promise.allSettled(slugs.map((slug) => api.port(slug, signal)));
    const ports = settledPorts
      .filter((r): r is PromiseFulfilledResult<PortDetail> => r.status === "fulfilled")
      .map((r) => r.value);
    const entrySlugs = [...new Set(control?.controls.map((row) => row.entry_slug) ?? [])];
    const settledEntries = await Promise.allSettled(entrySlugs.map((slug) => api.entry(slug, signal)));
    const entries: Record<string, EntryDetail> = {};
    settledEntries.forEach((r) => {
      if (r.status === "fulfilled") entries[r.value.slug] = r.value;
    });
    const portCountries = Object.fromEntries(
      portCards.map((p) => [p.slug, { name: p.name, country: p.country, serves: p.serves }]),
    );
    // 结果在读取时一并算好，和当次条件绑定：换国家后不会残留上一国的结论与引用
    const result = runCheck(current, { controls, ports, entries, portCountries });
    return { controls, portCards, result };
  },
  { watch: () => route.fullPath },
);

const result = computed(() => data.value?.result ?? null);

// ---------- 表单：带入的条件显示在这里，可编辑 ----------
const form = reactive<CheckInput>({ ...input.value });
const hsUnknown = ref(!input.value.hs);

function syncForm() {
  const next = input.value;
  Object.assign(form, { ...next, ports: next.ports ?? result.value?.ports.map((p) => p.slug) ?? null });
  hsUnknown.value = !next.hs;
}
watch(input, syncForm);
watch(result, () => {
  if (form.ports === null && result.value) form.ports = result.value.ports.map((p) => p.slug);
});

function onCountryChange() {
  // 换进口国：重新按该国常用港口预填（仍可改），并重新确认在哪里进口
  const control = data.value?.controls.find((c) => c.code === form.to);
  form.ports = control ? [...control.ports] : [];
  form.importAt = null;
}

function togglePort(slug: string, checked: boolean) {
  const current = new Set(form.ports ?? []);
  if (checked) current.add(slug);
  else current.delete(slug);
  form.ports = [...current];
}

const formOpen = ref(false);

function submit() {
  const next: CheckInput = { ...form, hs: hsUnknown.value ? "" : form.hs.trim() };
  if (next.to !== input.value.to) next.importAt = null;
  formOpen.value = false;
  void router.push({ path: "/check/", query: toQuery(next) });
}

function applyPatch(patch: Partial<CheckInput>) {
  const base: CheckInput = { ...input.value, ports: input.value.ports ?? result.value?.ports.map((p) => p.slug) ?? null };
  void router.push({ path: "/check/", query: toQuery({ ...base, ...patch }) });
}

function loadExample() {
  void router.push({ path: "/check/", query: { ...EXAMPLE_QUERY } });
}

function reset() {
  void router.push({ path: "/check/" });
}

// ---------- 两港对照：手机上用分段切换 ----------
const segment = ref<string>("common");
const segmentKeys = computed(() => {
  const r = result.value;
  if (!r || r.comparable.length < 2) return [];
  return [...r.comparable.map((p) => p.slug), "common"];
});
watch(
  segmentKeys,
  (keys) => {
    if (keys.length > 0 && !keys.includes(segment.value)) segment.value = keys[0]!;
  },
  { immediate: true },
);
const excludedPorts = computed(
  () => result.value?.ports.filter((p) => !result.value!.comparable.some((c) => c.slug === p.slug)) ?? [],
);

// ---------- 报价（P1）：用户录入，同口径才比较 ----------
const quotes = ref<QuoteInput[]>([]);
watch(
  result,
  (value) => {
    quotes.value = (value?.comparable ?? []).map((p) => emptyQuote(p.slug, p.name));
  },
  { immediate: true },
);
const today = new Date().toISOString().slice(0, 10);
const quoteCompare = computed(() => compareQuotes(quotes.value, today));
const quotesTouched = computed(() => quotes.value.some((q) => q.amount.trim() !== "" || q.days.trim() !== ""));

// ---------- 复制清单 ----------
const copyState = ref<"idle" | "done" | "failed">("idle");
async function copyChecklist() {
  if (!result.value) return;
  const origin = `${window.location.origin}${import.meta.env.BASE_URL}`.replace(/\/$/, "");
  const text = `${checklistText(result.value, origin)}\n\n本次核查链接：${window.location.href}`;
  try {
    await navigator.clipboard.writeText(text);
    copyState.value = "done";
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    copyState.value = ok ? "done" : "failed";
  }
  window.setTimeout(() => (copyState.value = "idle"), 2400);
}

const portName = (slug: string) => data.value?.portCards.find((p) => p.slug === slug)?.name ?? slug;
const countryName = (code: string) => data.value?.controls.find((c) => c.code === code)?.name ?? code;
const taskCount = computed(() => {
  const r = result.value;
  if (!r) return 0;
  return r.destTasks.length + r.commonTasks.length + r.comparable.reduce((n, p) => n + p.tasks.length, 0) + r.gapTasks.length;
});
</script>

<template>
  <main class="page-shell check-page">
    <header class="page-heading">
      <p class="eyebrow">
        规则核查 · 非 AI
      </p>
      <h1>出运核查</h1>
      <p>录入一票货，按站内公开条目逐条整理：现在能做什么、暂缓确认什么、谁来确认、要拿什么凭据。只在浏览器里计算，不上传、不保存你的业务信息。</p>
    </header>

    <div
      v-if="hasQuery"
      class="check-conditions"
      data-check-conditions
    >
      <p>
        <strong>本次条件</strong>
        <span>{{ input.from }} → {{ input.to ? countryName(input.to) : "进口国未定" }}</span>
        <span>{{ input.product || "产品未填" }}</span>
        <span>HS {{ input.hs || "不知道" }}</span>
        <span>{{ STAGE_LABELS[input.stage] }}</span>
        <span>证书：{{ CERT_LABELS[input.cert] }}</span>
        <span>候选港：{{ result?.ports.map((p) => p.name).join("、") || "未选" }}</span>
      </p>
      <button
        type="button"
        class="button-link button-link--quiet"
        :aria-expanded="formOpen"
        aria-controls="check-form"
        data-check-edit
        @click="formOpen = !formOpen"
      >
        <AppIcon
          name="pencil"
          :size="16"
        />
        {{ formOpen ? "收起" : "修改条件" }}
      </button>
    </div>
    <form
      v-show="formOpen || !hasQuery"
      id="check-form"
      class="check-form"
      data-check-form
      @submit.prevent="submit"
    >
      <div class="check-form__grid">
        <div class="form-field">
          <label for="check-to">最终进口国</label>
          <select
            id="check-to"
            v-model="form.to"
            data-check-field="to"
            @change="onCountryChange"
          >
            <option :value="null">
              未确定
            </option>
            <option
              v-for="c in data?.controls ?? []"
              :key="c.code"
              :value="c.code"
            >
              {{ c.name }}
            </option>
          </select>
        </div>
        <div class="form-field">
          <label for="check-from">出口地</label>
          <input
            id="check-from"
            v-model="form.from"
            maxlength="60"
          >
        </div>
        <div class="form-field">
          <label for="check-product">产品名称 / 规格</label>
          <input
            id="check-product"
            v-model="form.product"
            maxlength="60"
            placeholder="如：瓷砖 600×600"
            data-check-field="product"
          >
        </div>
        <div class="form-field">
          <label for="check-stage">当前阶段</label>
          <select
            id="check-stage"
            v-model="form.stage"
          >
            <option
              v-for="(label, key) in STAGE_LABELS"
              :key="key"
              :value="key"
            >
              {{ label }}
            </option>
          </select>
        </div>
        <div class="form-field">
          <label for="check-hs">HS 编码（选填）</label>
          <input
            id="check-hs"
            v-model="form.hs"
            inputmode="numeric"
            maxlength="12"
            :disabled="hsUnknown"
            placeholder="如：6907"
          >
          <label class="check-form__inline">
            <input
              v-model="hsUnknown"
              type="checkbox"
            >
            不知道
          </label>
        </div>
        <div class="form-field">
          <label for="check-cert">证书状态（选填）</label>
          <select
            id="check-cert"
            v-model="form.cert"
            data-check-field="cert"
          >
            <option
              v-for="(label, key) in CERT_LABELS"
              :key="key"
              :value="key"
            >
              {{ label }}
            </option>
          </select>
        </div>
      </div>
      <fieldset class="check-form__ports">
        <legend>候选港口（可多选，系统不替你锁定）</legend>
        <label
          v-for="port in data?.portCards ?? []"
          :key="port.slug"
          class="check-form__port"
        >
          <input
            type="checkbox"
            :checked="form.ports?.includes(port.slug) ?? false"
            :data-check-port="port.slug"
            @change="togglePort(port.slug, ($event.target as HTMLInputElement).checked)"
          >
          <span>{{ port.name }}</span>
          <small v-if="form.to && port.serves.includes(form.to)">覆盖{{ countryName(form.to) }}</small>
        </label>
      </fieldset>
      <div class="check-form__actions">
        <button
          type="submit"
          class="button-link"
          data-check-submit
        >
          <AppIcon
            name="list-checks"
            :size="20"
          />
          开始核查
        </button>
        <button
          type="button"
          class="button-link button-link--quiet"
          data-check-example
          @click="loadExample"
        >
          示例：瓷砖 → 乌干达
        </button>
        <button
          v-if="hasQuery"
          type="button"
          class="link-button"
          @click="reset"
        >
          清空条件
        </button>
      </div>
    </form>

    <AsyncState
      v-if="hasQuery"
      :status="status"
      :error="error"
      loading-text="正在读取站内数据并核查…"
      @retry="reload"
    >
      <div
        v-if="result"
        class="check-result"
        data-check-result
      >
        <section
          v-for="q in result.questions"
          :key="q.id"
          class="check-question"
          :data-check-question="q.id"
          aria-live="polite"
        >
          <h2>
            <AppIcon
              name="info"
              :size="20"
            />
            {{ q.text }}
          </h2>
          <div class="check-question__options">
            <button
              v-for="option in q.options"
              :key="option.label"
              type="button"
              class="button-link button-link--quiet"
              @click="applyPatch(option.patch)"
            >
              {{ option.label }}
            </button>
          </div>
        </section>

        <section
          class="check-verdict"
          :class="{ 'is-attention': result.verdict.mode !== 'proceed' }"
          :data-check-verdict="result.verdict.mode"
          aria-labelledby="check-verdict-title"
        >
          <h2 id="check-verdict-title">
            {{ result.verdict.headline }}
          </h2>
          <div class="check-verdict__cols">
            <div>
              <h3>现在可以推进</h3>
              <ul>
                <li
                  v-for="item in result.verdict.now"
                  :key="item"
                >
                  {{ item }}
                </li>
              </ul>
            </div>
            <div>
              <h3>暂缓确认</h3>
              <ul v-if="result.verdict.hold.length > 0">
                <li
                  v-for="item in result.verdict.hold"
                  :key="item"
                >
                  {{ item }}
                </li>
              </ul>
              <p v-else>
                在问题确认前，不对装船作任何确认。
              </p>
            </div>
            <div>
              <h3>原因</h3>
              <ul>
                <li
                  v-for="item in result.verdict.reasons"
                  :key="item"
                >
                  {{ item }}
                </li>
              </ul>
            </div>
          </div>
          <p class="check-verdict__note">
            本页是规则核查，不是 AI，也不是官方意见；结论只依据站内条目，每条都可点开原文核对。
          </p>
        </section>

        <section
          v-if="result.destName"
          class="check-block"
          data-check-block="dest"
          aria-labelledby="check-dest"
        >
          <h2 id="check-dest">
            最终进口国要求 · {{ result.destName }}
          </h2>
          <CheckTaskList
            :tasks="result.destTasks"
            empty-text="站内没有该国的管控数据。数据缺失不等于没有要求，请向进口商与当地代理核实。"
          />
        </section>

        <section
          v-if="result.input.to"
          class="check-block"
          data-check-block="ports"
          aria-labelledby="check-ports"
        >
          <h2 id="check-ports">
            {{ result.comparable.length > 1 ? "两港过境与交接条件" : "港口交接条件" }}
          </h2>
          <p
            v-if="result.portsPrefilled"
            class="check-hint"
          >
            候选港口按站内该国常用港口预填，可在上方表单修改。
          </p>
          <p
            v-if="result.comparable.length === 1"
            class="check-hint"
            data-check-single-port
          >
            单港结果：只有{{ result.comparable[0]!.name }}覆盖{{ result.destName }}，不做双港对比。
          </p>
          <p
            v-for="port in excludedPorts"
            :key="port.slug"
            class="check-hint check-hint--attention"
          >
            {{ port.name }}的站内资料不覆盖{{ result.destName }}，未纳入对照。
          </p>

          <div
            v-if="segmentKeys.length > 0"
            class="check-segments"
            role="tablist"
            aria-label="切换港口"
          >
            <button
              v-for="key in segmentKeys"
              :key="key"
              type="button"
              role="tab"
              :aria-selected="segment === key"
              :class="{ 'is-active': segment === key }"
              :data-check-segment="key"
              @click="segment = key"
            >
              {{ key === "common" ? "共用" : portName(key) }}
            </button>
          </div>

          <div
            class="check-compare"
            :class="{ 'check-compare--multi': segmentKeys.length > 0 }"
          >
            <section
              v-if="result.comparable.length > 1"
              class="check-compare__panel"
              :class="{ 'is-active': segment === 'common' }"
              data-check-panel="common"
            >
              <h3>两港共用（只列一次）</h3>
              <CheckTaskList
                :tasks="result.commonTasks"
                empty-text="站内资料里没有两港完全相同的事项。"
              />
            </section>
            <section
              v-for="port in result.comparable"
              :key="port.slug"
              class="check-compare__panel"
              :class="{ 'is-active': segment === port.slug || segmentKeys.length === 0 }"
              :data-check-panel="port.slug"
            >
              <h3>
                {{ port.name }}
                <small>{{ port.transit ? `过境 ${countryName(port.country)}` : "本国港口" }}</small>
              </h3>
              <CheckTaskList :tasks="port.tasks" />
            </section>
          </div>
        </section>

        <section
          v-if="result.comparable.length > 0"
          class="check-block"
          data-check-block="gaps"
          aria-labelledby="check-gaps"
        >
          <h2 id="check-gaps">
            暂缺的价格、船期与陆运
          </h2>
          <p class="check-hint">
            站内没有运价和船期数据，以下事项须向货代或承运人问清；未拿到可比报价前，不判断哪条更便宜或更快。
          </p>
          <CheckTaskList :tasks="result.gapTasks" />

          <details
            class="check-quotes"
            data-check-quotes
          >
            <summary>录入货代报价与船期（只在本页计算，不保存）</summary>
            <div class="check-quotes__grid">
              <fieldset
                v-for="q in quotes"
                :key="q.port"
                class="check-quote"
              >
                <legend>{{ q.portName }}</legend>
                <label>总价<input
                  v-model="q.amount"
                  inputmode="decimal"
                  :data-quote-amount="q.port"
                ></label>
                <label>币种<input
                  v-model="q.currency"
                  maxlength="3"
                ></label>
                <label>箱型<input v-model="q.container"></label>
                <label>数量<input
                  v-model="q.quantity"
                  inputmode="numeric"
                ></label>
                <label>起运地<input v-model="q.origin"></label>
                <label>交货地<input v-model="q.destination"></label>
                <label class="check-quote__wide">费用包含项<input
                  v-model="q.includes"
                  placeholder="如：海运费 + 港杂 + 陆运到坎帕拉"
                ></label>
                <label>有效期至<input
                  v-model="q.validUntil"
                  type="date"
                ></label>
                <label>全程天数<input
                  v-model="q.days"
                  inputmode="numeric"
                ></label>
                <label class="check-quote__wide">时效起止<input v-model="q.daysSpan"></label>
              </fieldset>
            </div>
            <div
              v-if="quotesTouched"
              class="check-quotes__result"
              data-check-quote-result
            >
              <p v-if="quoteCompare.cheapest">
                按录入口径，<strong>{{ quoteCompare.cheapest }}</strong>总价更低。
              </p>
              <p v-if="quoteCompare.fastest">
                按录入口径，<strong>{{ quoteCompare.fastest }}</strong>全程更短。
              </p>
              <template v-if="quoteCompare.reasons.length > 0">
                <p>暂不比较，只并排展示。原因：</p>
                <ul>
                  <li
                    v-for="reason in quoteCompare.reasons"
                    :key="reason"
                  >
                    {{ reason }}
                  </li>
                </ul>
              </template>
              <p v-if="quoteCompare.currencies.length > 1">
                <RouterLink to="/tools/fx/">
                  报价币种不同？用换汇比较工具按同一时点折算
                </RouterLink>
              </p>
              <p class="check-hint">
                数据来源：用户录入。
              </p>
            </div>
          </details>
        </section>

        <div
          class="check-copybar"
          data-check-copybar
        >
          <span>{{ taskCount }} 项待办 · 含依据链接</span>
          <button
            type="button"
            class="button-link"
            data-check-copy
            @click="copyChecklist"
          >
            <AppIcon
              :name="copyState === 'done' ? 'check' : 'file-text'"
              :size="20"
            />
            {{ copyState === "done" ? "已复制" : copyState === "failed" ? "复制失败，请手动选择" : "复制清单" }}
          </button>
          <span
            class="visually-hidden"
            aria-live="polite"
          >{{ copyState === "done" ? "清单已复制到剪贴板" : "" }}</span>
        </div>
      </div>
    </AsyncState>
    <section
      v-else
      class="check-intro"
    >
      <h2>可以这样用</h2>
      <ul>
        <li>点“示例：瓷砖 → 乌干达”，看蒙巴萨与达累斯萨拉姆两港的共用事项和分港差异。</li>
        <li>从国别页或港口页进入时，条件会自动带入，仍可在上方修改。</li>
        <li>结果页可一键复制清单，发给进口商、货代或同事；链接里带着全部条件。</li>
      </ul>
    </section>
  </main>
</template>
