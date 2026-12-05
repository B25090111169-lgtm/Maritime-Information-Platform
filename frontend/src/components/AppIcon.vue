<script setup lang="ts">
// 统一线性图标：24×24 视图框、1.6px 描边、圆端点与圆转角，颜色跟随文字（currentColor）。
// 紧凑位用 size=16，描边用 non-scaling-stroke 保持实显 1.6px。
// 路径参考 Lucide（ISC 许可）重绘，随项目分发，不依赖系统 Emoji 字体。
import { computed } from "vue";

export type IconName =
  | "sun"
  | "moon"
  | "search"
  | "arrow-right"
  | "arrow-up"
  | "check"
  | "clock"
  | "triangle-alert"
  | "external-link"
  | "file-text"
  | "globe"
  | "quote"
  | "route"
  | "list-checks"
  | "chevron-down"
  | "chevron-right"
  | "info"
  | "calendar"
  | "pencil"
  | "anchor";

const props = withDefaults(
  defineProps<{
    name: IconName;
    size?: 16 | 20 | 24;
    /** 纯图标按钮请在按钮上提供可访问名称；需要读屏读出图标本身时再传 label */
    label?: string;
  }>(),
  { size: 24, label: undefined },
);

const PATHS: Record<IconName, string[]> = {
  sun: [
    "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8z",
    "M12 2v2",
    "M12 20v2",
    "M4.93 4.93l1.41 1.41",
    "M17.66 17.66l1.41 1.41",
    "M2 12h2",
    "M20 12h2",
    "M6.34 17.66l-1.41 1.41",
    "M19.07 4.93l-1.41 1.41",
  ],
  moon: ["M12 3a6 6 0 0 0 9 9a9 9 0 1 1-9-9z"],
  search: ["M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14z", "M21 21l-4.3-4.3"],
  "arrow-right": ["M5 12h14", "M13 6l6 6l-6 6"],
  "arrow-up": ["M12 19V5", "M6 11l6-6l6 6"],
  check: ["M20 6L9 17l-5-5"],
  clock: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z", "M12 7v5l3 2"],
  "triangle-alert": [
    "M10.3 3.9L2.4 17.6A2 2 0 0 0 4.1 20.6h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
    "M12 9v4",
    "M12 17h.01",
  ],
  "external-link": ["M15 3h6v6", "M10 14L21 3", "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"],
  "file-text": [
    "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z",
    "M14 2v6h6",
    "M8 13h8",
    "M8 17h5",
  ],
  globe: [
    "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z",
    "M3 12h18",
    "M12 3a14 14 0 0 1 0 18a14 14 0 0 1 0-18z",
  ],
  quote: [
    "M4 17V12a5 5 0 0 1 5-5",
    "M4 12h5v5H4z",
    "M14 17V12a5 5 0 0 1 5-5",
    "M14 12h5v5h-5z",
  ],
  route: [
    "M6 16a3 3 0 1 0 0 6a3 3 0 1 0 0-6z",
    "M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15",
    "M18 2a3 3 0 1 0 0 6a3 3 0 1 0 0-6z",
  ],
  "list-checks": ["M3 6l1.5 1.5L7 5", "M3 13l1.5 1.5L7 12", "M11 6h10", "M11 13h10", "M11 20h10", "M3 20h4"],
  "chevron-down": ["M6 9l6 6l6-6"],
  "chevron-right": ["M9 6l6 6l-6 6"],
  info: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z", "M12 16v-4", "M12 8h.01"],
  calendar: ["M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z", "M16 2v4", "M8 2v4", "M3 10h18"],
  anchor: [
    "M12 3a2 2 0 1 0 0 4a2 2 0 1 0 0-4z",
    "M12 7v14",
    "M5 12H2a10 10 0 0 0 20 0h-3",
  ],
  pencil: ["M17 3a2.8 2.8 0 0 1 4 4L7.5 20.5L2 22l1.5-5.5z", "M15 5l4 4"],
};

const paths = computed(() => PATHS[props.name]);
</script>

<template>
  <svg
    class="icon"
    :class="`icon--${props.size}`"
    :width="props.size"
    :height="props.size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linecap="round"
    stroke-linejoin="round"
    :role="props.label ? 'img' : undefined"
    :aria-label="props.label"
    :aria-hidden="props.label ? undefined : 'true'"
    focusable="false"
  >
    <path
      v-for="(d, index) in paths"
      :key="index"
      :d="d"
      vector-effect="non-scaling-stroke"
    />
  </svg>
</template>
