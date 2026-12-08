<script setup lang="ts">
// 页脚：站名与定位、来源规则、更新日志、提交入口；“实用工具”列出出运核查与换汇比较。
import { t } from "@/i18n";
</script>

<template>
  <footer class="site-footer">
    <div class="site-footer__inner">
      <p class="site-footer__brand">
        INTERCONTINENTAL PASS · <span>洲际通</span>
      </p>
      <p>{{ t("footer.tagline") }}</p>
      <nav :aria-label="t('footer.trustAria')">
        <RouterLink to="/sources/">
          {{ t("footer.sources") }}
        </RouterLink>
        <RouterLink to="/changelog/">
          {{ t("footer.changelog") }}
        </RouterLink>
        <RouterLink to="/updates/">
          {{ t("footer.updates") }}
        </RouterLink>
        <RouterLink to="/submit/">
          {{ t("footer.submit") }}
        </RouterLink>
      </nav>
      <nav
        :aria-label="t('footer.toolsAria')"
        data-footer-tools
      >
        <span class="site-footer__label">{{ t("footer.tools") }}</span>
        <RouterLink to="/check/">
          {{ t("footer.check") }}
        </RouterLink>
        <RouterLink to="/tools/fx/">
          {{ t("footer.fx") }}
        </RouterLink>
        <RouterLink to="/tools/localize/">
          {{ t("footer.localize") }}
        </RouterLink>
      </nav>
    </div>
  </footer>
</template>
