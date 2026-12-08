<script setup lang="ts">
// 搜索框：提交后把关键词写入 /search/?q=，空关键词不发起检索。
import AppIcon from "@/components/AppIcon.vue";
import { t } from "@/i18n";
import { ref, watch } from "vue";
import { useRouter } from "vue-router";

const props = defineProps<{ initialQuery?: string }>();
const router = useRouter();
const query = ref(props.initialQuery ?? "");

watch(
  () => props.initialQuery,
  (value) => {
    query.value = value ?? "";
  },
);

function submit(event: Event): void {
  event.preventDefault();
  const trimmed = query.value.trim();
  if (!trimmed) return;
  void router.push({ path: "/search/", query: { q: trimmed } });
}
</script>

<template>
  <form
    class="search-box"
    role="search"
    @submit="submit"
  >
    <label for="site-search">{{ t("search.label") }}</label>
    <div class="search-box__controls">
      <input
        id="site-search"
        v-model="query"
        type="search"
        name="q"
        :placeholder="t('search.placeholder')"
        autocomplete="off"
      >
      <button
        type="submit"
        :disabled="!query.trim()"
      >
        <AppIcon
          name="search"
          :size="20"
        />
        <span>{{ t("search.submit") }}</span>
      </button>
    </div>
  </form>
</template>
