// 复核状态与缺失值的统一文案。状态由后端业务时钟计算，前端只负责呈现，
// 并始终同时给出文字，不单靠颜色区分。

import type { ChangeType, ReviewState } from "@/api/types";

export const REVIEW_LABELS: Record<ReviewState, string> = {
  current: "已核验",
  due: "待复核",
  expired: "已失效",
  draft: "待复核",
};

export const CHANGE_TYPE_LABELS: Record<ChangeType, string> = {
  created: "新增",
  updated: "更新",
  verified: "复核",
  expired: "失效",
};

export const UNSPECIFIED = "官方来源未说明";
export const UNDATED = "发布日期未注明";
export const FIRST_PUBLISH = "无（首次发布）";

export function orUnspecified(value: string | null | undefined): string {
  return value && value.trim() ? value : UNSPECIFIED;
}

export const COST_OPTIONS = [
  { value: "free", label: "官方明确免费" },
  { value: "paid", label: "官方列明收费" },
  { value: "unknown", label: "官方来源未说明" },
] as const;

export const UPDATED_OPTIONS = [
  { value: "all", label: "全部时间" },
  { value: "30", label: "近 30 天" },
  { value: "90", label: "近 90 天" },
] as const;
