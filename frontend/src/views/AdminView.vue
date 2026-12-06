<script setup lang="ts">
// 管理员后台：用管理员密钥登录。密钥只存在当前标签页（sessionStorage），关闭即失效。
import { onMounted, reactive, ref } from "vue";
import {
  adminCall,
  formatDate,
  MEMBERSHIP_ENABLED,
  MemberApiError,
  type AdminOrder,
  type AdminUser,
  type PaidContent,
} from "@/api/member";

const STORAGE_KEY = "admin-key";
const key = ref("");
const keyInput = ref("");
const tab = ref<"users" | "paid" | "orders">("users");
const message = ref("");
const error = ref("");

const users = ref<AdminUser[]>([]);
const query = ref("");
const grant = reactive({ email: "", plan: "年度会员", days: 365 });

const items = ref<PaidContent[]>([]);
const editor = reactive({ slug: "", title: "", bodyMd: "" });

const orders = ref<AdminOrder[]>([]);

function report(e: unknown) {
  message.value = "";
  if (e instanceof MemberApiError && e.status === 401) {
    sessionStorage.removeItem(STORAGE_KEY);
    key.value = "";
    error.value = "管理员密钥不正确，请重新输入";
    return;
  }
  error.value = e instanceof MemberApiError ? e.message : "操作失败";
}

function ok(text: string) {
  error.value = "";
  message.value = text;
}

async function loadUsers() {
  try {
    const r = await adminCall<{ users: AdminUser[] }>(key.value, `/users?q=${encodeURIComponent(query.value)}`);
    users.value = r.users;
  } catch (e) {
    report(e);
  }
}

async function loadPaid() {
  try {
    items.value = (await adminCall<{ items: PaidContent[] }>(key.value, "/paid")).items;
  } catch (e) {
    report(e);
  }
}

async function loadOrders() {
  try {
    orders.value = (await adminCall<{ orders: AdminOrder[] }>(key.value, "/orders")).orders;
  } catch (e) {
    report(e);
  }
}

async function signIn(event: Event) {
  event.preventDefault();
  key.value = keyInput.value.trim();
  keyInput.value = "";
  error.value = "";
  await loadUsers();
  if (key.value) {
    sessionStorage.setItem(STORAGE_KEY, key.value);
    void loadPaid();
    void loadOrders();
  }
}

function signOut() {
  sessionStorage.removeItem(STORAGE_KEY);
  key.value = "";
  message.value = "";
}

async function grantMembership(event: Event) {
  event.preventDefault();
  try {
    await adminCall(key.value, "/memberships", {
      method: "POST",
      body: JSON.stringify({ email: grant.email, plan: grant.plan, days: Number(grant.days) }),
    });
    ok(`已为 ${grant.email.trim()} 开通/延期 ${grant.days} 天`);
    query.value = grant.email.trim();
    grant.email = "";
    await loadUsers();
  } catch (e) {
    report(e);
  }
}

async function revoke(email: string) {
  if (!window.confirm(`确定取消 ${email} 的会员？`)) return;
  try {
    await adminCall(key.value, `/memberships/${encodeURIComponent(email)}`, { method: "DELETE" });
    ok(`已取消 ${email} 的会员`);
    await loadUsers();
  } catch (e) {
    report(e);
  }
}

function edit(item?: PaidContent) {
  editor.slug = item?.slug ?? "";
  editor.title = item?.title ?? "";
  editor.bodyMd = item?.bodyMd ?? "";
}

async function savePaid(event: Event) {
  event.preventDefault();
  try {
    await adminCall(key.value, `/paid/${encodeURIComponent(editor.slug.trim())}`, {
      method: "PUT",
      body: JSON.stringify({ title: editor.title, bodyMd: editor.bodyMd }),
    });
    ok(`已保存 ${editor.slug.trim()}`);
    await loadPaid();
  } catch (e) {
    report(e);
  }
}

async function removePaid(slug: string) {
  if (!window.confirm(`确定删除 ${slug} 的会员内容？`)) return;
  try {
    await adminCall(key.value, `/paid/${encodeURIComponent(slug)}`, { method: "DELETE" });
    ok(`已删除 ${slug}`);
    if (editor.slug === slug) edit();
    await loadPaid();
  } catch (e) {
    report(e);
  }
}

function bindOrder(order: AdminOrder) {
  tab.value = "users";
  grant.email = order.email ?? "";
  grant.days = Math.max(1, order.months) * 31;
}

onMounted(() => {
  const saved = sessionStorage.getItem(STORAGE_KEY);
  if (saved && MEMBERSHIP_ENABLED) {
    key.value = saved;
    void loadUsers();
    void loadPaid();
    void loadOrders();
  }
});
</script>

<template>
  <main class="page-shell member-page admin-page">
    <header class="page-heading">
      <p class="eyebrow">
        管理员
      </p>
      <h1>后台管理</h1>
    </header>

    <section
      v-if="!MEMBERSHIP_ENABLED"
      class="member-card"
    >
      <p>这个站点版本没有连接后端。</p>
    </section>

    <section
      v-else-if="!key"
      class="member-card member-login"
    >
      <form
        novalidate
        data-admin-login
        @submit="signIn"
      >
        <div class="form-field">
          <label for="admin-key">管理员密钥</label>
          <input
            id="admin-key"
            v-model="keyInput"
            type="password"
            autocomplete="off"
            required
          >
        </div>
        <button
          class="button-link member-primary"
          type="submit"
        >
          进入后台
        </button>
        <p class="member-note">
          密钥只保存在当前标签页，关闭标签页后需要重新输入。
        </p>
      </form>
      <p
        v-if="error"
        class="member-error"
        role="alert"
      >
        {{ error }}
      </p>
    </section>

    <template v-else>
      <div class="admin-bar">
        <div
          class="admin-tabs"
          role="tablist"
        >
          <button
            v-for="t in [
              { id: 'users', label: '用户与会员' },
              { id: 'paid', label: '会员内容' },
              { id: 'orders', label: '爱发电订单' },
            ] as const"
            :key="t.id"
            type="button"
            role="tab"
            :aria-selected="tab === t.id"
            :class="{ 'is-active': tab === t.id }"
            @click="tab = t.id"
          >
            {{ t.label }}
          </button>
        </div>
        <button
          type="button"
          class="link-button"
          @click="signOut"
        >
          退出后台
        </button>
      </div>

      <p
        v-if="message"
        class="member-ok"
        role="status"
      >
        {{ message }}
      </p>
      <p
        v-if="error"
        class="member-error"
        role="alert"
      >
        {{ error }}
      </p>

      <section
        v-if="tab === 'users'"
        class="admin-panel"
        data-admin-users
      >
        <form
          class="member-card admin-grant"
          @submit="grantMembership"
        >
          <h2>开通或延期会员</h2>
          <div class="admin-grid">
            <div class="form-field">
              <label for="grant-email">邮箱</label>
              <input
                id="grant-email"
                v-model="grant.email"
                type="email"
                required
              >
            </div>
            <div class="form-field">
              <label for="grant-plan">档位</label>
              <input
                id="grant-plan"
                v-model="grant.plan"
                type="text"
              >
            </div>
            <div class="form-field">
              <label for="grant-days">天数（从当前到期日往后加）</label>
              <input
                id="grant-days"
                v-model.number="grant.days"
                type="number"
                min="1"
                max="3660"
              >
            </div>
          </div>
          <button
            class="button-link member-primary"
            type="submit"
          >
            开通 / 延期
          </button>
        </form>

        <div class="admin-search">
          <input
            v-model="query"
            type="search"
            placeholder="按邮箱搜索"
            aria-label="按邮箱搜索"
            @keyup.enter="loadUsers"
          >
          <button
            type="button"
            class="button-link"
            @click="loadUsers"
          >
            搜索
          </button>
        </div>
        <table class="admin-table">
          <thead>
            <tr>
              <th>邮箱</th>
              <th>注册时间</th>
              <th>会员</th>
              <th>到期日</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="u in users"
              :key="u.email"
            >
              <td>{{ u.email }}</td>
              <td>{{ formatDate(u.createdAt) }}</td>
              <td>
                <span :class="u.membership.active ? 'admin-tag is-on' : 'admin-tag'">
                  {{ u.membership.active ? u.membership.plan : (u.membership.expiresAt ? "已到期" : "无") }}
                </span>
              </td>
              <td>{{ formatDate(u.membership.expiresAt) }}</td>
              <td>
                <button
                  v-if="u.membership.expiresAt"
                  type="button"
                  class="link-button"
                  @click="revoke(u.email)"
                >
                  取消会员
                </button>
              </td>
            </tr>
            <tr v-if="!users.length">
              <td colspan="5">
                没有找到用户
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section
        v-else-if="tab === 'paid'"
        class="admin-panel admin-paid"
        data-admin-paid
      >
        <div>
          <button
            type="button"
            class="button-link"
            @click="edit()"
          >
            新建会员内容
          </button>
          <ul class="admin-list">
            <li
              v-for="item in items"
              :key="item.slug"
            >
              <button
                type="button"
                class="link-button"
                @click="edit(item)"
              >
                {{ item.title }}
              </button>
              <code>{{ item.slug }}</code>
              <button
                type="button"
                class="link-button admin-danger"
                @click="removePaid(item.slug)"
              >
                删除
              </button>
            </li>
            <li v-if="!items.length">
              还没有会员内容
            </li>
          </ul>
        </div>
        <form
          class="member-card"
          @submit="savePaid"
        >
          <div class="form-field">
            <label for="paid-slug">条目标识（与公开条目网址 /e/标识/ 一致）</label>
            <input
              id="paid-slug"
              v-model="editor.slug"
              type="text"
              placeholder="kenya-pvoc-building-materials"
              required
            >
          </div>
          <div class="form-field">
            <label for="paid-title">标题</label>
            <input
              id="paid-title"
              v-model="editor.title"
              type="text"
              required
            >
          </div>
          <div class="form-field">
            <label for="paid-body">正文（Markdown）</label>
            <textarea
              id="paid-body"
              v-model="editor.bodyMd"
              rows="16"
              required
            />
          </div>
          <button
            class="button-link member-primary"
            type="submit"
          >
            保存
          </button>
        </form>
      </section>

      <section
        v-else
        class="admin-panel"
        data-admin-orders
      >
        <p class="member-note">
          付款留言里有邮箱的订单会自动开通；“待处理”的订单需要手动开通。
        </p>
        <table class="admin-table">
          <thead>
            <tr>
              <th>订单号</th>
              <th>金额</th>
              <th>月数</th>
              <th>留言</th>
              <th>状态</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="o in orders"
              :key="o.outTradeNo"
            >
              <td><code>{{ o.outTradeNo }}</code></td>
              <td>{{ o.amount ?? "—" }}</td>
              <td>{{ o.months }}</td>
              <td>{{ o.remark || "—" }}</td>
              <td>
                <span :class="o.applied ? 'admin-tag is-on' : 'admin-tag'">{{ o.applied ? "已开通" : "待处理" }}</span>
              </td>
              <td>
                <button
                  v-if="!o.applied"
                  type="button"
                  class="link-button"
                  @click="bindOrder(o)"
                >
                  手动开通
                </button>
              </td>
            </tr>
            <tr v-if="!orders.length">
              <td colspan="6">
                还没有订单
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>
  </main>
</template>
