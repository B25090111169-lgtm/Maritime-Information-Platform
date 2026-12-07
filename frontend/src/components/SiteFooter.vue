<script setup lang="ts">
// 页脚：站名与定位、来源规则、更新日志、提交入口；“实用工具”列出出运核查与换汇比较。
</script>

<template>
  <footer class="site-footer">
    <div class="site-footer__inner">
      <p class="site-footer__brand">
        INTERCONTINENTAL PASS · <span>洲际通</span>
      </p>
      <p>跨境合规核查工具，首个品类为非洲建材。非官方站点；关键结论请对照原始来源核验。</p>
      <nav aria-label="信任与参与">
        <RouterLink to="/sources/">
          来源规则
        </RouterLink>
        <RouterLink to="/changelog/">
          更新日志
        </RouterLink>
        <RouterLink to="/updates/">
          官方动态
        </RouterLink>
        <RouterLink to="/submit/">
          提交
        </RouterLink>
      </nav>
      <nav
        aria-label="实用工具"
        data-footer-tools
      >
        <span class="site-footer__label">实用工具</span>
        <RouterLink to="/check/">
          出运核查
        </RouterLink>
        <RouterLink to="/tools/fx/">
          换汇比较（人民币→港币）
        </RouterLink>
        <RouterLink to="/tools/localize/">
          出海内容本地化
        </RouterLink>
      </nav>
    </div>
  </footer>
</template>
