<script setup lang="ts">
// 出运核查待办：每行“事项｜谁来确认｜完成凭据｜影响的下一步”，下面附依据（条目、原文、适用范围、核验日期）。
import type { Task } from "@/check/engine";
import AppIcon from "@/components/AppIcon.vue";
import ReviewBadge from "@/components/ReviewBadge.vue";
import { t } from "@/i18n";

defineProps<{ tasks: Task[]; emptyText?: string }>();

</script>

<template>
  <ol
    v-if="tasks.length > 0"
    class="check-tasks"
  >
    <li
      v-for="task in tasks"
      :key="task.id"
      class="check-task"
      :class="{ 'is-attention': task.level !== 'now' }"
      :data-check-task="task.level"
    >
      <p class="check-task__head">
        <span
          class="check-task__level"
          :class="`check-task__level--${task.level}`"
        >{{ t(`check.level.${task.level}`) }}</span>
        <strong>{{ task.text }}</strong>
      </p>
      <dl class="check-task__meta">
        <div>
          <dt>{{ t("check.taskWho") }}</dt>
          <dd>{{ task.owner }}</dd>
        </div>
        <div>
          <dt>{{ t("check.taskProof") }}</dt>
          <dd>{{ task.proof }}</dd>
        </div>
        <div>
          <dt>{{ t("check.taskImpact") }}</dt>
          <dd>{{ task.next }}</dd>
        </div>
      </dl>
      <ul
        v-if="task.evidence.length > 0"
        class="check-task__evidence"
      >
        <li
          v-for="ev in task.evidence"
          :key="ev.href"
          data-check-evidence
        >
          <RouterLink :to="ev.href">
            <AppIcon
              :name="ev.kind === 'port' ? 'anchor' : 'file-text'"
              :size="16"
            />
            {{ ev.title }}
          </RouterLink>
          <ReviewBadge
            v-if="ev.reviewState && ev.lastVerified"
            :state="ev.reviewState"
            :last-verified="ev.lastVerified"
          />
          <span
            v-else-if="ev.lastVerified"
            class="metadata"
          >{{ t("check.taskVerified", { date: ev.lastVerified }) }}</span>
          <span
            v-if="ev.note"
            class="check-task__note"
          >{{ ev.note }}</span>
          <details
            v-if="ev.source || ev.scope"
            class="check-task__source"
          >
            <summary>{{ t("check.taskSourceSummary") }}</summary>
            <p v-if="ev.scope">
              <strong>{{ t("check.taskScope") }}</strong>{{ ev.scope }}
            </p>
            <blockquote v-if="ev.source">
              <p>{{ ev.source.quote }}</p>
              <a
                :href="ev.source.url"
                target="_blank"
                rel="noopener noreferrer"
                data-check-source-link
              >
                {{ ev.source.publisher }} · {{ ev.source.title }}
                <AppIcon
                  name="external-link"
                  :size="16"
                />
              </a>
            </blockquote>
          </details>
        </li>
      </ul>
    </li>
  </ol>
  <p
    v-else
    class="check-empty"
  >
    {{ emptyText ?? t("check.taskEmpty") }}
  </p>
</template>
