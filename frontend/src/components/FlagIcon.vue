<script setup lang="ts">
// 国旗：内联 SVG 简化绘制（3:2），不依赖系统 Emoji 字体（Windows 不显示旗帜 Emoji），也不引外部资源。
// 只用于识别，细节（国徽、盾牌纹样）做了简化。未收录的国家显示两位代码。
withDefaults(defineProps<{ code: string; width?: number }>(), { width: 30 });
</script>

<template>
  <svg
    class="flag-icon"
    viewBox="0 0 30 20"
    :width="width"
    :height="(width * 2) / 3"
    aria-hidden="true"
    focusable="false"
  >
    <template v-if="code === 'NG'">
      <rect
        width="30"
        height="20"
        fill="#ffffff"
      />
      <rect
        width="10"
        height="20"
        fill="#008751"
      />
      <rect
        x="20"
        width="10"
        height="20"
        fill="#008751"
      />
    </template>
    <template v-else-if="code === 'GH'">
      <rect
        width="30"
        height="6.67"
        fill="#ce1126"
      />
      <rect
        y="6.67"
        width="30"
        height="6.67"
        fill="#fcd116"
      />
      <rect
        y="13.33"
        width="30"
        height="6.67"
        fill="#006b3f"
      />
      <polygon
        points="15,6.9 15.9,9.3 18.4,9.3 16.4,10.8 17.1,13.2 15,11.8 12.9,13.2 13.6,10.8 11.6,9.3 14.1,9.3"
        fill="#000000"
      />
    </template>
    <template v-else-if="code === 'KE'">
      <rect
        width="30"
        height="20"
        fill="#ffffff"
      />
      <rect
        width="30"
        height="6"
        fill="#000000"
      />
      <rect
        y="7"
        width="30"
        height="6"
        fill="#bb0000"
      />
      <rect
        y="14"
        width="30"
        height="6"
        fill="#006600"
      />
      <ellipse
        cx="15"
        cy="10"
        rx="3.4"
        ry="7.2"
        fill="#000000"
      />
      <ellipse
        cx="15"
        cy="10"
        rx="2.2"
        ry="6.4"
        fill="#bb0000"
      />
      <rect
        x="14.4"
        y="4"
        width="1.2"
        height="12"
        fill="#ffffff"
      />
    </template>
    <template v-else-if="code === 'TZ'">
      <rect
        width="30"
        height="20"
        fill="#1eb53a"
      />
      <polygon
        points="30,0 30,20 0,20"
        fill="#00a3dd"
      />
      <line
        x1="-1"
        y1="21"
        x2="31"
        y2="-1"
        stroke="#fcd116"
        stroke-width="7"
      />
      <line
        x1="-1"
        y1="21"
        x2="31"
        y2="-1"
        stroke="#000000"
        stroke-width="4.6"
      />
    </template>
    <template v-else-if="code === 'UG'">
      <rect
        width="30"
        height="3.34"
        fill="#000000"
      />
      <rect
        y="3.33"
        width="30"
        height="3.34"
        fill="#fcdc04"
      />
      <rect
        y="6.66"
        width="30"
        height="3.34"
        fill="#d90000"
      />
      <rect
        y="10"
        width="30"
        height="3.34"
        fill="#000000"
      />
      <rect
        y="13.33"
        width="30"
        height="3.34"
        fill="#fcdc04"
      />
      <rect
        y="16.66"
        width="30"
        height="3.34"
        fill="#d90000"
      />
      <circle
        cx="15"
        cy="10"
        r="4"
        fill="#ffffff"
      />
      <circle
        cx="15"
        cy="10"
        r="1.6"
        fill="#9ca69c"
      />
    </template>
    <template v-else-if="code === 'ZA'">
      <rect
        width="30"
        height="10"
        fill="#e03c31"
      />
      <rect
        y="10"
        width="30"
        height="10"
        fill="#001489"
      />
      <path
        d="M0 0 L12 10 L0 20 M12 10 H30"
        fill="none"
        stroke="#ffffff"
        stroke-width="6.6"
      />
      <path
        d="M0 0 L12 10 L0 20 M12 10 H30"
        fill="none"
        stroke="#007749"
        stroke-width="4"
      />
      <polygon
        points="0,3.4 8.2,10 0,16.6"
        fill="#ffb81c"
      />
      <polygon
        points="0,5.2 6,10 0,14.8"
        fill="#000000"
      />
    </template>
    <template v-else-if="code === 'AO'">
      <rect
        width="30"
        height="10"
        fill="#cc092f"
      />
      <rect
        y="10"
        width="30"
        height="10"
        fill="#000000"
      />
      <path
        d="M11.6 12.6 A4 4 0 1 0 13.2 6.6"
        fill="none"
        stroke="#ffcb00"
        stroke-width="1.3"
      />
      <path
        d="M11.2 13.6 L17.6 8.4"
        fill="none"
        stroke="#ffcb00"
        stroke-width="1.1"
      />
      <polygon
        points="13.40,7.80 13.76,8.91 14.92,8.91 13.98,9.59 14.34,10.69 13.40,10.01 12.46,10.69 12.82,9.59 11.88,8.91 13.04,8.91"
        fill="#ffcb00"
      />
    </template>
    <template v-else-if="code === 'MZ'">
      <rect
        width="30"
        height="20"
        fill="#ffffff"
      />
      <rect
        width="30"
        height="6.2"
        fill="#007168"
      />
      <rect
        y="7"
        width="30"
        height="6"
        fill="#000000"
      />
      <rect
        y="13.8"
        width="30"
        height="6.2"
        fill="#fce100"
      />
      <polygon
        points="0,0 13,10 0,20"
        fill="#d21034"
      />
      <polygon
        points="4.60,7.40 5.18,9.20 7.07,9.20 5.54,10.31 6.13,12.10 4.60,10.99 3.07,12.10 3.66,10.31 2.13,9.20 4.02,9.20"
        fill="#fce100"
      />
    </template>
    <template v-else-if="code === 'CV'">
      <rect
        width="30"
        height="20"
        fill="#003893"
      />
      <rect
        y="10"
        width="30"
        height="5"
        fill="#ffffff"
      />
      <rect
        y="11.67"
        width="30"
        height="1.66"
        fill="#cf2027"
      />
      <polygon
        points="11.25,8.05 11.44,8.64 12.06,8.64 11.56,9.00 11.75,9.59 11.25,9.22 10.75,9.59 10.94,9.00 10.44,8.64 11.06,8.64"
        fill="#f7d116"
      />
      <polygon
        points="13.37,8.74 13.56,9.33 14.18,9.33 13.68,9.69 13.87,10.28 13.37,9.91 12.87,10.28 13.06,9.69 12.56,9.33 13.18,9.33"
        fill="#f7d116"
      />
      <polygon
        points="14.67,10.54 14.86,11.13 15.48,11.13 14.98,11.49 15.17,12.08 14.67,11.71 14.17,12.08 14.36,11.49 13.86,11.13 14.48,11.13"
        fill="#f7d116"
      />
      <polygon
        points="14.67,12.76 14.86,13.35 15.48,13.35 14.98,13.71 15.17,14.30 14.67,13.93 14.17,14.30 14.36,13.71 13.86,13.35 14.48,13.35"
        fill="#f7d116"
      />
      <polygon
        points="13.37,14.56 13.56,15.15 14.18,15.15 13.68,15.51 13.87,16.10 13.37,15.73 12.87,16.10 13.06,15.51 12.56,15.15 13.18,15.15"
        fill="#f7d116"
      />
      <polygon
        points="11.25,15.25 11.44,15.84 12.06,15.84 11.56,16.20 11.75,16.79 11.25,16.42 10.75,16.79 10.94,16.20 10.44,15.84 11.06,15.84"
        fill="#f7d116"
      />
      <polygon
        points="9.13,14.56 9.32,15.15 9.94,15.15 9.44,15.51 9.63,16.10 9.13,15.73 8.63,16.10 8.82,15.51 8.32,15.15 8.94,15.15"
        fill="#f7d116"
      />
      <polygon
        points="7.83,12.76 8.02,13.35 8.64,13.35 8.14,13.71 8.33,14.30 7.83,13.93 7.33,14.30 7.52,13.71 7.02,13.35 7.64,13.35"
        fill="#f7d116"
      />
      <polygon
        points="7.83,10.54 8.02,11.13 8.64,11.13 8.14,11.49 8.33,12.08 7.83,11.71 7.33,12.08 7.52,11.49 7.02,11.13 7.64,11.13"
        fill="#f7d116"
      />
      <polygon
        points="9.13,8.74 9.32,9.33 9.94,9.33 9.44,9.69 9.63,10.28 9.13,9.91 8.63,10.28 8.82,9.69 8.32,9.33 8.94,9.33"
        fill="#f7d116"
      />
    </template>
    <template v-else-if="code === 'GW'">
      <rect
        width="30"
        height="10"
        fill="#fcd116"
      />
      <rect
        y="10"
        width="30"
        height="10"
        fill="#009e49"
      />
      <rect
        width="10"
        height="20"
        fill="#ce1126"
      />
      <polygon
        points="5.00,7.40 5.58,9.20 7.47,9.20 5.94,10.31 6.53,12.10 5.00,10.99 3.47,12.10 4.06,10.31 2.53,9.20 4.42,9.20"
        fill="#000000"
      />
    </template>
    <template v-else-if="code === 'ST'">
      <rect
        width="30"
        height="20"
        fill="#12ad2b"
      />
      <rect
        y="6"
        width="30"
        height="8"
        fill="#ffce00"
      />
      <polygon
        points="0,0 9,10 0,20"
        fill="#d21034"
      />
      <polygon
        points="15.00,7.70 15.52,9.29 17.19,9.29 15.84,10.27 16.35,11.86 15.00,10.88 13.65,11.86 14.16,10.27 12.81,9.29 14.48,9.29"
        fill="#000000"
      />
      <polygon
        points="22.00,7.70 22.52,9.29 24.19,9.29 22.84,10.27 23.35,11.86 22.00,10.88 20.65,11.86 21.16,10.27 19.81,9.29 21.48,9.29"
        fill="#000000"
      />
    </template>
    <template v-else>
      <rect
        width="30"
        height="20"
        fill="#e6e6e6"
      />
      <text
        x="15"
        y="13.5"
        text-anchor="middle"
        font-size="8"
        fill="#333333"
      >{{ code }}</text>
    </template>
  </svg>
</template>
