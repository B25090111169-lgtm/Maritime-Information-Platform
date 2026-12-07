<script setup lang="ts">
// 关于页：工具定位（跨境合规核查，首个品类非洲建材，第二个工具换汇比较）、非官方定位、
// 维护流程（AI 起草、维护者对照原文核验），以及由 /stats 实时统计的公开条目、来源与日志数。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const { data, status, error, reload } = useAsyncData((signal) => api.stats(signal));
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        关于本工具
      </p>
      <h1>出海出运核查工具</h1>
      <p>帮出口方在装船前查清一票货的认证、清关和港口要求：填进口国和品类，得到结论、待办清单和每一条官方依据。</p>
    </header>

    <section
      class="trust-section"
      aria-labelledby="about-tools"
    >
      <h2 id="about-tools">
        它是什么
      </h2>
      <p>
        一套跨境合规核查工具。非洲建材是第一个跑通的品类，目前覆盖六个进口国及其常用港口；换汇比较（人民币→港币）是第二个工具。条文、来源和更新日志是核查背后的规则底稿，供你点开核对。
      </p>
      <ul class="rule-list">
        <li>
          <RouterLink to="/check/">
            出运核查
          </RouterLink>
          ：按进口国、品类、港口、阶段和证书状态做规则核查，输出结论与可复制的待办清单。
        </li>
        <li>
          <RouterLink to="/tools/fx/">
            换汇比较
          </RouterLink>
          ：把你拿到的几家报价放在同一口径下比较到账金额。
        </li>
        <li>
          <RouterLink to="/tools/localize/">
            出海内容本地化
          </RouterLink>
          ：把中文产品介绍改写成目标国语言的产品页、社媒帖和 WhatsApp 短讯，并标出不合当地习惯的说法。
        </li>
      </ul>
      <p>
        核查结论由固定规则加原文引用生成；来源没有写明的事项保持“未知”，不替你补全。
      </p>
    </section>

    <section
      class="trust-section"
      aria-labelledby="about-position"
    >
      <h2 id="about-position">
        非官方定位
      </h2>
      <p>
        本站是非官方的核查工具，不隶属于也不代表任何政府、监管机构、标准机构、认证机构或服务商。内容不构成法律、税务或清关意见；采取行动前，请向对应主管机构核对最新要求。
      </p>
    </section>

    <section
      class="trust-section"
      aria-labelledby="about-maintenance"
    >
      <h2 id="about-maintenance">
        维护流程
      </h2>
      <p>
        规则底稿按“AI 起草，维护者对照原文核验”的流程维护：AI 辅助检索公开的一手资料并起草条目和摘录；维护者对照官方原文核对引文、适用范围与日期后再发布，并保留更新记录。
      </p>
      <p>
        核验日期只在维护者实际核对一手资料后更新；复核状态由系统按核验周期自动计算，自动计算不等于已重新核验。
      </p>
      <p>
        纠错与新条目建议通过站内表单整理成预填好的 GitHub Issue，由你在 GitHub 上确认提交，维护者在 Issue 里人工处理：不会自动发布，也不会自动修改条目。Issue 公开可见，请不要填写联系方式等个人信息。
      </p>
    </section>

    <section
      class="trust-section"
      aria-labelledby="about-scope"
    >
      <h2 id="about-scope">
        当前内容记录
      </h2>
      <AsyncState
        :status="status"
        :error="error"
        loading-text="正在读取统计…"
        @retry="reload"
      >
        <dl
          v-if="data"
          class="decision-facts trust-facts data-facts"
        >
          <div>
            <dt>公开条目</dt>
            <dd data-about-entry-count>
              {{ data.public_entry_count }}
            </dd>
          </div>
          <div>
            <dt>来源记录</dt>
            <dd data-about-source-count>
              {{ data.source_count }}
            </dd>
          </div>
          <div>
            <dt>更新记录</dt>
            <dd data-about-changelog-count>
              {{ data.changelog_count }}
            </dd>
          </div>
        </dl>
      </AsyncState>
    </section>
  </main>
</template>
