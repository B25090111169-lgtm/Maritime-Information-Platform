<script setup lang="ts">
// 会员中心：会员状态、开通方式、退出登录。
import { computed, watchEffect } from "vue";
import { useRouter } from "vue-router";
import { AFDIAN_URL, formatDate, MEMBERSHIP_ENABLED } from "@/api/member";
import { useSession } from "@/composables/session";

const router = useRouter();
const { user, loaded, refresh, logout } = useSession();

watchEffect(() => {
  if (MEMBERSHIP_ENABLED && loaded.value && !user.value) {
    void router.replace({ path: "/login/", query: { next: "/account/" } });
  }
});

const membership = computed(() => user.value?.membership ?? null);
const expired = computed(() => !!membership.value?.expiresAt && !membership.value.active);

async function signOut() {
  await logout();
  await router.push("/");
}
</script>

<template>
  <main class="page-shell member-page">
    <header class="page-heading">
      <p class="eyebrow">
        会员
      </p>
      <h1>我的会员</h1>
    </header>

    <section
      v-if="!MEMBERSHIP_ENABLED"
      class="member-card"
      data-member-disabled
    >
      <h2>会员功能即将开放</h2>
      <p>登录和会员服务还在准备中，开放后会在这里通知。</p>
    </section>

    <template v-else-if="user">
      <section
        class="member-card member-status"
        :class="{ 'is-active': membership?.active }"
        data-member-status
      >
        <p class="member-account">
          登录邮箱：<strong>{{ user.email }}</strong>
        </p>
        <template v-if="membership?.active">
          <h2>会员有效</h2>
          <p>到期日：{{ formatDate(membership.expiresAt) }}。会员深度内容已解锁，可在条目页底部阅读。</p>
        </template>
        <template v-else>
          <h2>{{ expired ? "会员已到期" : "还不是会员" }}</h2>
          <p v-if="expired">
            到期日：{{ formatDate(membership?.expiresAt ?? null) }}。续费后立即恢复。
          </p>
          <p v-else>
            开通后可阅读条目的会员深度内容（费用测算、实操清单、原文要点等）。
          </p>
        </template>
      </section>

      <section
        class="member-card"
        data-member-join
      >
        <h2>{{ membership?.active ? "续费" : "开通会员" }}</h2>
        <ol class="member-steps">
          <li>
            <span>在爱发电选择会员档位并付款。</span>
            <a
              v-if="AFDIAN_URL"
              class="button-link member-primary"
              :href="AFDIAN_URL"
              target="_blank"
              rel="noopener noreferrer"
            >去爱发电开通</a>
            <span
              v-else
              class="member-note"
            >（开通链接即将公布）</span>
          </li>
          <li>付款时在<strong>留言</strong>里填写本站登录邮箱：<strong>{{ user.email }}</strong></li>
          <li>
            付款成功后几分钟内自动开通，
            <button
              type="button"
              class="link-button"
              @click="refresh()"
            >
              刷新会员状态
            </button>
          </li>
        </ol>
        <p class="member-note">
          忘了填留言或几分钟后仍未开通？请通过“提交线索”页联系维护者，附上爱发电订单号，人工开通。
        </p>
      </section>

      <p>
        <button
          type="button"
          class="link-button"
          data-logout
          @click="signOut"
        >
          退出登录
        </button>
      </p>
    </template>

    <p
      v-else
      class="member-note"
    >
      正在读取登录状态…
    </p>
  </main>
</template>
