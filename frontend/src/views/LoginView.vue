<script setup lang="ts">
// 邮箱验证码登录：网易、QQ、Gmail 等任何邮箱都能收；不用密码。
import { computed, onBeforeUnmount, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { MEMBERSHIP_ENABLED, MemberApiError, requestCode, verifyCode } from "@/api/member";
import { useSession } from "@/composables/session";

const route = useRoute();
const router = useRouter();
const session = useSession();

const email = ref("");
const code = ref("");
const step = ref<"email" | "code">("email");
const busy = ref(false);
const error = ref("");
const devCode = ref("");
const cooldown = ref(0);
let timer: ReturnType<typeof setInterval> | undefined;

const next = computed(() => {
  const raw = typeof route.query.next === "string" ? route.query.next : "";
  // 只允许站内相对地址，防止跳到外站
  return raw.startsWith("/") && !raw.startsWith("//") ? raw : "/account/";
});

function startCooldown() {
  cooldown.value = 60;
  clearInterval(timer);
  timer = setInterval(() => {
    cooldown.value -= 1;
    if (cooldown.value <= 0) clearInterval(timer);
  }, 1000);
}
onBeforeUnmount(() => clearInterval(timer));

async function sendCode(event?: Event) {
  event?.preventDefault();
  error.value = "";
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim())) {
    error.value = "请填写正确的邮箱地址";
    return;
  }
  busy.value = true;
  try {
    const result = await requestCode(email.value.trim());
    devCode.value = result.devCode ?? "";
    step.value = "code";
    startCooldown();
  } catch (e) {
    error.value = e instanceof MemberApiError ? e.message : "发送失败，请稍后再试";
  } finally {
    busy.value = false;
  }
}

async function submitCode(event: Event) {
  event.preventDefault();
  error.value = "";
  if (!/^\d{6}$/.test(code.value.trim())) {
    error.value = "请输入邮件里的 6 位数字验证码";
    return;
  }
  busy.value = true;
  try {
    await verifyCode(email.value.trim(), code.value.trim());
    await session.refresh();
    await router.replace(next.value);
  } catch (e) {
    error.value = e instanceof MemberApiError ? e.message : "登录失败，请稍后再试";
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <main class="page-shell member-page">
    <header class="page-heading">
      <p class="eyebrow">
        会员
      </p>
      <h1>邮箱登录</h1>
      <p>不用设置密码。填写邮箱，我们会发一封带 6 位验证码的邮件，网易、QQ、Gmail 等邮箱都可以。</p>
    </header>

    <section
      v-if="!MEMBERSHIP_ENABLED"
      class="member-card"
      data-member-disabled
    >
      <h2>会员功能即将开放</h2>
      <p>登录和会员服务还在准备中，开放后会在这里通知。</p>
    </section>

    <section
      v-else
      class="member-card member-login"
      aria-label="登录表单"
    >
      <form
        v-if="step === 'email'"
        novalidate
        data-login-email
        @submit="sendCode"
      >
        <div class="form-field">
          <label for="login-email">邮箱地址</label>
          <input
            id="login-email"
            v-model="email"
            type="email"
            name="email"
            autocomplete="email"
            inputmode="email"
            placeholder="例如 name@qq.com"
            :aria-invalid="error ? 'true' : undefined"
            required
          >
        </div>
        <button
          class="button-link member-primary"
          type="submit"
          :disabled="busy"
        >
          {{ busy ? "正在发送…" : "发送验证码" }}
        </button>
      </form>

      <form
        v-else
        novalidate
        data-login-code
        @submit="submitCode"
      >
        <p class="member-note">
          验证码已发送到 <strong>{{ email.trim() }}</strong>，10 分钟内有效。没收到请看看垃圾邮件箱。
        </p>
        <p
          v-if="devCode"
          class="member-dev"
          data-dev-code
        >
          本地开发模式，验证码：{{ devCode }}
        </p>
        <div class="form-field">
          <label for="login-code">6 位验证码</label>
          <input
            id="login-code"
            v-model="code"
            type="text"
            name="code"
            autocomplete="one-time-code"
            inputmode="numeric"
            maxlength="6"
            placeholder="123456"
            :aria-invalid="error ? 'true' : undefined"
            required
          >
        </div>
        <div class="member-actions">
          <button
            class="button-link member-primary"
            type="submit"
            :disabled="busy"
          >
            {{ busy ? "正在登录…" : "登录" }}
          </button>
          <button
            class="link-button"
            type="button"
            :disabled="cooldown > 0 || busy"
            @click="sendCode()"
          >
            {{ cooldown > 0 ? `${cooldown} 秒后可重新发送` : "重新发送" }}
          </button>
          <button
            class="link-button"
            type="button"
            @click="step = 'email'; code = ''; error = ''"
          >
            换个邮箱
          </button>
        </div>
      </form>

      <p
        v-if="error"
        class="member-error"
        role="alert"
      >
        {{ error }}
      </p>
    </section>
  </main>
</template>
