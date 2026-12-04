<script setup lang="ts">
// 条目详情：标题与标签 → 一句话结论 → 适用范围与正文 → 办理流程 → 费用与周期
// → 官方来源 → 常见坑 → 关联条目 → 纠错入口。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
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
          <dl class="decision-facts">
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
          <SourceList :sources="data.sources" />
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
          data-entry-section="related"
          aria-labelledby="entry-related"
        >
          <h2 id="entry-related">
            关联条目
          </h2>
          <RegisterTable
            v-if="data.related_entries.length > 0"
            :entries="data.related_entries"
          />
          <p v-else>
            暂无关联条目。
          </p>
        </section>

        <footer class="entry-correction">
          <RouterLink
            class="button-link"
            :to="{ path: '/submit/', query: { type: 'correction', entry: data.slug } }"
          >
            发现错误？提交纠错
          </RouterLink>
        </footer>
      </article>
    </AsyncState>
  </main>
</template>
