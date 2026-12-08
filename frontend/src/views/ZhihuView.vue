<script setup lang="ts">
// 知乎需求发现页：热榜看当下在聊什么，关键词搜索看目标品类真实在问什么，
// 可选的知乎登录只用于显示身份。
// 边界：本页所有内容都是用户生成内容，不是官方要求，也不会进入核查结论的引文。
import { onMounted, onUnmounted } from "vue";
import { ASSISTANT_AVAILABLE } from "@/api/client";
import { useZhihu } from "@/composables/useZhihu";

const PRESET_QUERIES = [
  "非洲 建材 清关",
  "肯尼亚 PVoC 认证",
  "尼日利亚 SONCAP 流程",
  "蒙巴萨 港口 转运",
];

const zhihu = useZhihu();

onMounted(() => {
  if (!ASSISTANT_AVAILABLE) return;
  void zhihu.loadHot(10);
  void zhihu.loadSession();
  void zhihu.loadQuota();
});

onUnmounted(() => {
  zhihu.abort();
});

function applyPreset(preset: string): void {
  zhihu.query.value = preset;
  void zhihu.recommendQuestions();
  void zhihu.searchQuestions();
}

function handleSearch(event: Event): void {
  event.preventDefault();
  void zhihu.searchQuestions();
}

function handleRecommend(event: Event): void {
  event.preventDefault();
  void zhihu.recommendQuestions();
}

function expiresInMinutes(expiresAt: number): number {
  return Math.max(0, Math.round((expiresAt * 1000 - Date.now()) / 60000));
}
</script>

<template>
  <main class="page-shell zhihu-page">
    <header class="page-heading">
      <p class="eyebrow">
        需求发现
      </p>
      <h1>知乎话题与需求</h1>
      <p>
        从知乎热榜和站内讨论里发现出海从业者真实在问的问题，用来决定下一条知识库条目写什么。
      </p>
    </header>

    <div
      class="review-notice zhihu-boundary"
      data-zhihu-boundary
      role="note"
    >
      <p>
        本页内容来自知乎社区（用户生成内容），<strong>不是官方要求，也不构成合规依据</strong>。
        出运核查的结论只采用知识库中带官方原文与核验日期的条目；两者不会混用。
      </p>
    </div>

    <p
      v-if="!ASSISTANT_AVAILABLE"
      class="assistant-service-note"
      data-zhihu-not-configured
      role="note"
    >
      本站静态页面暂未接入后端，知乎面板不可用。部署后端并配置地址后即可使用。
    </p>

    <!-- 登录态：只显示身份，不用于任何数据读取 -->
    <section
      v-if="ASSISTANT_AVAILABLE"
      class="zhihu-session"
      data-zhihu-session
      aria-label="知乎登录状态"
    >
      <template v-if="zhihu.authenticated.value && zhihu.user.value">
        <img
          v-if="zhihu.user.value.avatar_url"
          :src="zhihu.user.value.avatar_url"
          :alt="`${zhihu.user.value.name} 的头像`"
          class="zhihu-session__avatar"
          width="40"
          height="40"
          referrerpolicy="no-referrer"
          loading="lazy"
        >
        <div class="zhihu-session__meta">
          <p
            class="zhihu-session__name"
            data-zhihu-user-name
          >
            {{ zhihu.user.value.name }}
          </p>
          <p
            class="metadata"
            data-zhihu-user-expiry
          >
            授权约 {{ expiresInMinutes(zhihu.user.value.expires_at) }} 分钟后过期，过期后需重新授权
          </p>
        </div>
        <button
          type="button"
          data-zhihu-logout
          @click="zhihu.logout()"
        >
          退出登录
        </button>
      </template>
      <template v-else-if="zhihu.loginAvailable.value">
        <p class="field-hint">
          用知乎账号登录后可显示你的昵称与头像；登录不改变本页内容，也不会读取你的私密数据。
        </p>
        <button
          type="button"
          class="button-link"
          data-zhihu-login
          @click="zhihu.login()"
        >
          用知乎登录
        </button>
      </template>
      <p
        v-else
        class="field-hint"
        data-zhihu-login-unavailable
      >
        知乎登录未开放（后端未配置 App ID / App Key），热榜与搜索不受影响。
      </p>
    </section>

    <!-- 额度：热榜每日仅 2 次，必须让用户看得见，否则会以为页面坏了 -->
    <section
      v-if="ASSISTANT_AVAILABLE && zhihu.quotaGroups.value.length > 0"
      class="zhihu-section"
      data-zhihu-quota
      aria-labelledby="zhihu-quota-heading"
    >
      <h2 id="zhihu-quota-heading">
        今日剩余额度
      </h2>
      <p class="field-hint">
        知乎开放平台按自然日计额度。额度用尽时热榜会显示最近一次缓存，不报错。
      </p>
      <ul class="zhihu-quota">
        <li
          v-for="group in zhihu.quotaGroups.value"
          :key="group.api_id ?? group.name ?? 'unknown'"
          class="zhihu-quota__item"
          data-zhihu-quota-item
        >
          <span class="zhihu-quota__name">{{ group.name }}</span>
          <span class="metadata">
            {{ group.remaining ?? '—' }} / {{ group.total ?? '—' }}
          </span>
        </li>
      </ul>
    </section>

    <!-- 需求发现：先看平台推荐（问题发现额度），再看站内搜索（搜索额度） -->
    <section
      v-if="ASSISTANT_AVAILABLE"
      class="zhihu-section"
      aria-labelledby="zhihu-search-heading"
    >
      <h2 id="zhihu-search-heading">
        按关键词发现需求
      </h2>
      <form
        class="zhihu-search-form"
        novalidate
        @submit="handleSearch"
      >
        <label
          class="visually-hidden"
          for="zhihu-query"
        >知乎检索关键词</label>
        <input
          id="zhihu-query"
          v-model="zhihu.query.value"
          type="search"
          maxlength="80"
          placeholder="例如：肯尼亚 PVoC 认证"
          data-zhihu-query
        >
        <button
          type="submit"
          class="button-link"
          data-zhihu-search
          :disabled="zhihu.searchLoading.value"
        >
          {{ zhihu.searchLoading.value ? "检索中…" : "站内搜索" }}
        </button>
        <button
          type="button"
          data-zhihu-recommend
          :disabled="zhihu.recommendLoading.value"
          @click="handleRecommend"
        >
          {{ zhihu.recommendLoading.value ? "推荐中…" : "问题推荐" }}
        </button>
      </form>

      <div class="zhihu-presets">
        <button
          v-for="preset in PRESET_QUERIES"
          :key="preset"
          type="button"
          class="assistant-pill-btn"
          data-zhihu-preset
          @click="applyPreset(preset)"
        >
          {{ preset }}
        </button>
      </div>

      <!-- 问题推荐 -->
      <div
        v-if="zhihu.recommendError.value"
        class="async-state async-state--error"
        :data-zhihu-recommend-error="zhihu.recommendError.value.kind"
        role="alert"
      >
        <p>{{ zhihu.recommendError.value.message }}</p>
      </div>
      <template v-else-if="zhihu.recommends.value.length > 0">
        <h3 class="zhihu-subheading">
          平台推荐待回答问题
          <span
            v-if="zhihu.recommendStale.value"
            class="metadata"
          >（额度用尽，显示较早缓存）</span>
        </h3>
        <ol
          class="zhihu-list"
          data-zhihu-recommends
        >
          <li
            v-for="item in zhihu.recommends.value"
            :key="item.url"
            class="zhihu-card"
            data-zhihu-recommend-item
          >
            <a
              :href="item.url"
              target="_blank"
              rel="noopener noreferrer nofollow"
              class="zhihu-card__title"
            >{{ item.title }}</a>
            <button
              type="button"
              data-zhihu-open-answers
              @click="zhihu.openAnswers(item.url)"
            >
              查看回答摘要
            </button>
          </li>
        </ol>
      </template>
      <p
        v-else-if="zhihu.recommended.value && !zhihu.recommendLoading.value"
        class="field-hint"
      >
        该主题暂无推荐问题。
      </p>

      <div
        v-if="zhihu.searchError.value"
        class="async-state async-state--error"
        :data-zhihu-error="zhihu.searchError.value.kind"
        role="alert"
      >
        <p>{{ zhihu.searchError.value.message }}</p>
      </div>

      <template v-else-if="zhihu.questions.value.length > 0">
        <h3 class="zhihu-subheading">
          站内搜索结果
          <span
            v-if="zhihu.searchStale.value"
            class="metadata"
          >（额度用尽，显示较早缓存）</span>
        </h3>
        <ol
          class="zhihu-list"
          data-zhihu-questions
        >
          <li
            v-for="item in zhihu.questions.value"
            :key="item.url"
            class="zhihu-card"
            data-zhihu-question
          >
            <a
              :href="item.url"
              target="_blank"
              rel="noopener noreferrer nofollow"
              class="zhihu-card__title"
            >{{ item.title }}</a>
            <p
              v-if="item.excerpt"
              class="zhihu-card__excerpt"
            >
              {{ item.excerpt }}
            </p>
            <p class="metadata zhihu-card__meta">
              <span v-if="item.author_name">{{ item.author_name }}</span>
              <span v-if="item.vote_up_count !== null">赞同 {{ item.vote_up_count }}</span>
              <span v-if="item.comment_count !== null">评论 {{ item.comment_count }}</span>
              <span class="zhihu-card__tag">社区讨论</span>
            </p>
            <button
              type="button"
              data-zhihu-open-answers
              @click="zhihu.openAnswers(item.url)"
            >
              查看回答摘要
            </button>
          </li>
        </ol>
      </template>

      <p
        v-else-if="zhihu.searched.value && !zhihu.searchLoading.value"
        class="field-hint"
        data-zhihu-empty
      >
        该关键词在知乎站内没有检索到内容。换个说法或更具体的品类再试。
      </p>
    </section>

    <!-- 回答摘要：翻页严格按 next_offset -->
    <section
      v-if="zhihu.openQuestionUrl.value"
      class="zhihu-section"
      data-zhihu-answers
      aria-labelledby="zhihu-answers-heading"
    >
      <div class="zhihu-answers__header">
        <h2 id="zhihu-answers-heading">
          回答摘要
        </h2>
        <button
          type="button"
          data-zhihu-close-answers
          @click="zhihu.closeAnswers()"
        >
          收起
        </button>
      </div>

      <div
        v-if="zhihu.answersError.value"
        class="async-state async-state--error"
        role="alert"
      >
        <p>{{ zhihu.answersError.value.message }}</p>
      </div>

      <ul
        v-else
        class="zhihu-list"
      >
        <li
          v-for="(answer, index) in zhihu.answers.value"
          :key="`${index}-${answer.url ?? ''}`"
          class="zhihu-card"
          data-zhihu-answer
        >
          <p>{{ answer.summary }}</p>
          <a
            v-if="answer.url"
            :href="answer.url"
            target="_blank"
            rel="noopener noreferrer nofollow"
            class="metadata"
          >在知乎查看原回答</a>
        </li>
      </ul>

      <button
        v-if="zhihu.hasMoreAnswers.value"
        type="button"
        data-zhihu-more-answers
        :disabled="zhihu.answersLoading.value"
        @click="zhihu.loadMoreAnswers()"
      >
        {{ zhihu.answersLoading.value ? "加载中…" : "加载更多回答" }}
      </button>
    </section>

    <!-- 热榜：全站共享数据，后端已缓存 -->
    <section
      v-if="ASSISTANT_AVAILABLE"
      class="zhihu-section"
      aria-labelledby="zhihu-hot-heading"
    >
      <div class="zhihu-answers__header">
        <h2 id="zhihu-hot-heading">
          知乎热榜
        </h2>
        <span
          v-if="zhihu.hotCached.value"
          class="metadata"
          data-zhihu-hot-cached
        >{{ zhihu.hotStale.value ? "额度用尽，显示较早缓存" : "缓存结果" }}</span>
      </div>

      <div
        v-if="zhihu.hotError.value"
        class="async-state async-state--error"
        :data-zhihu-hot-error="zhihu.hotError.value.kind"
        role="alert"
      >
        <p>{{ zhihu.hotError.value.message }}</p>
        <div class="async-state__actions">
          <button
            type="button"
            data-zhihu-hot-retry
            @click="zhihu.loadHot(10)"
          >
            重试
          </button>
        </div>
      </div>

      <p
        v-else-if="zhihu.hotLoading.value"
        class="field-hint"
        role="status"
      >
        正在读取知乎热榜…
      </p>

      <ol
        v-else
        class="zhihu-list"
        data-zhihu-hot
      >
        <li
          v-for="item in zhihu.hotItems.value"
          :key="item.url"
          class="zhihu-card"
          data-zhihu-hot-item
        >
          <a
            :href="item.url"
            target="_blank"
            rel="noopener noreferrer nofollow"
            class="zhihu-card__title"
          >{{ item.title }}</a>
          <p
            v-if="item.summary"
            class="zhihu-card__excerpt"
          >
            {{ item.summary }}
          </p>
        </li>
      </ol>
    </section>
  </main>
</template>
