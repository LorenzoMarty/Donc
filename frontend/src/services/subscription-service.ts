import { apiFetch } from "@/lib/http-client";
import type {
  AdminFunnel,
  AdminReferrals,
  AdminSubscribersResponse,
  CheckoutResponse,
  Coupon,
  ReconciliationIssue,
  ReferralSummary,
  Subscription,
  SubscriptionCycle,
  SubscriptionPayment,
  SubscriptionRefund,
} from "@/types/api";

export const subscriptionApi = {
  checkout: (cycle: SubscriptionCycle, couponCode?: string) =>
    apiFetch<CheckoutResponse>("/subscriptions/checkout", {
      method: "POST",
      body: JSON.stringify({ cycle, coupon_code: couponCode || undefined, accept_terms: true }),
    }),
  me: () => apiFetch<Subscription | null>("/subscriptions/me"),
  referral: () => apiFetch<ReferralSummary>("/subscriptions/referral"),
  changePlan: (cycle: SubscriptionCycle) =>
    apiFetch<Subscription>("/subscriptions/change-plan", { method: "POST", body: JSON.stringify({ cycle }) }),
  payments: () => apiFetch<SubscriptionPayment[]>("/subscriptions/payments"),
  cancel: () => apiFetch<Subscription>("/subscriptions/cancel", { method: "POST" }),
};

export const adminSubscriptionApi = {
  referrals: () => apiFetch<AdminReferrals>("/admin/referrals"),
  applyReferralReward: (id: number) => apiFetch<null>(`/admin/referrals/${id}/apply-reward`, { method: "POST" }),

  funnel: (days = 30) => apiFetch<AdminFunnel>(`/admin/funnel?days=${days}`),
  refund: (userId: number) => apiFetch<SubscriptionRefund>(`/admin/subscribers/${userId}/refund`, { method: "POST" }),
  reconciliation: () => apiFetch<ReconciliationIssue[]>("/admin/reconciliation"),
  subscribers: (limit = 50, offset = 0) => apiFetch<AdminSubscribersResponse>(`/admin/subscribers?limit=${limit}&offset=${offset}`),
  coupons: (limit = 50, offset = 0) => apiFetch<{ items: Coupon[]; total: number }>(`/admin/coupons?limit=${limit}&offset=${offset}`),
  createCoupon: (payload: {
    code: string;
    discount_type: "percent" | "fixed";
    discount_value: number;
    valid_from?: string | null;
    valid_until?: string | null;
    max_uses?: number | null;
  }) => apiFetch<Coupon>("/admin/coupons", { method: "POST", body: JSON.stringify(payload) }),
  updateCoupon: (
    id: number,
    payload: Partial<{
      discount_type: "percent" | "fixed";
      discount_value: number;
      valid_from: string | null;
      valid_until: string | null;
      max_uses: number | null;
      active: boolean;
    }>,
  ) => apiFetch<Coupon>(`/admin/coupons/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deactivateCoupon: (id: number) => apiFetch<Coupon>(`/admin/coupons/${id}/deactivate`, { method: "POST" }),
};
