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
} as const;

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
