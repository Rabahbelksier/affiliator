import { Platform } from "react-native";
import {
  preloadAppOfferDetails,
  setAppOfferFavorite,
  type AppOfferFavoriteResult,
} from "@workspace/api-client-react";

export interface OfferLinkItem {
  key: string;
  name_ar: string;
  name_en: string;
  link: string;
  success: boolean;
}

export interface ProductDetailsPayload {
  product_id: string;
  canonical_url: string;
  original_modirateur_id: string;
  effective_modirateur_id: string;
  country: string;
  language: string;
  title: string;
  image_url: string | null;
  price: string;
  original_price: string;
  final_price: string;
  discount: string;
  store_name: string;
  evaluate_rate: string;
  shop_url: string;
  affiliate_store_url: string;
  category_name: string;
  commission_rate: string;
  orders: string;
  shipping_fees: string;
  coupon_value: string;
  promo_codes: string[];
  offers: OfferLinkItem[];
  fetched_at: string;
}

export interface OfferCardSummary {
  id: number;
  modirateur_id: string;
  country: string;
  title: string;
  current_price: string;
  final_price: string;
  seller_coupon: string;
  observation: string;
  link_offer: string;
  image_url: string | null;
  discount: string | null;
  orders: string | null;
  evaluate_rate: string | null;
}

export interface OfferDetailsPayload {
  id: number;
  product_id: string | null;
  original_modirateur_id: string;
  effective_modirateur_id: string;
  country: string;
  offer_countries: string;
  title: string;
  image_url: string | null;
  current_price: string;
  original_price: string;
  final_price: string;
  discount: string;
  seller_coupon: string;
  observation: string;
  coupon_value: string;
  promo_codes: string[];
  store_name: string;
  evaluate_rate: string;
  shop_url: string;
  affiliate_store_url: string;
  category_name: string;
  orders: string;
  shipping_fees: string;
  buy_now_url: string;
  link_offer: string;
  share_text_ar: string;
  share_text_en: string;
  share_text: string;
}

export interface BootstrapPayload {
  original_modirateur_id: string;
  effective_modirateur_id: string;
  app_name: string;
  country: string;
  language: string;
  sharing_ar: string;
  sharing_en: string;
  social_links: {
    telegram_link: string;
    facebook_link: string;
    instagram_link: string;
    bot_link: string;
  };
  offers: OfferCardSummary[];
  version: string;
}

export function getBackendBaseUrl(): string {
  const envUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
  if (envUrl) {
    return envUrl.replace(/\/$/, "");
  }
  const domain = process.env.EXPO_PUBLIC_DOMAIN?.trim();
  if (domain) {
    return `https://${domain}`;
  }
  if (Platform.OS === "web" && typeof window !== "undefined") {
    return window.location.origin;
  }
  return "http://localhost:8000";
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${getBackendBaseUrl()}${path}`;
  const resp = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!resp.ok) {
    let detail: unknown = `HTTP ${resp.status}`;
    try {
      const json = await resp.json();
      detail = json.detail ?? detail;
    } catch {}
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail)) as Error & {
      status?: number;
      detail?: unknown;
    };
    err.status = resp.status;
    err.detail = detail;
    throw err;
  }

  return (await resp.json()) as T;
}

export async function syncAppUser(params: {
  modirateur_id: string;
  android_id: string;
  user_name: string;
  language: string;
  country: string;
}): Promise<void> {
  await apiRequest("/api/v1/app/users/sync", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function restoreAppUserProfile(params: {
  modirateur_id: string;
  android_id: string;
}): Promise<{
  user: { user_name: string; language: string; country: string } | null;
}> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8_000);
  try {
    return await apiRequest<{
      user: { user_name: string; language: string; country: string } | null;
    }>("/api/v1/app/users/restore", {
      method: "POST",
      body: JSON.stringify(params),
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timeout);
  }
}

export async function fetchAppBootstrap(
  modirateurId: string,
  country: string,
  language: string
): Promise<BootstrapPayload> {
  const qs = new URLSearchParams({ country, language }).toString();
  return apiRequest<BootstrapPayload>(
    `/api/v1/app/bootstrap/${encodeURIComponent(modirateurId)}?${qs}`
  );
}

export async function processProductLink(params: {
  modirateur_id: string;
  android_id: string;
  url: string;
  country: string;
  language: string;
  user_name: string;
}): Promise<ProductDetailsPayload> {
  return apiRequest<ProductDetailsPayload>("/api/v1/app/products/process", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function fetchOfferDetailsById(params: {
  offerId: number;
  modirateur_id: string;
  android_id: string;
  country: string;
  language: string;
  user_name: string;
  countRequest?: boolean;
}): Promise<OfferDetailsPayload> {
  const query = new URLSearchParams({
    modirateur_id: params.modirateur_id,
    android_id: params.android_id,
    country: params.country,
    language: params.language,
    user_name: params.user_name,
  }).toString();
  const response =
    params.countRequest === false
      ? await preloadAppOfferDetails(params.offerId, {
          modirateur_id: params.modirateur_id,
          android_id: params.android_id,
          country: params.country,
          language: params.language,
          user_name: params.user_name,
        })
      : await apiRequest<OfferDetailsPayload>(
          `/api/v1/app/offers/${params.offerId}?${query}`,
        );
  return {
    ...response,
    product_id: response.product_id ?? null,
    image_url: response.image_url ?? null,
  };
}

export async function setOfferFavoriteState(params: {
  offerId: number;
  modirateurId: string;
  androidId: string;
  isFavorite: boolean;
}): Promise<AppOfferFavoriteResult> {
  return setAppOfferFavorite(params.offerId, {
    modirateur_id: params.modirateurId,
    android_id: params.androidId,
    is_favorite: params.isFavorite,
  });
}
