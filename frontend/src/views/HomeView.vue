<script setup lang="ts">
// 首页：工具优先。纯色深海蓝首屏的主角是出运核查表单（选进口国、填品类、开始核查），
// 首屏底边是证据条（来源记录数、条目数、国家数，链到来源页）。
// 之后白 / 灰分带交替：各国核心管控（白）→ 查条文（灰）→ 分类目录（白）→ 精选路径（灰）→ 近 7 天变更（白）→ 官方动态（灰，自动抓取）→ 最新核验（白），页面最底部是覆盖国家的跑马灯（英文名 + 国旗）。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import SearchBox from "@/components/SearchBox.vue";
import { CHANGE_TYPE_LABELS } from "@/composables/review";
import { computed, reactive } from "vue";
import { useRouter } from "vue-router";
import { useAsyncData } from "@/composables/useAsyncData";
import AppIcon from "@/components/AppIcon.vue";
import CountryControlCards from "@/components/CountryControlCards.vue";
import { EXAMPLE_QUERY } from "@/check/engine";

// 首屏底部三步流程卡
const HERO_STEPS: { icon: IconName; title: string; desc: string }[] = [
  { icon: "globe", title: "选进口国和货物", desc: "填两项条件，港口、HS 编码、证书可选填。" },
  { icon: "list-checks", title: "逐项核查", desc: "按官方原文核对认证、清关和港口要求。" },
  { icon: "file-text", title: "拿结论与清单", desc: "看能否装船、待办事项，复制清单发给货代。" },
];
import FlagIcon from "@/components/FlagIcon.vue";
import type { IconName } from "@/components/AppIcon.vue";
import { countryChinese, countryEnglish } from "@/data/countries";
import { fetchSummary, formatRunTime, homeItems, newItems } from "@/composables/policy";

const { data, status, error, reload } = useAsyncData((signal) => api.home(signal));

// 搜索框下方的常用查询：直达最常被问到的认证条目与港口页
const QUICK_LINKS = [
  { label: "尼日利亚 SONCAP", to: "/e/nigeria-soncap-building-materials/" },
  { label: "肯尼亚 PVoC", to: "/e/kenya-pvoc-building-materials/" },
  { label: "加纳进口检验", to: "/e/ghana-building-materials-conformity/" },
  { label: "蒙巴萨港", to: "/port/mombasa/" },
];

// 首屏“各国核心管控”：读取失败时整块不显示，不影响下方内容
const { data: controls } = useAsyncData((signal) => api.controls(signal));
const { data: ports } = useAsyncData((signal) => api.ports(signal));

// 官方动态：每日自动抓取的各国监管机构通知；读取失败或还没跑过时整块不显示
const { data: policy } = useAsyncData((signal) => api.policy(signal));
const policyItems = computed(() => (policy.value ? homeItems(policy.value, 5) : []));
const policyNewCount = computed(() => (policy.value ? newItems(policy.value).length : 0));
const policyStatus = computed(() => {
  const { ok, total } = fetchSummary(policy.value?.sources ?? []);
  return `最近一次抓取 ${formatRunTime(policy.value?.generatedAt ?? null)}（北京时间），${total} 个机构通知页抓到 ${ok} 个。`;
});

// 变更记录与“最新核验条目”多半是同一批条目，首页只放最近 3 条，其余去更新日志看
const RECENT_LIMIT = 3;

// 首屏证据条：真实统计（来源记录、公开条目、覆盖国家），读取失败时只显示文字说明
const { data: stats } = useAsyncData((signal) => api.stats(signal));

// 首屏核查表单：只收进口国与品类，其余条件（港口、阶段、HS、证书）到核查页再补
const router = useRouter();
const PRODUCT_SUGGESTIONS = ["瓷砖", "卫浴洁具", "钢材", "铝型材", "玻璃", "水泥"];
const checkForm = reactive({ to: "", product: "" });

function startCheck(event: Event): void {
  event.preventDefault();
  const query: Record<string, string> = {};
  if (checkForm.to) query.to = checkForm.to;
  const product = checkForm.product.trim();
  if (product) query.product = product;
  void router.push({ path: "/check/", query });
}

const recentChanges = computed(() => data.value?.recent_changes.slice(0, RECENT_LIMIT) ?? []);
const moreChanges = computed(() =>
  Math.max(0, (data.value?.recent_changes.length ?? 0) - RECENT_LIMIT),
);
</script>

<template>
  <main class="home-page">
    <section
      class="home-hero"
      aria-labelledby="home-title"
    >
      <!-- 装饰：荧光绿手绘箭头与短线，纯装饰不进读屏 -->
      <svg
        class="home-hero__doodle home-hero__doodle--loop"
        viewBox="0 0 160 120"
        aria-hidden="true"
        focusable="false"
      >
        <path d="M8 96c22 6 52-2 62-26 9-22-6-44-24-36-17 8-8 38 16 44 30 8 58-12 74-44" />
        <path d="M120 30l18 4-6 18" />
      </svg>
      <svg
        class="home-hero__doodle home-hero__doodle--hash"
        viewBox="0 0 60 60"
        aria-hidden="true"
        focusable="false"
      >
        <path d="M20 6l-6 48M42 6l-6 48M6 22h48M4 40h48" />
      </svg>

      <div class="home-hero__inner home-hero__layout">
        <div class="home-hero__copy">
          <p class="home-hero__eyebrow">
            跨境合规核查工具 · 首个品类：非洲建材
          </p>
          <h1 id="home-title">
            <span>查一票货</span><span>能不能<em>装船</em></span>
          </h1>
          <p class="home-hero__intro">
            选进口国、填品类，按官方原文逐项核对认证、清关和港口要求，当场给出结论、待办清单和每一条依据。
          </p>
        </div>

        <div class="home-check__wrap">
          <!-- 旋转环形徽章：纯装饰 -->
          <svg
            class="home-hero__badge"
            viewBox="0 0 200 200"
            aria-hidden="true"
            focusable="false"
          >
            <defs>
              <path
                id="home-badge-ring"
                d="M100 100m-74 0a74 74 0 1 1 148 0a74 74 0 1 1 -148 0"
              />
            </defs>
            <circle
              cx="100"
              cy="100"
              r="98"
            />
            <g class="home-hero__badge-ring">
              <text>
                <textPath href="#home-badge-ring">免费核查 · FREE CHECK · 不用注册 · NO SIGN-UP ·</textPath>
              </text>
            </g>
            <path
              class="home-hero__badge-arrow"
              d="M70 120c10-26 22-40 30-30s-14 26-2 30 22-18 30-34m0 0l-14 4m14-4l2 14"
            />
          </svg>
          <form
            class="home-check"
            aria-labelledby="home-check-title"
            data-home-check-form
            @submit="startCheck"
          >
            <div class="home-check__head">
              <h2 id="home-check-title">
                出运核查
              </h2>
              <span class="home-check__tag">规则核查 · 不上传输入</span>
            </div>
            <div class="form-field">
              <label for="home-check-to">进口国</label>
              <select
                id="home-check-to"
                v-model="checkForm.to"
                data-home-check-field="to"
              >
                <option value="">
                  还没确定
                </option>
                <option
                  v-for="c in controls ?? []"
                  :key="c.code"
                  :value="c.code"
                >
                  {{ c.name }}
                </option>
              </select>
            </div>
            <div class="form-field">
              <label for="home-check-product">品类 / 产品</label>
              <input
                id="home-check-product"
                v-model="checkForm.product"
                list="home-check-products"
                maxlength="60"
                placeholder="如：瓷砖 600×600"
                autocomplete="off"
                data-home-check-field="product"
              >
              <datalist id="home-check-products">
                <option
                  v-for="item in PRODUCT_SUGGESTIONS"
                  :key="item"
                  :value="item"
                />
              </datalist>
            </div>
            <button
              class="home-check__submit"
              type="submit"
              data-home-check
            >
              <AppIcon
                name="list-checks"
                :size="20"
              />
              开始核查
            </button>
            <div class="home-check__more">
              <RouterLink
                :to="{ path: '/check/', query: EXAMPLE_QUERY }"
                data-home-check-example
              >
                看示例：瓷砖 → 乌干达
              </RouterLink>
              <RouterLink to="/check/">
                更多条件（港口、HS、证书）
              </RouterLink>
            </div>
          </form>
        </div>
      </div>

      <div class="home-steps-wrap">
        <ol
          class="home-steps"
          aria-label="三步拿到结论"
          data-home-steps
        >
          <li
            v-for="(step, index) in HERO_STEPS"
            :key="step.title"
            class="home-step"
          >
            <span
              class="home-step__icon"
              aria-hidden="true"
            >
              <AppIcon
                :name="step.icon"
                :size="24"
              />
            </span>
            <div class="home-step__text">
              <p class="home-step__label">
                STEP {{ index + 1 }}
              </p>
              <p class="home-step__title">
                {{ step.title }}
              </p>
              <p class="home-step__desc">
                {{ step.desc }}
              </p>
            </div>
          </li>
        </ol>
      </div>

      <div
        class="home-hero__evidence"
        data-home-evidence
      >
        <div class="home-hero__evidence-inner">
          <dl
            v-if="stats"
            class="home-hero__evidence-facts"
          >
            <div>
              <dt>官方来源记录</dt>
              <dd data-home-source-count>
                {{ stats.source_count }}
              </dd>
            </div>
            <div>
              <dt>核查条目</dt>
              <dd>{{ stats.public_entry_count }}</dd>
            </div>
            <div v-if="controls && controls.length > 0">
              <dt>覆盖进口国</dt>
              <dd>{{ controls.length }}</dd>
            </div>
          </dl>
          <p class="home-hero__evidence-text">
            每个结论都回到官方原文：逐条附原文引用和核验日期，来源没写的不推断。
          </p>
          <RouterLink
            class="home-hero__evidence-link"
            to="/sources/"
          >
            查看全部来源
            <AppIcon
              name="arrow-right"
              :size="16"
            />
          </RouterLink>
        </div>
      </div>
    </section>

    <section
      v-if="controls && controls.length > 0"
      class="home-band home-controls"
      aria-labelledby="controls-title"
    >
      <div class="page-shell">
        <div class="section-heading">
          <h2 id="controls-title">
            各国核心管控
          </h2>
          <p class="section-heading__note">
            核查用到的规则底稿
          </p>
        </div>
        <CountryControlCards
          :controls="controls"
          :ports="ports"
          scroll
        />
      </div>
    </section>

    <section
      class="home-band home-band--subtle home-search"
      aria-labelledby="search-title"
    >
      <div class="page-shell">
        <div class="section-heading">
          <h2 id="search-title">
            只想查某条规定
          </h2>
          <p class="section-heading__note">
            检索条文与来源
          </p>
        </div>
        <SearchBox />
        <nav
          class="home-search__quick"
          aria-label="常用查询"
        >
          <RouterLink
            v-for="link in QUICK_LINKS"
            :key="link.to"
            :to="link.to"
          >
            {{ link.label }}
          </RouterLink>
          <RouterLink to="/tools/fx/">
            换汇比较（人民币→港币）
          </RouterLink>
        </nav>
      </div>
    </section>

    <AsyncState
      :status="status"
      :error="error"
      @retry="reload"
    >
      <template v-if="data">
        <section
          class="home-band home-section"
          aria-labelledby="category-title"
        >
          <div class="page-shell">
            <div class="section-heading">
              <h2 id="category-title">
                分类目录
              </h2>
              <p class="section-heading__note">
                按事项浏览
              </p>
            </div>
            <ul class="category-index">
              <li
                v-for="category in data.categories"
                :key="category.id"
              >
                <RouterLink :to="`/c/${category.slug}/`">
                  {{ category.name }}
                  <AppIcon
                    name="chevron-right"
                    :size="20"
                  />
                </RouterLink>
              </li>
            </ul>
          </div>
        </section>

        <section
          class="home-band home-band--subtle home-section"
          data-home-paths
          aria-labelledby="path-title"
        >
          <div class="page-shell">
            <div class="section-heading">
              <h2 id="path-title">
                精选路径
              </h2>
              <p class="section-heading__note">
                按办理顺序浏览
              </p>
            </div>
            <div class="path-index">
              <article
                v-for="path in data.featured_paths"
                :key="path.slug"
              >
                <h3>
                  <RouterLink :to="`/p/${path.slug}/`">
                    {{ path.title }}
                    <AppIcon
                      name="chevron-right"
                      :size="20"
                    />
                  </RouterLink>
                </h3>
                <p>{{ path.summary }}</p>
              </article>
            </div>
          </div>
        </section>

        <section
          class="home-band home-band--ruled home-section"
          data-home-changes
          aria-labelledby="changes-title"
        >
          <div class="page-shell">
            <div class="section-heading">
              <h2 id="changes-title">
                近 7 天政策变更
              </h2>
              <p class="section-heading__note">
                内容更新记录
              </p>
            </div>
            <p class="entry-meta-note">
              此处只统计本站内容的变更记录，不是对政策的实时监测；各国官方新通知见下方“官方动态”（每日自动抓取，待核实），请以主管机构发布为准。
            </p>
            <ol
              v-if="recentChanges.length > 0"
              class="change-list"
            >
              <li
                v-for="change in recentChanges"
                :key="change.id"
              >
                <div class="change-list__meta">
                  <time :datetime="change.date">{{ change.date }}</time>
                  <span>{{ CHANGE_TYPE_LABELS[change.change_type] }}</span>
                </div>
                <div>
                  <h3>
                    <RouterLink :to="`/e/${change.entry_slug}/`">
                      {{ change.entry_title }}
                      <AppIcon
                        name="chevron-right"
                        :size="16"
                      />
                    </RouterLink>
                  </h3>
                  <p>{{ change.after }}</p>
                </div>
              </li>
            </ol>
            <p v-else>
              近 7 天没有已记录的内容变更。
            </p>
            <RouterLink
              class="section-more"
              to="/changelog/"
            >
              {{ moreChanges > 0 ? `查看全部更新日志（另有 ${moreChanges} 条）` : "查看全部更新日志" }}
              <AppIcon
                name="arrow-right"
                :size="16"
              />
            </RouterLink>
          </div>
        </section>

        <section
          v-if="policy && policy.sources.length > 0"
          class="home-band home-band--subtle home-section"
          data-home-updates
          aria-labelledby="updates-title"
        >
          <div class="page-shell">
            <div class="section-heading">
              <h2 id="updates-title">
                官方动态
              </h2>
              <p class="section-heading__note">
                每日自动抓取 · 待核实
              </p>
            </div>
            <p class="home-updates__status">
              {{ policyStatus }}
              <strong v-if="policyNewCount > 0">有 {{ policyNewCount }} 条新通知待核对。</strong>
              以下为官方页面原标题，未经人工核实。
            </p>
            <ol class="change-list">
              <li
                v-for="item in policyItems"
                :key="item.id"
              >
                <div class="change-list__meta">
                  <time :datetime="item.publishedAt ?? item.firstSeen">{{ item.publishedAt ?? `${item.firstSeen} 记录` }}</time>
                  <span>{{ item.baseline ? countryChinese(item.country) : "新发现" }}</span>
                </div>
                <div>
                  <h3>
                    <a
                      :href="item.url"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {{ item.title }}
                      <AppIcon
                        name="external-link"
                        :size="16"
                      />
                    </a>
                  </h3>
                  <p>{{ item.agency }}</p>
                </div>
              </li>
            </ol>
            <RouterLink
              class="section-more"
              to="/updates/"
            >
              查看全部官方动态与抓取状态
              <AppIcon
                name="arrow-right"
                :size="16"
              />
            </RouterLink>
          </div>
        </section>

        <section
          class="home-band home-band--ruled home-section"
          aria-labelledby="latest-title"
        >
          <div class="page-shell">
            <div class="section-heading">
              <h2 id="latest-title">
                最新核验条目
              </h2>
              <p class="section-heading__note">
                按核验日期排序
              </p>
            </div>
            <div data-home-latest>
              <RegisterTable :entries="data.latest_entries" />
            </div>
          </div>
        </section>
      </template>
    </AsyncState>
    <section
      v-if="controls && controls.length > 0"
      class="country-marquee"
      aria-label="覆盖国家"
      data-country-marquee
    >
      <div class="country-marquee__track">
        <ul
          v-for="copy in 2"
          :key="copy"
          class="country-marquee__list"
          :aria-hidden="copy === 2 ? 'true' : undefined"
        >
          <li
            v-for="c in controls"
            :key="c.code"
          >
            <RouterLink
              :to="`/country/${c.code}/`"
              :tabindex="copy === 2 ? -1 : undefined"
            >
              <FlagIcon
                :code="c.code"
                :width="45"
              />
              <span lang="en">{{ countryEnglish(c.code) }}</span>
            </RouterLink>
          </li>
        </ul>
      </div>
    </section>
  </main>
</template>
