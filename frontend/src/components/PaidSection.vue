<script setup lang="ts">
// 条目页底部的会员深度内容：有付费补充的条目才显示。
// 未登录 / 非会员只看到标题和开通入口；正文只从服务器返回，不在静态文件里。
import { ref, watch } from "vue";
import { fetchPaid, fetchPaidIndex, MEMBERSHIP_ENABLED, type PaidContent } from "@/api/member";
import EntryBody from "@/components/EntryBody.vue";
import { useSession } from "@/composables/session";

const props = defineProps<{ slug: string }>();
const { user, loaded } = useSession();

const title = ref<string | null>(null);
const state = ref<"idle" | "loading" | "ok" | "login" | "member" | "error">("idle");
const content = ref<PaidContent | null>(null);

async function load() {
  title.value = null;
  content.value = null;
  if (!MEMBERSHIP_ENABLED) return;
  try {
    const items = await fetchPaidIndex();
    title.value = items.find((item) => item.slug === props.slug)?.title ?? null;
  } catch {
    title.value = null;
  }
  if (!title.value || !loaded.value) return;
  if (!user.value) {
    state.value = "login";
    return;
  }
  state.value = "loading";
  try {
    const result = await fetchPaid(props.slug);
    if (result.status === "ok") {
      content.value = result.content;
      state.value = "ok";
    } else if (result.status === "missing") {
      title.value = null;
    } else {
      state.value = result.status;
    }
  } catch {
    state.value = "error";
  }
}

watch([() => props.slug, loaded, () => user.value?.email, () => user.value?.membership.active], load, {
  immediate: true,
});
</script>

<template>
  <section
    v-if="MEMBERSHIP_ENABLED && title"
    class="entry-section paid-section"
    :class="{ 'is-locked': state !== 'ok' }"
    aria-labelledby="entry-paid"
    data-entry-section="paid"
  >
    <p class="eyebrow">
      会员深度内容
    </p>
    <h2 id="entry-paid">
      {{ title }}
    </h2>

    <EntryBody
      v-if="state === 'ok' && content"
      :body-md="content.bodyMd"
    />

    <div
      v-else-if="state === 'login' || state === 'member'"
      class="paid-lock"
      data-paid-lock
    >
      <p v-if="state === 'login'">
        这部分是会员内容。登录并开通会员后即可阅读。
      </p>
      <p v-else>
        这部分是会员内容，开通会员后即可阅读。
      </p>
      <div class="member-actions">
        <RouterLink
          v-if="state === 'login'"
          class="button-link member-primary"
          :to="{ path: '/login/', query: { next: `/e/${slug}/` } }"
        >
          登录
        </RouterLink>
        <RouterLink
          class="button-link"
          :class="{ 'button-link--quiet': state === 'login' }"
          to="/account/"
        >
          开通会员
        </RouterLink>
      </div>
    </div>

    <p
      v-else-if="state === 'error'"
      class="member-error"
    >
      会员内容读取失败，请刷新重试。
    </p>
    <p
      v-else
      class="member-note"
    >
      正在读取…
    </p>
  </section>
</template>
