<script setup lang="ts">
// 关于页：非官方定位、维护方式，以及由 /stats 实时统计的公开条目、来源与日志数。
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const { data, status, error, reload } = useAsyncData((signal) => api.stats(signal));
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        透明维护
      </p>
      <h1>关于本知识库</h1>
      <p>以可核查的公开资料，辅助理解非洲建材准入、清关与合规事项。</p>
    </header>

    <section
      class="trust-section"
      aria-labelledby="about-position"
    >
      <h2 id="about-position">
        非官方定位
      </h2>
      <p>
        本站是非官方的决策参考知识库，不隶属于也不代表任何政府、监管机构、标准机构、认证机构或服务商。内容不构成法律、税务或清关意见；采取行动前，请向对应主管机构核对最新要求。
      </p>
    </section>

    <section
      class="trust-section"
      aria-labelledby="about-maintenance"
    >
      <h2 id="about-maintenance">
        维护方式
      </h2>
      <p>
        内容由维护者整理公开的一手资料，保留原文引用、适用范围、核验日期与更新记录。核验日期只在维护者实际核对一手资料后更新；复核状态由系统按核验周期自动计算，自动计算不等于已重新核验。
      </p>
      <p>
        纠错与新条目建议通过站内表单提交后直接入库，等待人工处理：不会自动发布、不会修改条目，也不会自动创建任何外部 Issue。处理进度不在公开页面展示，由维护者通过本地命令行查看。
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
