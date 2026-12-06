<script setup lang="ts">
// 可折叠结构化条件补充面板：国家选项严格动态取自 /api/v1/catalog，支持提交后补充条件并重新计算。
import { nextTick, ref } from "vue";
import type { Country, DecisionMode } from "@/api/types";

export interface ConditionFormState {
  destination_country: string;
  compare_country_a: string;
  compare_country_b: string;
  origin_country: string;
  transit_port: string;
  product: string;
  shipment_stage: string;
  hs_code: string;
  certificate_status: string;
}

const props = defineProps<{
  mode: DecisionMode;
  countries: Country[];
  catalogFailed?: boolean;
  modelValue: ConditionFormState;
  fieldErrors: Record<string, string>;
  hasResult: boolean;
  loading: boolean;
}>();

const emit = defineEmits<{
  "update:modelValue": [next: ConditionFormState];
  recalculate: [];
  reset: [];
}>();

const isOpen = ref(false);
const destinationRef = ref<HTMLSelectElement | null>(null);
const compareARef = ref<HTMLSelectElement | null>(null);
const originRef = ref<HTMLSelectElement | null>(null);
const transitRef = ref<HTMLInputElement | null>(null);
const productRef = ref<HTMLInputElement | null>(null);
const stageRef = ref<HTMLSelectElement | null>(null);
const hsCodeRef = ref<HTMLInputElement | null>(null);
const certRef = ref<HTMLSelectElement | null>(null);

function updateField<K extends keyof ConditionFormState>(key: K, value: string): void {
  emit("update:modelValue", {
    ...props.modelValue,
    [key]: value,
  });
}

function onDetailsToggle(event: Event): void {
  isOpen.value = (event.target as HTMLDetailsElement).open;
}

async function focusField(key: string): Promise<void> {
  isOpen.value = true;
  await nextTick();
  if (key === "destination_country") destinationRef.value?.focus();
  else if (key === "compare_countries") compareARef.value?.focus();
  else if (key === "origin_country") originRef.value?.focus();
  else if (key === "transit_port") transitRef.value?.focus();
  else if (key === "product") productRef.value?.focus();
  else if (key === "shipment_stage") stageRef.value?.focus();
  else if (key === "hs_code") hsCodeRef.value?.focus();
  else if (key === "certificate_status") certRef.value?.focus();
  else {
    const fallback = destinationRef.value ?? compareARef.value;
    fallback?.focus();
  }
}

defineExpose({ focusField, openPanel: () => { isOpen.value = true; } });
</script>

<template>
  <details
    class="assistant-conditions"
    :open="isOpen"
    data-conditions-panel
    @toggle="onDetailsToggle"
  >
    <summary>
      <span>补充业务条件（可选，支持按当前条件重新计算）</span>
      <span class="assistant-conditions__summary-hint">
        {{ isOpen ? "收起" : "展开设置国别、港口、阶段与证书状态" }}
      </span>
    </summary>

    <div class="assistant-conditions__body">
      <p
        v-if="props.catalogFailed && props.countries.length === 0"
        class="field-hint"
        role="status"
      >
        国别目录暂未加载，可在上方问题中直接写明目的国或过境港。
      </p>

      <div class="assistant-conditions__grid">
        <template v-if="props.mode === 'compare'">
          <div class="form-field">
            <label for="cond-compare-a">对比国别 A</label>
            <select
              id="cond-compare-a"
              ref="compareARef"
              name="compare_country_a"
              :value="props.modelValue.compare_country_a"
              :aria-invalid="Boolean(props.fieldErrors.compare_countries)"
              :aria-describedby="props.fieldErrors.compare_countries ? 'cond-compare-error' : undefined"
              @change="updateField('compare_country_a', ($event.target as HTMLSelectElement).value)"
            >
              <option value="">
                自动（由问题识别）
              </option>
              <option
                v-for="country in props.countries"
                :key="country.code"
                :value="country.code"
              >
                {{ country.name }} ({{ country.code }})
              </option>
            </select>
          </div>

          <div class="form-field">
            <label for="cond-compare-b">对比国别 B</label>
            <select
              id="cond-compare-b"
              name="compare_country_b"
              :value="props.modelValue.compare_country_b"
              :aria-invalid="Boolean(props.fieldErrors.compare_countries)"
              :aria-describedby="props.fieldErrors.compare_countries ? 'cond-compare-error' : undefined"
              @change="updateField('compare_country_b', ($event.target as HTMLSelectElement).value)"
            >
              <option value="">
                自动（由问题识别）
              </option>
              <option
                v-for="country in props.countries"
                :key="country.code"
                :value="country.code"
              >
                {{ country.name }} ({{ country.code }})
              </option>
            </select>
            <p
              v-if="props.fieldErrors.compare_countries"
              id="cond-compare-error"
              class="form-error"
            >
              {{ props.fieldErrors.compare_countries }}
            </p>
          </div>
        </template>

        <div
          v-else
          class="form-field"
        >
          <label for="cond-destination">最终进口国</label>
          <select
            id="cond-destination"
            ref="destinationRef"
            name="destination_country"
            :value="props.modelValue.destination_country"
            :aria-invalid="Boolean(props.fieldErrors.destination_country)"
            :aria-describedby="props.fieldErrors.destination_country ? 'cond-dest-error' : undefined"
            @change="updateField('destination_country', ($event.target as HTMLSelectElement).value)"
          >
            <option value="">
              自动（由问题识别）
            </option>
            <option
              v-for="country in props.countries"
              :key="country.code"
              :value="country.code"
            >
              {{ country.name }} ({{ country.code }})
            </option>
          </select>
          <p
            v-if="props.fieldErrors.destination_country"
            id="cond-dest-error"
            class="form-error"
          >
            {{ props.fieldErrors.destination_country }}
          </p>
        </div>

        <div class="form-field">
          <label for="cond-origin">起运国</label>
          <select
            id="cond-origin"
            ref="originRef"
            name="origin_country"
            :value="props.modelValue.origin_country"
            :aria-invalid="Boolean(props.fieldErrors.origin_country)"
            @change="updateField('origin_country', ($event.target as HTMLSelectElement).value)"
          >
            <option value="">
              自动（由问题识别）
            </option>
            <option value="CN">
              中国 (CN)
            </option>
          </select>
          <p
            v-if="props.fieldErrors.origin_country"
            class="form-error"
          >
            {{ props.fieldErrors.origin_country }}
          </p>
        </div>

        <div class="form-field">
          <label for="cond-transit">过境/卸货港（可选）</label>
          <input
            id="cond-transit"
            ref="transitRef"
            name="transit_port"
            type="text"
            list="assistant-transit-ports"
            placeholder="如：Mombasa、Dar es Salaam"
            :value="props.modelValue.transit_port"
            @input="updateField('transit_port', ($event.target as HTMLInputElement).value)"
          >
          <datalist id="assistant-transit-ports">
            <option value="Mombasa" />
            <option value="Dar es Salaam" />
            <option value="Lagos" />
            <option value="Tema" />
          </datalist>
        </div>

        <div class="form-field">
          <label for="cond-product">建材产品（可选）</label>
          <input
            id="cond-product"
            ref="productRef"
            name="product"
            type="text"
            placeholder="如：瓷砖、钢材、水泥、铝型材"
            :value="props.modelValue.product"
            @input="updateField('product', ($event.target as HTMLInputElement).value)"
          >
        </div>

        <div class="form-field">
          <label for="cond-stage">物流与装船阶段</label>
          <select
            id="cond-stage"
            ref="stageRef"
            name="shipment_stage"
            :value="props.modelValue.shipment_stage"
            @change="updateField('shipment_stage', ($event.target as HTMLSelectElement).value)"
          >
            <option value="">
              自动（由问题识别）
            </option>
            <option value="before_shipment">
              装船前 (before_shipment)
            </option>
            <option value="in_transit">
              运输在途 (in_transit)
            </option>
            <option value="at_port_or_clearance">
              到港/清关阶段 (at_port_or_clearance)
            </option>
            <option value="planning">
              前期评估/备货阶段 (planning)
            </option>
          </select>
        </div>

        <div class="form-field">
          <label for="cond-hs">HS 编码（可选）</label>
          <input
            id="cond-hs"
            ref="hsCodeRef"
            name="hs_code"
            type="text"
            inputmode="numeric"
            placeholder="如：690721"
            :value="props.modelValue.hs_code"
            @input="updateField('hs_code', ($event.target as HTMLInputElement).value)"
          >
        </div>

        <div class="form-field">
          <label for="cond-cert">认证/证书状态</label>
          <select
            id="cond-cert"
            ref="certRef"
            name="certificate_status"
            :value="props.modelValue.certificate_status"
            @change="updateField('certificate_status', ($event.target as HTMLSelectElement).value)"
          >
            <option value="">
              自动（由问题识别）
            </option>
            <option value="missing_or_deferred">
              尚未取得 / 拟到港后补证
            </option>
            <option value="obtained">
              已取得装运前证书
            </option>
            <option value="in_progress">
              办理/检验进行中
            </option>
            <option value="exempt_claimed">
              拟申请或主张豁免
            </option>
          </select>
        </div>
      </div>

      <div class="assistant-conditions__actions">
        <button
          v-if="props.hasResult"
          type="button"
          class="button-link"
          data-recalculate
          :disabled="props.loading"
          @click="emit('recalculate')"
        >
          {{ props.loading ? "正在重算…" : "按当前条件重新计算" }}
        </button>
        <button
          type="button"
          class="assistant-btn-secondary"
          data-reset-conditions
          :disabled="props.loading"
          @click="emit('reset')"
        >
          重置条件
        </button>
      </div>
    </div>
  </details>
</template>
