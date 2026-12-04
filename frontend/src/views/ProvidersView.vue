<script setup lang="ts">
// 服务商目录：按国别与服务同时筛选；最多比对 3 家，切换筛选不丢已选项。
// 前端加载全量目录后本地筛选和比对，不发任何写请求。
import { computed, ref } from "vue";
import { api } from "@/api/client";
import AsyncState from "@/components/AsyncState.vue";
import ProviderCompare from "@/components/ProviderCompare.vue";
import { useAsyncData } from "@/composables/useAsyncData";

const { data, status, error, reload } = useAsyncData((signal) => api.providers(signal));

const country = ref("");
const service = ref("");
const selectedIds = ref<string[]>([]);

const providers = computed(() => data.value?.items ?? []);
const filtered = computed(() =>
  providers.value.filter(
    (provider) =>
      (!country.value || provider.countries.includes(country.value)) &&
      (!service.value || provider.services.includes(service.value)),
  ),
);
const selected = computed(() =>
  selectedIds.value.flatMap((id) => {
    const provider = providers.value.find((item) => item.id === id);
    return provider ? [provider] : [];
  }),
);

function toggle(id: string): void {
  const current = selectedIds.value;
  if (current.includes(id)) {
    selectedIds.value = current.filter((item) => item !== id);
    return;
  }
  if (current.length >= 3) return;
  selectedIds.value = [...current, id];
}

function clearFilters(): void {
  country.value = "";
  service.value = "";
}
</script>

<template>
  <main class="page-shell">
    <header class="page-heading">
      <p class="eyebrow">
        公开信息 · 横向比对
      </p>
      <h1>服务商目录</h1>
      <p>
        按国家和服务筛选，最多选择三家进行比对。本站不推荐任何服务商，赞助标识也不构成质量担保，
        合作前请自行核验资质与授权范围。
      </p>
    </header>

    <AsyncState
      :status="status"
      :error="error"
      loading-text="正在读取服务商目录…"
      @retry="reload"
    >
      <template v-if="data">
        <section
          class="provider-directory"
          aria-label="服务商筛选与目录"
        >
          <div class="filter-form provider-filters">
            <label>
              国家
              <select
                v-model="country"
                name="country"
              >
                <option value="">全部国家</option>
                <option
                  v-for="code in data.facets.countries"
                  :key="code"
                  :value="code"
                >
                  {{ code }}
                </option>
              </select>
            </label>
            <label>
              服务
              <select
                v-model="service"
                name="service"
              >
                <option value="">全部服务</option>
                <option
                  v-for="item in data.facets.services"
                  :key="item"
                  :value="item"
                >
                  {{ item }}
                </option>
              </select>
            </label>
            <button
              class="provider-filters__clear"
              type="button"
              :disabled="!country && !service"
              @click="clearFilters"
            >
              清除筛选
            </button>
          </div>

          <p
            class="result-count"
            aria-live="polite"
          >
            当前显示 {{ filtered.length }} 家服务商
          </p>
          <p
            id="provider-selection-status"
            class="provider-selection-status"
            aria-live="polite"
          >
            已选择 {{ selectedIds.length }} 家，最多可比较 3 家
          </p>

          <div
            v-if="filtered.length > 0"
            class="provider-list"
            data-provider-results
          >
            <article
              v-for="provider in filtered"
              :key="provider.id"
              class="provider-card"
              data-provider-card
            >
              <h2>{{ provider.name }}</h2>
              <label class="provider-card__choice">
                <input
                  type="checkbox"
                  :checked="selectedIds.includes(provider.id)"
                  :disabled="selectedIds.length >= 3 && !selectedIds.includes(provider.id)"
                  aria-describedby="provider-selection-status"
                  @change="toggle(provider.id)"
                >
                <span>比较 {{ provider.name }}</span>
              </label>
              <dl class="provider-card__facts">
                <div>
                  <dt>类型</dt>
                  <dd>{{ provider.type }}</dd>
                </div>
                <div>
                  <dt>国家</dt>
                  <dd>{{ provider.countries.join("、") }}</dd>
                </div>
                <div>
                  <dt>服务</dt>
                  <dd>{{ provider.services.join("、") }}</dd>
                </div>
                <div>
                  <dt>收费模式</dt>
                  <dd>{{ provider.pricing_model }}</dd>
                </div>
                <div>
                  <dt>核验日期</dt>
                  <dd>
                    <time :datetime="provider.verified_at">{{ provider.verified_at }}</time>
                  </dd>
                </div>
                <div>
                  <dt>商业标识</dt>
                  <dd>{{ provider.is_sponsor ? "赞助商" : "非赞助商" }}</dd>
                </div>
              </dl>
              <a
                :href="provider.website"
                target="_blank"
                rel="noopener noreferrer"
              >
                访问 {{ provider.name }} 官网
                <span class="visually-hidden">（新标签页）</span>
              </a>
            </article>
          </div>
          <section
            v-else
            class="empty-state"
            data-provider-results
          >
            <h2>没有找到匹配服务商</h2>
            <p>国家与服务条件需同时满足，请调整或清除筛选条件。</p>
            <button
              class="empty-state__clear"
              type="button"
              @click="clearFilters"
            >
              清除筛选
            </button>
          </section>
        </section>
        <ProviderCompare
          :providers="selected"
          @remove="toggle"
        />
      </template>
    </AsyncState>
  </main>
</template>
