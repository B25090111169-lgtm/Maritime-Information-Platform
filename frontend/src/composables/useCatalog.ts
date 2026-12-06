// 目录元数据共享状态：从 data/catalog.json 缓存分类、国别中文名与路径列表，
// 在 Vitest 无 fetch 环境或接口降级时安全回退为原始代码/slug，不阻塞页面渲染。

import { getCurrentInstance, onMounted, ref } from "vue";
import { api } from "@/api/client";
import type { CatalogData } from "@/api/types";

const catalog = ref<CatalogData | null>(null);
let inFlight: Promise<CatalogData | null> | null = null;

export async function loadCatalog(): Promise<CatalogData | null> {
  if (catalog.value) return catalog.value;
  if (inFlight) return inFlight;
  if (typeof fetch !== "function") return null;

  inFlight = (async () => {
    try {
      const data = await api.catalog();
      catalog.value = data;
      return data;
    } catch {
      return null;
    } finally {
      inFlight = null;
    }
  })();

  return inFlight;
}

export function resetCatalogForTests(): void {
  catalog.value = null;
  inFlight = null;
}

export function countryName(code: string): string | null {
  const normalized = code.trim().toUpperCase();
  if (!normalized || !catalog.value) return null;
  const match = catalog.value.countries.find(
    (item) => item.code.toUpperCase() === normalized,
  );
  return match ? match.name : null;
}

export function formatCountry(code: string): string {
  const normalized = code.trim().toUpperCase();
  const name = countryName(normalized);
  return name ? `${name} (${normalized})` : code;
}

export function categoryName(slug: string): string | null {
  if (!slug || !catalog.value) return null;
  const match = catalog.value.categories.find((item) => item.slug === slug);
  return match ? match.name : null;
}

export function useCatalog() {
  if (getCurrentInstance()) {
    onMounted(() => {
      void loadCatalog();
    });
  }

  return {
    catalog,
    loadCatalog,
    countryName,
    formatCountry,
    categoryName,
  };
}
