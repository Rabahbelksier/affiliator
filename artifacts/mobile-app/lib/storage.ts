/**
 * Local persistence layer using AsyncStorage (Sections 5.2, 15.1, 18, 19).
 *
 * - Device identifier: generates and persists a stable, policy-compliant app installation ID
 *   mapped to the existing "android_id" column in users_app.
 * - Favorites: stored 100% locally as complete snapshots (never synced to Supabase,
 *   never refreshed from server, never wiped on country/language changes, fully offline).
 * - Bootstrap cache: displayed immediately on launch for instant startup and offline use.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
import type { CountryCode, LanguageCode } from "@/constants/marketerConfig";
import type {
  BootstrapPayload,
  OfferDetailsPayload,
  ProductDetailsPayload,
} from "./api";

const KEYS = {
  DEVICE_ID: "@offres365_stable_android_id_v1",
  USER_PROFILE: "@offres365_user_profile_v1",
  BOOTSTRAP_CACHE: "@offres365_bootstrap_cache_v1",
  FAVORITES: "@offres365_favorites_v1",
  OFFER_DETAILS_CACHE: "@offres365_offer_details_cache_v1",
} as const;

export const OFFER_DETAILS_CACHE_TTL_MS = 6 * 60 * 60 * 1000;

export interface CachedOfferDetails {
  payload: OfferDetailsPayload;
  cachedAt: number;
}

export type OfferDetailsCache = Record<string, CachedOfferDetails>;

let offerDetailsCacheWriteQueue: Promise<void> = Promise.resolve();

function enqueueOfferDetailsCacheWrite<T>(write: () => Promise<T>): Promise<T> {
  const operation = offerDetailsCacheWriteQueue.then(write, write);
  offerDetailsCacheWriteQueue = operation.then(
    () => undefined,
    () => undefined,
  );
  return operation;
}

export function createOfferDetailsCacheKey(params: {
  offerId: number;
  modirateurId: string;
  country: CountryCode;
  language: LanguageCode;
}): string {
  return [
    params.modirateurId.trim(),
    params.country.toUpperCase(),
    params.language.toLowerCase(),
    String(params.offerId),
  ]
    .map(encodeURIComponent)
    .join(":");
}

export function isOfferDetailsCacheFresh(
  entry: CachedOfferDetails | undefined,
  now = Date.now(),
): boolean {
  return Boolean(
    entry &&
      Number.isFinite(entry.cachedAt) &&
      now - entry.cachedAt >= 0 &&
      now - entry.cachedAt < OFFER_DETAILS_CACHE_TTL_MS,
  );
}

export interface LocalUserProfile {
  userName: string;
  country: CountryCode;
  language: LanguageCode;
  onboarded: boolean;
}

export interface FavoriteSnapshot {
  savedId: string; // e.g. "product_100500..." or "offer_42"
  type: "product" | "offer";
  title: string;
  imageUrl: string | null;
  price: string;
  finalPrice: string;
  savedAt: string;
  productSnapshot?: ProductDetailsPayload;
  offerSnapshot?: OfferDetailsPayload;
}

function generateStableId(): string {
  const rand = () => Math.random().toString(36).slice(2, 10);
  return `dev_${Date.now().toString(36)}_${rand()}_${rand()}`;
}

export async function getOrCreateStableDeviceId(): Promise<string> {
  const existing = await AsyncStorage.getItem(KEYS.DEVICE_ID);
  if (existing && existing.trim()) {
    return existing;
  }
  const fresh = generateStableId();
  await AsyncStorage.setItem(KEYS.DEVICE_ID, fresh);
  return fresh;
}

export async function loadUserProfile(): Promise<LocalUserProfile | null> {
  const raw = await AsyncStorage.getItem(KEYS.USER_PROFILE);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as LocalUserProfile;
  } catch {
    return null;
  }
}

export async function saveUserProfile(profile: LocalUserProfile): Promise<void> {
  await AsyncStorage.setItem(KEYS.USER_PROFILE, JSON.stringify(profile));
}

export async function loadCachedBootstrap(): Promise<BootstrapPayload | null> {
  const raw = await AsyncStorage.getItem(KEYS.BOOTSTRAP_CACHE);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as BootstrapPayload;
  } catch {
    return null;
  }
}

export async function saveCachedBootstrap(data: BootstrapPayload): Promise<void> {
  await AsyncStorage.setItem(KEYS.BOOTSTRAP_CACHE, JSON.stringify(data));
}

export async function loadCachedOfferDetails(): Promise<OfferDetailsCache> {
  const raw = await AsyncStorage.getItem(KEYS.OFFER_DETAILS_CACHE);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw) as OfferDetailsCache;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    return Object.fromEntries(
      Object.entries(parsed).filter(
        ([, entry]) =>
          entry &&
          typeof entry === "object" &&
          Number.isFinite(entry.cachedAt) &&
          entry.payload &&
          typeof entry.payload === "object",
      ),
    );
  } catch {
    return {};
  }
}

export async function saveCachedOfferDetails(
  cacheKey: string,
  payload: OfferDetailsPayload,
): Promise<CachedOfferDetails> {
  return enqueueOfferDetailsCacheWrite(async () => {
    const entry: CachedOfferDetails = { payload, cachedAt: Date.now() };
    const cache = await loadCachedOfferDetails();
    const updated = { ...cache, [cacheKey]: entry };
    const retained = Object.entries(updated)
      .sort(([, a], [, b]) => b.cachedAt - a.cachedAt)
      .slice(0, 40);
    await AsyncStorage.setItem(
      KEYS.OFFER_DETAILS_CACHE,
      JSON.stringify(Object.fromEntries(retained)),
    );
    return entry;
  });
}

export async function removeCachedOfferDetails(cacheKey: string): Promise<void> {
  await enqueueOfferDetailsCacheWrite(async () => {
    const cache = await loadCachedOfferDetails();
    if (!(cacheKey in cache)) return;
    delete cache[cacheKey];
    await AsyncStorage.setItem(KEYS.OFFER_DETAILS_CACHE, JSON.stringify(cache));
  });
}

export async function loadFavorites(): Promise<FavoriteSnapshot[]> {
  const raw = await AsyncStorage.getItem(KEYS.FAVORITES);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as FavoriteSnapshot[]) : [];
  } catch {
    return [];
  }
}

export async function saveFavoritesList(items: FavoriteSnapshot[]): Promise<void> {
  await AsyncStorage.setItem(KEYS.FAVORITES, JSON.stringify(items));
}
