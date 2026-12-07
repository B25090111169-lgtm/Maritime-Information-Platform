<script setup lang="ts">
// 出海内容本地化：中文产品介绍 → 目标国语言的产品页 / 社媒帖 / WhatsApp 短讯，
// 并检查原文与成稿里不合当地习惯的说法。模板稿在浏览器生成；AI 改写走后端。
import { computed, ref, watch } from "vue";
import AppIcon from "@/components/AppIcon.vue";
import { ApiError, postLocalize, type LocalizeAiResult } from "@/api/client";
import {
  COUNTRIES,
  DEFAULT_LOCALIZE,
  EXAMPLE_SOURCE,
  FORMAT_LABELS,
  LANG_LABELS,
  PRODUCTS,
  SELLING_POINTS,
  buildDraft,
  checkSource,
  checkTone,
  countryProfile,
  languagesFor,
  type Format,
  type LocalizeInput,
} from "@/tools/localize";

const form = ref<LocalizeInput>({ ...DEFAULT_LOCALIZE, points: [...DEFAULT_LOCALIZE.points] });
const formats = Object.keys(FORMAT_LABELS) as Format[];

const country = computed(() => countryProfile(form.value.country) ?? COUNTRIES[0]!);
const langs = computed(() => languagesFor(form.value.country));

watch(
  () => form.value.country,
  () => {
    form.value.lang = country.value.lang;
  },
);

const template = computed(() => buildDraft(form.value));
const ai = ref<LocalizeAiResult | null>(null);
const edited = ref<string | null>(null);

// 任何条件变了，回到模板稿（AI 稿和手改都作废）
watch(
  form,
  () => {
    ai.value = null;
    edited.value = null;
    aiError.value = "";
  },
  { deep: true },
);

const output = computed({
  get: () => edited.value ?? (ai.value ? ai.value.body : template.value.body),
  set: (value: string) => {
    edited.value = value;
  },
});
const outputTitle = computed(() => (ai.value ? ai.value.title : template.value.title));

const sourceFlags = computed(() => checkSource(form.value.source));
const toneFlags = computed(() => checkTone(output.value, form.value.lang));

const aiLoading = ref(false);
const aiError = ref("");
async function rewriteWithAi() {
  aiError.value = "";
  aiLoading.value = true;
  try {
    const result = await postLocalize({
      country: form.value.country,
      lang: form.value.lang,
      format: form.value.format,
      source: form.value.source.slice(0, 3000),
      draft: template.value.body.slice(0, 4000),
    });
    ai.value = result;
    edited.value = null;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 503 || error.code === "LOCALIZE_AI_DISABLED")) {
      aiError.value = "AI 改写暂未启用（后端还没配置大模型密钥），下面是模板稿，可以直接用或手动修改。";
    } else if (error instanceof ApiError && error.status === 429) {
      aiError.value = "请求太频繁，请稍等一分钟再试。";
    } else {
      aiError.value = "AI 改写暂时没有响应（后端可能在冷启动，约需 1 分钟），请稍后再试。";
    }
  } finally {
    aiLoading.value = false;
  }
}

const copied = ref(false);
async function copyOutput() {
  const text = form.value.format === "page" ? `${outputTitle.value}\n\n${output.value}` : output.value;
  try {
    await navigator.clipboard.writeText(text);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2000);
  } catch {
    copied.value = false;
  }
}

function useExample() {
  form.value.source = EXAMPLE_SOURCE;
  form.value.specs = "600 × 600 mm\n800 × 800 mm\nR10 anti-slip";
}
function togglePoint(id: string) {
  const list = form.value.points;
  form.value.points = list.includes(id) ? list.filter((p) => p !== id) : [...list, id];
}
</script>

<template>
  <main class="page-shell localize-page">
    <header class="page-heading">
      <p class="eyebrow">
        实用工具 · 内容出海
      </p>
      <h1>出海内容本地化</h1>
      <p>贴上中文产品介绍，选目标国家，生成当地语言的产品页、社媒帖或 WhatsApp 短讯，同时标出直译到海外会出问题的说法。</p>
    </header>

    <div class="localize-layout">
      <form
        class="localize-form"
        aria-label="本地化条件"
        data-localize-form
        @submit.prevent
      >
        <div class="form-field">
          <label for="lz-source">中文产品介绍</label>
          <textarea
            id="lz-source"
            v-model="form.source"
            rows="5"
            maxlength="3000"
            placeholder="例：佛山工厂，专业生产瓷砖二十年，规格 600×600 mm……"
            data-localize-source
          />
          <button
            type="button"
            class="link-button"
            data-localize-example
            @click="useExample"
          >
            填入示例
          </button>
        </div>

        <div class="localize-form__row">
          <div class="form-field">
            <label for="lz-country">目标国家</label>
            <select
              id="lz-country"
              v-model="form.country"
              data-localize-country
            >
              <option
                v-for="c in COUNTRIES"
                :key="c.code"
                :value="c.code"
              >
                {{ c.name }}
              </option>
            </select>
          </div>
          <fieldset class="localize-seg">
            <legend>语言</legend>
            <label
              v-for="l in langs"
              :key="l"
              :class="{ 'is-active': form.lang === l }"
            ><input
              v-model="form.lang"
              type="radio"
              :value="l"
              :data-localize-lang="l"
            >{{ LANG_LABELS[l] }}</label>
          </fieldset>
        </div>

        <fieldset class="localize-seg localize-seg--wide">
          <legend>生成什么</legend>
          <label
            v-for="f in formats"
            :key="f"
            :class="{ 'is-active': form.format === f }"
          ><input
            v-model="form.format"
            type="radio"
            :value="f"
            :data-localize-format="f"
          ><span>{{ FORMAT_LABELS[f].title }}<small>{{ FORMAT_LABELS[f].hint }}</small></span></label>
        </fieldset>

        <div class="localize-form__row">
          <div class="form-field">
            <label for="lz-product">产品</label>
            <select
              id="lz-product"
              v-model="form.product"
            >
              <option
                v-for="p in PRODUCTS"
                :key="p.id"
                :value="p.id"
              >
                {{ p.zh }}
              </option>
              <option value="custom">
                其他（自己填外文名）
              </option>
            </select>
          </div>
          <div
            v-if="form.product === 'custom'"
            class="form-field"
          >
            <label for="lz-custom">产品外文名</label>
            <input
              id="lz-custom"
              v-model="form.customProduct"
              placeholder="如 roofing sheets"
            >
          </div>
        </div>

        <fieldset class="localize-points">
          <legend>卖点（可多选）</legend>
          <button
            v-for="p in SELLING_POINTS"
            :key="p.id"
            type="button"
            class="localize-chip"
            :aria-pressed="form.points.includes(p.id)"
            :data-localize-point="p.id"
            @click="togglePoint(p.id)"
          >
            {{ p.zh }}
          </button>
        </fieldset>

        <div class="form-field">
          <label for="lz-specs">规格（一行一条，原样保留）</label>
          <textarea
            id="lz-specs"
            v-model="form.specs"
            rows="3"
            placeholder="600 × 600 mm"
          />
        </div>

        <div class="localize-form__row">
          <div class="form-field">
            <label for="lz-company">公司名（外文）</label>
            <input
              id="lz-company"
              v-model="form.company"
              placeholder="留空则保留占位"
            >
          </div>
          <div class="form-field">
            <label for="lz-contact">联系方式</label>
            <input
              id="lz-contact"
              v-model="form.contact"
              placeholder="WhatsApp 或邮箱"
            >
          </div>
        </div>
      </form>

      <section
        class="localize-result"
        aria-labelledby="lz-result-title"
        data-localize-result
      >
        <div class="localize-result__head">
          <h2 id="lz-result-title">
            {{ FORMAT_LABELS[form.format].title }} · {{ LANG_LABELS[form.lang] }}
          </h2>
          <span
            class="localize-badge"
            :class="ai ? 'is-ai' : ''"
            data-localize-mode
          >{{ ai ? "AI 改写" : edited !== null ? "已手动修改" : "模板稿" }}</span>
        </div>
        <p
          v-if="form.format === 'page'"
          class="localize-result__title"
          data-localize-title
        >
          {{ outputTitle }}
        </p>
        <textarea
          v-model="output"
          class="localize-output"
          rows="14"
          aria-label="生成结果，可直接修改"
          data-localize-output
        />
        <div class="localize-actions">
          <button
            type="button"
            class="button-link"
            :disabled="aiLoading || (!form.source.trim() && !template.body)"
            data-localize-ai
            @click="rewriteWithAi"
          >
            <AppIcon
              name="pencil"
              :size="16"
            />
            {{ aiLoading ? "AI 改写中…" : "用 AI 按原文改写" }}
          </button>
          <button
            type="button"
            class="button-link button-link--quiet"
            data-localize-copy
            @click="copyOutput"
          >
            {{ copied ? "已复制" : "复制" }}
          </button>
        </div>
        <p
          v-if="aiError"
          class="check-hint check-hint--attention"
          role="status"
          data-localize-ai-error
        >
          {{ aiError }}
        </p>
        <p class="check-hint">
          模板稿只用你勾选的卖点和规格，不会翻译原文；“用 AI 按原文改写”会把原文和模板稿发给本站后端处理，不保存。发出前请自己核对数字和认证信息。
        </p>

        <div
          v-if="sourceFlags.length || (ai && ai.flags.length)"
          class="localize-flags"
          data-localize-source-flags
        >
          <h3>原文里直译会出问题的说法</h3>
          <ul>
            <li
              v-for="f in sourceFlags"
              :key="'s' + f.phrase"
            >
              <strong class="risk-high">“{{ f.phrase }}”</strong>
              <span>{{ f.why }}</span>
              <span class="localize-flags__fix">建议：{{ f.suggest }}</span>
            </li>
            <template v-if="ai">
              <li
                v-for="f in ai.flags"
                :key="'a' + f.phrase"
              >
                <strong class="risk-high">“{{ f.phrase }}”</strong>
                <span>{{ f.why }}</span>
                <span class="localize-flags__fix">AI 已改为：{{ f.suggest }}</span>
              </li>
            </template>
          </ul>
        </div>

        <div
          v-if="toneFlags.length"
          class="localize-flags localize-flags--tone"
          data-localize-tone-flags
        >
          <h3>成稿措辞检查</h3>
          <ul>
            <li
              v-for="f in toneFlags"
              :key="f.phrase"
            >
              <strong>“{{ f.phrase }}”</strong>
              <span>{{ f.why }}</span>
              <span class="localize-flags__fix">建议：{{ f.suggest }}</span>
            </li>
          </ul>
        </div>

        <div
          class="localize-tips"
          data-localize-tips
        >
          <h3>{{ country.name }} · 当地沟通习惯</h3>
          <ul>
            <li
              v-for="tip in country.tips"
              :key="tip"
            >
              {{ tip }}
            </li>
          </ul>
          <p class="check-hint">
            通用经验，供参考，具体请结合客户情况判断。
          </p>
        </div>
      </section>
    </div>
  </main>
</template>
