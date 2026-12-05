<script setup lang="ts">
// 页脚：保留来源规则、更新日志、提交入口与非官方提示；“实用工具”放换汇比较（不进主导航）。
</script>

<template>
  <footer class="site-footer">
    <div class="site-footer__inner">
      <p class="site-footer__brand">
        非洲建材出海决策知识库
      </p>
      <p>非官方决策参考；关键结论请对照原始来源核验。</p>
      <nav aria-label="信任与参与">
        <RouterLink to="/sources/">
          来源规则
        </RouterLink>
        <RouterLink to="/changelog/">
          更新日志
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
        <RouterLink to="/tools/fx/">
          换汇比较（人民币→港币）
        </RouterLink>
      </nav>
    </div>
  </footer>
</template>
