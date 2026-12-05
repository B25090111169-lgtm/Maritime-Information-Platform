<script setup lang="ts">
// 出运核查待办：每行“事项｜谁来确认｜完成凭据｜影响的下一步”，下面附依据（条目、原文、适用范围、核验日期）。
import type { Task } from "@/check/engine";
import AppIcon from "@/components/AppIcon.vue";
import ReviewBadge from "@/components/ReviewBadge.vue";

defineProps<{ tasks: Task[]; emptyText?: string }>();

const LEVEL_LABELS = { now: "现在可做", hold: "暂缓确认", verify: "待核实" } as const;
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
        >{{ LEVEL_LABELS[task.level] }}</span>
        <strong>{{ task.text }}</strong>
      </p>
      <dl class="check-task__meta">
        <div>
          <dt>谁来确认</dt>
          <dd>{{ task.owner }}</dd>
        </div>
        <div>
          <dt>完成凭据</dt>
          <dd>{{ task.proof }}</dd>
        </div>
        <div>
          <dt>影响</dt>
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
          >核验日期 {{ ev.lastVerified }}</span>
          <span
            v-if="ev.note"
            class="check-task__note"
          >{{ ev.note }}</span>
          <details
            v-if="ev.source || ev.scope"
            class="check-task__source"
          >
            <summary>原文与适用范围</summary>
            <p v-if="ev.scope">
              <strong>适用范围：</strong>{{ ev.scope }}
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
    {{ emptyText ?? "暂无事项。" }}
  </p>
</template>
