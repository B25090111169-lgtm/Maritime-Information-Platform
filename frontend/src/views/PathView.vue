<script setup lang="ts">
// 路径页：步骤按 order 升序，展示关联条目标题、原始步骤说明、核验状态、费用与周期。
import { computed } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import ReviewBadge from "@/components/ReviewBadge.vue";
import { orUnspecified } from "@/composables/review";
import { useAsyncData } from "@/composables/useAsyncData";

const route = useRoute();
const slug = computed(() => String(route.params.slug ?? ""));

const { data, status, error, reload } = useAsyncData(
  (signal) => api.path(slug.value, signal),
  { watch: () => slug.value },
);
</script>

<template>
  <main class="page-shell path-page">
    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取办理路径…"
      @retry="reload"
    >
      <template v-if="data">
        <header class="page-heading">
          <p class="eyebrow">
            办理路径
          </p>
          <h1>{{ data.title }}</h1>
          <p>{{ data.summary }}</p>
        </header>
        <ol class="path-steps">
          <li
            v-for="step in data.steps"
            :key="step.order"
            data-path-step
          >
            <article>
              <span class="step-number">第 {{ step.order }} 步</span>
              <h2>
                <RouterLink :to="`/e/${step.entry.slug}/`">
                  {{ step.entry.title }}
                </RouterLink>
              </h2>
              <p>{{ step.note }}</p>
              <ReviewBadge
                :state="step.entry.review_state"
                :last-verified="step.entry.last_verified"
              />
              <dl class="decision-facts">
                <div>
                  <dt>费用</dt>
                  <dd>{{ orUnspecified(step.entry.cost) }}</dd>
                </div>
                <div>
                  <dt>周期</dt>
                  <dd>{{ orUnspecified(step.entry.duration) }}</dd>
                </div>
              </dl>
            </article>
          </li>
        </ol>
      </template>
    </AsyncState>
  </main>
</template>
