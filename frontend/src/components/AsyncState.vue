<script setup lang="ts">
// 公共页面的四种状态：加载中、请求失败可重试、站内 404、空列表。
// 后端失败不会被伪装成“没有数据”。
import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";
import type { ApiError } from "@/api/client";
import type { AsyncStatus } from "@/composables/useAsyncData";

const props = defineProps<{
  status: AsyncStatus;
  error?: ApiError | null;
  loadingText?: string;
  emptyTitle?: string;
  emptyText?: string;
  isEmpty?: boolean;
}>();

const emit = defineEmits<{ retry: [] }>();
</script>

<template>
  <div
    v-if="props.status === 'loading' || props.status === 'idle'"
    class="skeleton-card"
    data-async-loading
    role="status"
    aria-live="polite"
  >
    <p class="skeleton-card__label">
      {{ props.loadingText ?? t("async.loading") }}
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

  <section
    v-else-if="props.status === 'error'"
    class="async-state async-state--error"
    data-async-error
    role="alert"
  >
    <h2>
      <AppIcon
        name="triangle-alert"
        :size="20"
      />
      {{ t("async.errorTitle") }}
    </h2>
    <p>{{ props.error?.message ?? t("async.errorFallback") }}{{ t("async.errorSuffix") }}</p>
    <div class="async-state__actions">
      <button
        type="button"
        data-retry
        @click="emit('retry')"
      >
        {{ t("async.retry") }}
      </button>
    </div>
  </section>

  <section
    v-else-if="props.status === 'notfound'"
    class="not-found-page"
    data-async-notfound
    aria-labelledby="async-notfound-title"
  >
    <p class="eyebrow">
      404
    </p>
    <h1 id="async-notfound-title">
      {{ t("notFound.title") }}
    </h1>
    <p>{{ t("notFound.asyncText") }}</p>
    <p class="async-state__actions">
      <RouterLink
        class="button-link"
        to="/"
      >
        {{ t("notFound.home") }}
      </RouterLink>
      <RouterLink
        class="button-link button-link--quiet"
        to="/search/"
      >
        <AppIcon
          name="search"
          :size="20"
        />
        {{ t("notFound.search") }}
      </RouterLink>
    </p>
  </section>

  <section
    v-else-if="props.status === 'success' && props.isEmpty"
    class="empty-state"
    data-async-empty
  >
    <h2>
      <AppIcon
        name="search"
        :size="20"
      />
      {{ props.emptyTitle ?? t("async.emptyTitle") }}
    </h2>
    <p>{{ props.emptyText ?? t("async.emptyText") }}</p>
    <slot name="empty-actions" />
  </section>

  <slot v-else-if="props.status === 'success'" />
</template>
