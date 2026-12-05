<script setup lang="ts">
// 换汇与结算比较（CNY → HKD）：用户手动录入各渠道报价，确定性代码换算、排序。
// 不联网取价、不保存、不收账号密码、不执行换汇或转账。
import { computed, ref } from "vue";
import AppIcon from "@/components/AppIcon.vue";
import {
  BANK_RATE_LINKS,
  CHANNEL_LABELS,
  FEE_MODE_LABELS,
  UNIT_LABELS,
  bestChannel,
  channelFromBank,
  emptyChannel,
  evaluate,
  mixedTypes,
  type BankRateLink,
  type FxChannel,
  type FxMode,
} from "@/tools/fx";

const mode = ref<FxMode>("budget");
const amount = ref("10000");
let nextId = 3;
const channels = ref<FxChannel[]>([emptyChannel("c1", "渠道 A"), emptyChannel("c2", "渠道 B")]);

function addChannel() {
  channels.value.push(emptyChannel(`c${nextId}`, `渠道 ${String.fromCharCode(64 + nextId)}`));
  nextId += 1;
}
/** 打开牌价页后，按这家银行新建一个渠道，报价由用户自己填。 */
function addBankChannel(link: BankRateLink) {
  const local = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  channels.value.push(channelFromBank(`c${nextId}`, link, local));
  nextId += 1;
}
function removeChannel(id: string) {
  channels.value = channels.value.filter((c) => c.id !== id);
}

const now = new Date().toISOString().slice(0, 10);
const amountValue = computed(() => Number(amount.value) || 0);
const rows = computed(() => evaluate(channels.value, mode.value, amountValue.value, now));
const best = computed(() => bestChannel(rows.value));
const mixed = computed(() => mixedTypes(rows.value));
const valueUnit = computed(() => (mode.value === "budget" ? "HKD 净到账" : "CNY 总付款"));
const fmt = (value: number | null) =>
  value === null ? "—" : value.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
</script>

<template>
  <main class="page-shell fx-page">
    <header class="page-heading">
      <p class="eyebrow">
        实用工具 · 用户录入
      </p>
      <h1>换汇与结算比较（人民币 → 港币）</h1>
      <p>同样的预算，银行 App、柜台、跨境汇款实际能到账多少？录入你拿到的报价，按同一口径换算排序。只在本页计算，不联网取价，也不保存。</p>
    </header>

    <section
      class="fx-setup"
      aria-label="比较口径"
    >
      <fieldset class="fx-mode">
        <legend>比较口径</legend>
        <label><input
          v-model="mode"
          type="radio"
          value="budget"
          data-fx-mode="budget"
        > 固定付款预算（CNY）</label>
        <label><input
          v-model="mode"
          type="radio"
          value="receive"
          data-fx-mode="receive"
        > 固定到账金额（HKD）</label>
      </fieldset>
      <div class="form-field">
        <label for="fx-amount">{{ mode === "budget" ? "预算（CNY，含全部费用）" : "需要到账（HKD）" }}</label>
        <input
          id="fx-amount"
          v-model="amount"
          inputmode="decimal"
          data-fx-amount
        >
      </div>
      <p class="check-hint">
        请比较同方向、同金额、同类型（现钞 / 账户换汇 / 跨境汇款分开）、同客户资格、相近时点的报价。报价统一换算成“每 1 HKD 需多少 CNY”；银行牌价常按每 100 单位标示，注意别把买入价和卖出价读反。
      </p>
    </section>

    <section
      class="fx-banks"
      aria-labelledby="fx-banks-title"
      data-fx-banks
    >
      <div class="fx-banks__head">
        <h2 id="fx-banks-title">
          查银行官网牌价
        </h2>
        <p class="check-hint">
          本站不抓取、不转载银行汇率，也不显示实时数值。点开官网看最新价，再点“用这家新建渠道”，把数字填进报价栏。
        </p>
      </div>
      <ul class="fx-banks__list">
        <li
          v-for="link in BANK_RATE_LINKS"
          :key="link.id"
          class="fx-bank"
          :data-fx-bank="link.id"
        >
          <div class="fx-bank__title">
            <strong>{{ link.bank }}</strong>
            <span class="fx-bank__region">{{ link.region }}</span>
            <span
              class="fx-bank__access"
              :class="link.access === 'public' ? 'is-public' : 'is-login'"
            >{{ link.access === "public" ? "公开牌价" : "需登录" }}</span>
          </div>
          <p class="fx-bank__note">
            {{ link.note }}
          </p>
          <p class="fx-bank__read">
            {{ link.howToRead }}
          </p>
          <div class="fx-bank__actions">
            <a
              class="button-link button-link--quiet"
              :href="link.url"
              target="_blank"
              rel="noopener noreferrer"
            >打开官网 <AppIcon
              name="external-link"
              :size="16"
            /></a>
            <button
              type="button"
              class="link-button"
              :data-fx-bank-add="link.id"
              @click="addBankChannel(link)"
            >
              用这家新建渠道
            </button>
          </div>
        </li>
      </ul>
    </section>

    <section
      class="fx-channels"
      aria-label="渠道报价"
    >
      <fieldset
        v-for="(c, index) in channels"
        :key="c.id"
        class="fx-channel"
        :data-fx-channel="index"
      >
        <legend>
          <input
            v-model="c.name"
            aria-label="渠道名称"
            class="fx-channel__name"
          >
        </legend>
        <label>类型<select v-model="c.type">
          <option
            v-for="(label, key) in CHANNEL_LABELS"
            :key="key"
            :value="key"
          >{{ label }}</option>
        </select></label>
        <label>报价<input
          v-model="c.rate"
          inputmode="decimal"
          data-fx-rate
        ></label>
        <label>报价单位<select v-model="c.unit">
          <option
            v-for="(label, key) in UNIT_LABELS"
            :key="key"
            :value="key"
          >{{ label }}</option>
        </select></label>
        <label>手续费（留空 = 未知）<input
          v-model="c.fee"
          inputmode="decimal"
          data-fx-fee
        ></label>
        <label>手续费怎么收<select v-model="c.feeMode">
          <option
            v-for="(label, key) in FEE_MODE_LABELS"
            :key="key"
            :value="key"
          >{{ label }}</option>
        </select></label>
        <label v-if="c.type === 'remit'">中转行 / 收款行费用（HKD，留空 = 未知）<input
          v-model="c.bankFee"
          inputmode="decimal"
        ></label>
        <label>到账时效（留空 = 未知）<input
          v-model="c.arrival"
          placeholder="如：实时 / T+1"
          data-fx-arrival
        ></label>
        <label>报价时间<input
          v-model="c.quotedAt"
          type="datetime-local"
        ></label>
        <label>有效期至<input
          v-model="c.validUntil"
          type="date"
          data-fx-valid
        ></label>
        <label>来源<input v-model="c.source"></label>
        <label>优惠后报价（选填）<input
          v-model="c.promoRate"
          inputmode="decimal"
        ></label>
        <label>优惠条件（起止、资格、最低金额、额度）<input v-model="c.promoNote"></label>
        <label class="check-form__inline"><input
          v-model="c.promoConfirmed"
          type="checkbox"
        > 我已确认符合优惠资格</label>
        <button
          v-if="channels.length > 2"
          type="button"
          class="link-button"
          @click="removeChannel(c.id)"
        >
          删除此渠道
        </button>
      </fieldset>
      <button
        type="button"
        class="button-link button-link--quiet"
        @click="addChannel"
      >
        添加渠道
      </button>
    </section>

    <section
      class="fx-result"
      aria-labelledby="fx-result-title"
      data-fx-result
    >
      <h2 id="fx-result-title">
        比较结果
      </h2>
      <p
        v-if="best"
        class="fx-best"
        data-fx-best
      >
        <AppIcon
          name="check"
          :size="20"
        />
        按录入口径，<strong>{{ best.channel.name }}</strong>{{ mode === "budget" ? "净到账最多" : "总付款最少" }}：{{ fmt(best.value) }} {{ mode === "budget" ? "HKD" : "CNY" }}
      </p>
      <p
        v-else
        class="fx-best is-attention"
        data-fx-no-best
      >
        <AppIcon
          name="info"
          :size="20"
        />
        {{ mixed ? "参与排名的方案类型不同（现钞、账户换汇、跨境汇款要分开比），暂不给“最划算”结论。" : "可比较的方案不足两家（费用或时效未知、已过期或缺有效期的不参加排名），暂不给“最划算”结论。" }}
      </p>
      <div class="fx-table-wrap">
        <table class="fx-table">
          <thead>
            <tr>
              <th>排名</th>
              <th>渠道</th>
              <th>每 1 HKD 需 CNY</th>
              <th>{{ valueUnit }}</th>
              <th>优惠情景（资格未确认）</th>
              <th>到账</th>
              <th>来源 · 有效期</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, index) in rows"
              :key="row.channel.id"
              :data-fx-row="row.channel.name"
            >
              <td>{{ row.ranked ? index + 1 : "—" }}</td>
              <td>
                {{ row.channel.name }}
                <small>{{ CHANNEL_LABELS[row.channel.type] }}</small>
                <small
                  v-if="row.excludedReason"
                  class="fx-excluded"
                >不参加排名：{{ row.excludedReason }}</small>
                <small
                  v-if="row.warning"
                  class="fx-excluded"
                >{{ row.warning }}</small>
              </td>
              <td>{{ row.perHkd === null ? "—" : row.perHkd.toFixed(4) }}</td>
              <td data-fx-value>
                {{ fmt(row.value) }}
              </td>
              <td>{{ row.promoValue === null ? "—" : fmt(row.promoValue) }}</td>
              <td>{{ row.channel.arrival || "未知" }}</td>
              <td>{{ row.channel.source || "—" }} · {{ row.channel.validUntil || "未写" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="check-hint">
        固定预算按净到账从高到低排；固定到账按总付款从低到高排。金额四舍五入到分。优惠资格未确认时只并排展示，不计入排名。本工具不预测“几点换最划算”，也不画走势图：站内没有可靠的历史牌价数据，不补假数据。
      </p>
    </section>
  </main>
</template>
