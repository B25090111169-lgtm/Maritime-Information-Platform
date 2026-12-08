<script setup lang="ts">
// 出运核查：录入一票货 → 规则核查→ 三栏结论、目的国要求、两港共用与分港差异、暂缺事项、可复制清单。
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
import { countryName as localCountryName } from "@/data/countries";
import { t } from "@/i18n";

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
  const text = `${checklistText(result.value, origin)}\n\n${t("check.copyLink")}${window.location.href}`;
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
const countryName = (code: string) =>
  localCountryName(code, data.value?.controls.find((c) => c.code === code)?.name);
// 出口地默认值是中文“中国”，外文界面显示译名
const fromLabel = (from: string) => (from === "中国" ? t("check.defaultFrom") : from);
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
        {{ t("check.eyebrow") }}
      </p>
      <h1>{{ t("check.title") }}</h1>
      <p>{{ t("check.intro") }}</p>
    </header>

    <div
      v-if="hasQuery"
      class="check-conditions"
      data-check-conditions
    >
      <p>
        <strong>{{ t("check.conditions") }}</strong>
        <span>{{ fromLabel(input.from) }} → {{ input.to ? countryName(input.to) : t("check.toUnknown") }}</span>
        <span>{{ input.product || t("check.productEmpty") }}</span>
        <span>HS {{ input.hs || t("check.hsUnknown") }}</span>
        <span>{{ t(`check.stage.${input.stage}`) }}</span>
        <span>{{ t("check.certPrefix") }}{{ t(`check.cert.${input.cert}`) }}</span>
        <span>{{ t("check.portsPrefix") }}{{ result?.ports.map((p) => p.name).join(t("check.listSep")) || t("check.portsNone") }}</span>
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
        {{ formOpen ? t("check.collapse") : t("check.edit") }}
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
          <label for="check-to">{{ t("check.fieldTo") }}</label>
          <select
            id="check-to"
            v-model="form.to"
            data-check-field="to"
            @change="onCountryChange"
          >
            <option :value="null">
              {{ t("check.toUndecided") }}
            </option>
            <option
              v-for="c in data?.controls ?? []"
              :key="c.code"
              :value="c.code"
            >
              {{ countryName(c.code) }}
            </option>
          </select>
        </div>
        <div class="form-field">
          <label for="check-from">{{ t("check.fieldFrom") }}</label>
          <input
            id="check-from"
            v-model="form.from"
            maxlength="60"
          >
        </div>
        <div class="form-field">
          <label for="check-product">{{ t("check.fieldProduct") }}</label>
          <input
            id="check-product"
            v-model="form.product"
            maxlength="60"
            :placeholder="t('check.productPlaceholder')"
            data-check-field="product"
          >
        </div>
        <div class="form-field">
          <label for="check-stage">{{ t("check.fieldStage") }}</label>
          <select
            id="check-stage"
            v-model="form.stage"
          >
            <option
              v-for="(_label, key) in STAGE_LABELS"
              :key="key"
              :value="key"
            >
              {{ t(`check.stage.${key}`) }}
            </option>
          </select>
        </div>
        <div class="form-field">
          <label for="check-hs">{{ t("check.fieldHs") }}</label>
          <input
            id="check-hs"
            v-model="form.hs"
            inputmode="numeric"
            maxlength="12"
            :disabled="hsUnknown"
            :placeholder="t('check.hsPlaceholder')"
          >
          <label class="check-form__inline">
            <input
              v-model="hsUnknown"
              type="checkbox"
            >
            {{ t("check.hsDontKnow") }}
          </label>
        </div>
        <div class="form-field">
          <label for="check-cert">{{ t("check.fieldCert") }}</label>
          <select
            id="check-cert"
            v-model="form.cert"
            data-check-field="cert"
          >
            <option
              v-for="(_label, key) in CERT_LABELS"
              :key="key"
              :value="key"
            >
              {{ t(`check.cert.${key}`) }}
            </option>
          </select>
        </div>
      </div>
      <fieldset class="check-form__ports">
        <legend>{{ t("check.portsLegend") }}</legend>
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
          <small v-if="form.to && port.serves.includes(form.to)">{{ t("check.portCovers", { country: countryName(form.to) }) }}</small>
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
          {{ t("check.submit") }}
        </button>
        <button
          type="button"
          class="button-link button-link--quiet"
          data-check-example
          @click="loadExample"
        >
          {{ t("check.example") }}
        </button>
        <button
          v-if="hasQuery"
          type="button"
          class="link-button"
          @click="reset"
        >
          {{ t("check.reset") }}
        </button>
      </div>
    </form>

    <AsyncState
      v-if="hasQuery"
      :status="status"
      :error="error"
      :loading-text="t('check.loading')"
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
              <h3>{{ t("check.verdictNow") }}</h3>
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
              <h3>{{ t("check.verdictHold") }}</h3>
              <ul v-if="result.verdict.hold.length > 0">
                <li
                  v-for="item in result.verdict.hold"
                  :key="item"
                >
                  {{ item }}
                </li>
              </ul>
              <p v-else>
                {{ t("check.verdictHoldEmpty") }}
              </p>
            </div>
            <div>
              <h3>{{ t("check.verdictReasons") }}</h3>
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
            {{ t("check.verdictNote") }}
          </p>
        </section>

        <section
          v-if="result.destName"
          class="check-block"
          data-check-block="dest"
          aria-labelledby="check-dest"
        >
          <h2 id="check-dest">
            {{ t("check.destTitle", { country: result.input.to ? countryName(result.input.to) : result.destName }) }}
          </h2>
          <CheckTaskList
            :tasks="result.destTasks"
            :empty-text="t('check.destEmpty')"
          />
        </section>

        <section
          v-if="result.input.to"
          class="check-block"
          data-check-block="ports"
          aria-labelledby="check-ports"
        >
          <h2 id="check-ports">
            {{ result.comparable.length > 1 ? t("check.portsTitleTwo") : t("check.portsTitleOne") }}
          </h2>
          <p
            v-if="result.portsPrefilled"
            class="check-hint"
          >
            {{ t("check.portsPrefilled") }}
          </p>
          <p
            v-if="result.comparable.length === 1"
            class="check-hint"
            data-check-single-port
          >
            {{ t("check.singlePort", { port: result.comparable[0]!.name, country: result.input.to ? countryName(result.input.to) : (result.destName ?? "") }) }}
          </p>
          <p
            v-for="port in excludedPorts"
            :key="port.slug"
            class="check-hint check-hint--attention"
          >
            {{ t("check.excludedPort", { port: port.name, country: result.input.to ? countryName(result.input.to) : (result.destName ?? "") }) }}
          </p>

          <div
            v-if="segmentKeys.length > 0"
            class="check-segments"
            role="tablist"
            :aria-label="t('check.segmentsAria')"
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
              {{ key === "common" ? t("check.segmentCommon") : portName(key) }}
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
              <h3>{{ t("check.commonTitle") }}</h3>
              <CheckTaskList
                :tasks="result.commonTasks"
                :empty-text="t('check.commonEmpty')"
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
                <small>{{ port.transit ? t("check.transit", { country: countryName(port.country) }) : t("check.domestic") }}</small>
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
            {{ t("check.gapsTitle") }}
          </h2>
          <p class="check-hint">
            {{ t("check.gapsHint") }}
          </p>
          <CheckTaskList :tasks="result.gapTasks" />

          <details
            class="check-quotes"
            data-check-quotes
          >
            <summary>{{ t("check.quotesSummary") }}</summary>
            <div class="check-quotes__grid">
              <fieldset
                v-for="q in quotes"
                :key="q.port"
                class="check-quote"
              >
                <legend>{{ q.portName }}</legend>
                <label>{{ t("check.qAmount") }}<input
                  v-model="q.amount"
                  inputmode="decimal"
                  :data-quote-amount="q.port"
                ></label>
                <label>{{ t("check.qCurrency") }}<input
                  v-model="q.currency"
                  maxlength="3"
                ></label>
                <label>{{ t("check.qContainer") }}<input v-model="q.container"></label>
                <label>{{ t("check.qQuantity") }}<input
                  v-model="q.quantity"
                  inputmode="numeric"
                ></label>
                <label>{{ t("check.qOrigin") }}<input v-model="q.origin"></label>
                <label>{{ t("check.qDestination") }}<input v-model="q.destination"></label>
                <label class="check-quote__wide">{{ t("check.qIncludes") }}<input
                  v-model="q.includes"
                  :placeholder="t('check.qIncludesPlaceholder')"
                ></label>
                <label>{{ t("check.qValidUntil") }}<input
                  v-model="q.validUntil"
                  type="date"
                ></label>
                <label>{{ t("check.qDays") }}<input
                  v-model="q.days"
                  inputmode="numeric"
                ></label>
                <label class="check-quote__wide">{{ t("check.qDaysSpan") }}<input v-model="q.daysSpan"></label>
              </fieldset>
            </div>
            <div
              v-if="quotesTouched"
              class="check-quotes__result"
              data-check-quote-result
            >
              <p v-if="quoteCompare.cheapest">
                {{ t("check.cheapestA") }}<strong>{{ quoteCompare.cheapest }}</strong>{{ t("check.cheapestB") }}
              </p>
              <p v-if="quoteCompare.fastest">
                {{ t("check.fastestA") }}<strong>{{ quoteCompare.fastest }}</strong>{{ t("check.fastestB") }}
              </p>
              <template v-if="quoteCompare.reasons.length > 0">
                <p>{{ t("check.noCompare") }}</p>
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
                  {{ t("check.fxLink") }}
                </RouterLink>
              </p>
              <p class="check-hint">
                {{ t("check.dataSource") }}
              </p>
            </div>
          </details>
        </section>

        <div
          class="check-copybar"
          data-check-copybar
        >
          <span>{{ t("check.tasks", { n: taskCount }) }}</span>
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
            {{ copyState === "done" ? t("check.copied") : copyState === "failed" ? t("check.copyFailed") : t("check.copy") }}
          </button>
          <span
            class="visually-hidden"
            aria-live="polite"
          >{{ copyState === "done" ? t("check.copiedLive") : "" }}</span>
        </div>
      </div>
    </AsyncState>
    <section
      v-else
      class="check-intro"
    >
      <h2>{{ t("check.introTitle") }}</h2>
      <ul>
        <li>{{ t("check.intro1") }}</li>
        <li>{{ t("check.intro2") }}</li>
        <li>{{ t("check.intro3") }}</li>
      </ul>
    </section>
  </main>
</template>
