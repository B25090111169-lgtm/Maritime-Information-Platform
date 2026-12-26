<script setup lang="ts">
import PaidSection from "@/components/PaidSection.vue";
// 条目详情：标题与标签 → 一句话结论 → 适用范围与正文 → 办理流程 → 费用与周期
// → 官方来源 → 常见坑 → 关联条目 → 纠错入口。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import AppIcon from "@/components/AppIcon.vue";
import EntryBody from "@/components/EntryBody.vue";
import RegisterTable from "@/components/RegisterTable.vue";
import ReviewBadge from "@/components/ReviewBadge.vue";
import ReviewNotice from "@/components/ReviewNotice.vue";
import SourceList from "@/components/SourceList.vue";
import { orUnspecified } from "@/composables/review";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const slug = computed(() => String(route.params.slug ?? ""));

const { data, status, error, reload } = useAsyncData(
  (signal) => api.entry(slug.value, signal),
  { watch: () => slug.value },
);

// 本页目录：手机上条目很长，用一条吸顶的横向目录跳转到各节，并高亮当前所在的节
const tocItems = computed(() => {
  const entry = data.value;
  if (!entry) return [];
  return [
    { id: "entry-summary", label: "结论" },
    { id: "entry-scope", label: "适用范围" },
    { id: "entry-steps", label: "办理流程", count: entry.steps.length },
    { id: "entry-cost", label: "费用周期" },
    { id: "entry-sources", label: "官方来源", count: entry.sources.length },
    { id: "entry-pitfalls", label: "常见坑", count: entry.pitfalls.length },
    ...(entry.related_entries.length > 0
      ? [{ id: "entry-related", label: "关联条目", count: entry.related_entries.length }]
      : []),
  ];
});

const activeSection = ref("entry-summary");
// 当前节 = 顶部已越过目录条下沿的最后一节；还没滚到任何一节时高亮第一项
const ACTIVE_OFFSET = 140;
let frame = 0;

function updateActive() {
  frame = 0;
  let current = tocItems.value[0]?.id ?? "entry-summary";
  for (const item of tocItems.value) {
    const section = document.getElementById(item.id)?.closest("section");
    if (section && section.getBoundingClientRect().top <= ACTIVE_OFFSET) current = item.id;
  }
  // 滚到页底时最后几节可能够不到顶部，直接高亮最后一项
  const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
  if (atBottom && window.scrollY > 0) current = tocItems.value.at(-1)?.id ?? current;
  activeSection.value = current;
}

function onScroll() {
  if (!frame) frame = requestAnimationFrame(updateActive);
}

onMounted(() => window.addEventListener("scroll", onScroll, { passive: true }));

const tocNav = ref<HTMLElement | null>(null);
watch(activeSection, async () => {
  await nextTick();
  const nav = tocNav.value;
  const link = nav?.querySelector<HTMLElement>("[aria-current='location']");
  if (!nav || !link || nav.scrollWidth <= nav.clientWidth) return;
  nav.scrollTo({ left: Math.max(0, link.offsetLeft - 16), behavior: "smooth" });
});

watch(
  data,
  async (entry) => {
    if (!entry) return;
    await nextTick();
    updateActive();
  },
  { flush: "post" },
);

onBeforeUnmount(() => {
  window.removeEventListener("scroll", onScroll);
  if (frame) cancelAnimationFrame(frame);
});

function jumpTo(id: string) {
  const target = document.getElementById(id);
  if (!target) return;
  target.closest("section")?.scrollIntoView({ behavior: "smooth", block: "start" });
  history.replaceState(history.state, "", `#${id}`);
}
</script>

<template>
  <main class="page-shell entry-page">
    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取条目…"
      @retry="reload"
    >
      <article v-if="data">
        <header class="entry-header">
          <p class="eyebrow">
            决策条目
          </p>
          <h1>{{ data.title }}</h1>
          <div
            class="entry-tags"
            aria-label="条目标签"
          >
            <RouterLink :to="`/c/${data.category.slug}/`">
              {{ data.category.name }}
            </RouterLink>
            <RouterLink
              v-for="code in data.countries"
              :key="code"
              :to="`/country/${code}/`"
            >
              {{ code }}
            </RouterLink>
            <span
              v-for="industry in data.industries"
              :key="industry"
            >{{ industry }}</span>
            <span
              v-for="audience in data.audience"
              :key="audience"
            >{{ audience }}</span>
          </div>
          <ReviewBadge
            :state="data.review_state"
            :last-verified="data.last_verified"
          />
          <ReviewNotice
            :state="data.review_state"
            :review-due-date="data.review_due_date"
          />
          <p
            v-if="data.effective_from"
            class="entry-meta-note"
          >
            生效日期 {{ data.effective_from }}（与核验日期不同，核验日期为本站记录日期）
          </p>
        </header>

        <nav
          ref="tocNav"
          class="entry-toc"
          aria-label="本页目录"
        >
          <a
            v-for="item in tocItems"
            :key="item.id"
            :href="`#${item.id}`"
            :aria-current="activeSection === item.id ? 'location' : undefined"
            @click.prevent="jumpTo(item.id)"
          >
            {{ item.label }}<span
              v-if="item.count"
              class="entry-toc__count"
            >{{ item.count }}</span>
          </a>
        </nav>

        <section
          data-entry-section="summary"
          aria-labelledby="entry-summary"
        >
          <h2 id="entry-summary">
            一句话结论
          </h2>
          <p>{{ data.summary }}</p>
        </section>

        <section
          data-entry-section="scope"
          aria-labelledby="entry-scope"
        >
          <h2 id="entry-scope">
            适用范围
          </h2>
          <p>{{ data.scope }}</p>
          <EntryBody :body-md="data.body_md" />
        </section>

        <section
          data-entry-section="steps"
          aria-labelledby="entry-steps"
        >
          <h2 id="entry-steps">
            办理流程
          </h2>
          <ol class="procedure-list">
            <li
              v-for="step in data.steps"
              :key="step.order"
            >
              <span class="step-number">第 {{ step.order }} 步</span>
              <h3>{{ step.title }}</h3>
              <p>{{ step.detail }}</p>
            </li>
          </ol>
        </section>

        <section
          data-entry-section="cost-duration"
          aria-labelledby="entry-cost"
        >
          <h2 id="entry-cost">
            费用与周期
          </h2>
          <dl class="decision-facts decision-facts--entry">
            <div>
              <dt>费用</dt>
              <dd>{{ orUnspecified(data.cost) }}</dd>
            </div>
            <div>
              <dt>周期</dt>
              <dd>{{ orUnspecified(data.duration) }}</dd>
            </div>
          </dl>
        </section>

        <section
          data-entry-section="sources"
          aria-labelledby="entry-sources"
        >
          <h2 id="entry-sources">
            官方来源
          </h2>
          <SourceList
            :sources="data.sources"
            :initial-count="4"
          />
          <RouterLink
            v-if="data.countries.length === 1"
            class="section-more"
            :to="{ path: '/check/', query: { to: data.countries[0] } }"
            data-entry-check
          >
            用这条规则核查一票货
            <AppIcon
              name="arrow-right"
              :size="16"
            />
          </RouterLink>
        </section>

        <section
          data-entry-section="pitfalls"
          aria-labelledby="entry-pitfalls"
        >
          <h2 id="entry-pitfalls">
            常见坑
          </h2>
          <ul class="pitfall-list">
            <li
              v-for="pitfall in data.pitfalls"
              :key="pitfall"
            >
              {{ pitfall }}
            </li>
          </ul>
        </section>

        <section
          v-if="data.related_entries.length > 0"
          data-entry-section="related"
          aria-labelledby="entry-related"
        >
          <h2 id="entry-related">
            关联条目
          </h2>
          <RegisterTable :entries="data.related_entries" />
        </section>

        <PaidSection :slug="data.slug" />

        <footer class="entry-correction">
          <RouterLink
            class="button-link"
            :to="{ path: '/submit/', query: { type: 'correction', entry: data.slug } }"
          >
            <AppIcon
              name="pencil"
              :size="20"
            />
            发现错误？提交纠错
          </RouterLink>
        </footer>
      </article>
    </AsyncState>
  </main>
</template>
