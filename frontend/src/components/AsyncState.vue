<script setup lang="ts">
// 公共页面的四种状态：加载中、请求失败可重试、站内 404、空列表。
// 后端失败不会被伪装成“没有数据”。
import AppIcon from "@/components/AppIcon.vue";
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
      {{ props.loadingText ?? "正在读取内容…" }}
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
      内容读取失败
    </h2>
    <p>{{ props.error?.message ?? "接口暂时不可用。" }}这不代表站内没有相关内容。</p>
    <div class="async-state__actions">
      <button
        type="button"
        data-retry
        @click="emit('retry')"
      >
        重试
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
      页面未找到
    </h1>
    <p>该地址没有对应的公开内容，可能已变更、未发布或尚未公开。</p>
    <p class="async-state__actions">
      <RouterLink
        class="button-link"
        to="/"
      >
        返回首页
      </RouterLink>
      <RouterLink
        class="button-link button-link--quiet"
        to="/search/"
      >
        <AppIcon
          name="search"
          :size="20"
        />
        去搜索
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
      {{ props.emptyTitle ?? "没有找到匹配内容" }}
    </h2>
    <p>{{ props.emptyText ?? "可调整条件后重新查看。" }}</p>
    <slot name="empty-actions" />
  </section>

  <slot v-else-if="props.status === 'success'" />
</template>
