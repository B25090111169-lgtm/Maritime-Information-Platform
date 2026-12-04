<script setup lang="ts">
// 横向比对表：最多 3 家，可移除；保留原型表格，窄屏容器横向滚动。
import type { Provider } from "@/api/types";

const props = defineProps<{ providers: Provider[] }>();
const emit = defineEmits<{ remove: [id: string] }>();
</script>

<template>
  <section
    v-if="props.providers.length === 0"
    class="provider-compare empty-state"
    aria-labelledby="provider-compare-empty"
  >
    <h2 id="provider-compare-empty">
      横向比对
    </h2>
    <p>尚未选择服务商。勾选目录中的“比较”复选框，最多可比较 3 家。</p>
  </section>

  <section
    v-else
    class="provider-compare"
    aria-labelledby="provider-compare-heading"
  >
    <div class="section-heading">
      <p class="eyebrow">
        已选择 {{ props.providers.length }} / 3 家
      </p>
      <h2 id="provider-compare-heading">
        横向比对
      </h2>
    </div>
    <div
      class="provider-compare__scroll"
      tabindex="0"
      role="region"
      aria-label="比对表，可横向滚动"
    >
      <table aria-label="服务商横向比对">
        <thead>
          <tr>
            <th scope="col">
              比较项目
            </th>
            <th
              v-for="provider in props.providers"
              :key="provider.id"
              scope="col"
              data-compare-provider
            >
              <span>{{ provider.name }}</span>
              <button
                type="button"
                @click="emit('remove', provider.id)"
              >
                移除 {{ provider.name }}
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr data-compare-row="name">
            <th scope="row">
              名称
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.name }}
            </td>
          </tr>
          <tr data-compare-row="type">
            <th scope="row">
              类型
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.type }}
            </td>
          </tr>
          <tr data-compare-row="countries">
            <th scope="row">
              国家
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.countries.join("、") }}
            </td>
          </tr>
          <tr data-compare-row="services">
            <th scope="row">
              服务
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.services.join("、") }}
            </td>
          </tr>
          <tr data-compare-row="pricing">
            <th scope="row">
              收费模式
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.pricing_model }}
            </td>
          </tr>
          <tr data-compare-row="verified">
            <th scope="row">
              核验日期
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              <time :datetime="provider.verified_at">{{ provider.verified_at }}</time>
            </td>
          </tr>
          <tr data-compare-row="sponsor">
            <th scope="row">
              赞助标识
            </th>
            <td
              v-for="provider in props.providers"
              :key="provider.id"
            >
              {{ provider.is_sponsor ? "赞助商" : "非赞助商" }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
