import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { AppState, Platform } from "react-native";
import {
  MARKETER_CONFIG,
  SUPPORTED_COUNTRIES,
  type CountryCode,
  type LanguageCode,
} from "@/constants/marketerConfig";
import { translations } from "@/constants/translations";
import {
  fetchAppBootstrap,
  restoreAppUserProfile,
  setOfferFavoriteState,
  syncAppUser,
  type BootstrapPayload,
  type OfferDetailsPayload,
  type ProductDetailsPayload,
} from "@/lib/api";
import {
  getOrCreateStableDeviceId,
  clearQueuedOfferFavoriteSync,
  loadCachedBootstrap,
  loadFavorites,
  loadPendingOfferFavoriteSync,
  queueOfferFavoriteSync,
  loadUserProfile,
  saveCachedBootstrap,
  saveFavoritesList,
  saveUserProfile,
  seedPendingOfferFavoriteSync,
  type FavoriteSnapshot,
  type LocalUserProfile,
  type PendingOfferFavoriteSync,
} from "@/lib/storage";

interface AppContextValue {
  ready: boolean;
  androidId: string;
  modirateurId: string;
  profile: LocalUserProfile | null;
  language: LanguageCode;
  country: CountryCode;
  isRTL: boolean;
  t: (typeof translations)["ar"];
  bootstrap: BootstrapPayload | null;
  isOffline: boolean;
  isSyncing: boolean;
  favorites: FavoriteSnapshot[];
  // Transient navigation handoff (avoids huge URL params & preserves offline snapshots)
  activeProduct: ProductDetailsPayload | null;
  setActiveProduct: (p: ProductDetailsPayload | null) => void;
  activeOfferSnapshot: OfferDetailsPayload | null;
  activeOfferSnapshotCountsOnOpen: boolean;
  setActiveOfferSnapshot: (o: OfferDetailsPayload | null, countOnOpen?: boolean) => void;
  completeOnboarding: (name: string, country: CountryCode, language: LanguageCode) => Promise<void>;
  updateCountry: (nextCountry: CountryCode) => Promise<void>;
  updateLanguage: (nextLang: LanguageCode) => Promise<void>;
  refreshBootstrap: (overrideCountry?: CountryCode, overrideLang?: LanguageCode) => Promise<void>;
  addFavorite: (item: FavoriteSnapshot) => Promise<"saved" | "exists">;
  removeFavorite: (savedId: string) => Promise<void>;
  clearAllFavorites: () => Promise<void>;
  isFavorite: (savedId: string) => boolean;
}

const AppContext = createContext<AppContextValue | null>(null);

const BROWSER_MARKETER_SESSION_KEY = "offres365_browser_marketer_v1";
const APP_ROUTE_NAMES = new Set([
  "+not-found",
  "favorites",
  "index",
  "offer-details",
  "product-details",
]);

function getBrowserMarketerIdentifier(pathname?: string): string | null {
  if (Platform.OS !== "web" || !pathname || typeof window === "undefined") return null;

  const pathSegments = pathname.split("/").filter(Boolean);
  if (pathSegments[0] === "mobile") pathSegments.shift();

  if (pathSegments.length === 1 && !APP_ROUTE_NAMES.has(pathSegments[0].toLowerCase())) {
    try {
      const identifier = decodeURIComponent(pathSegments[0]).trim();
      if (identifier) return identifier;
    } catch {
      return null;
    }
  }

  try {
    return window.sessionStorage.getItem(BROWSER_MARKETER_SESSION_KEY);
  } catch {
    return null;
  }
}

export function AppProvider({
  children,
  browserPath,
}: {
  children: React.ReactNode;
  browserPath?: string;
}) {
  const browserIdentifier = getBrowserMarketerIdentifier(browserPath);
  const browserIdentifierRef = useRef(browserIdentifier);
  const [modirateurId, setModirateurId] = useState(
    () => browserIdentifier || MARKETER_CONFIG.MODIRATEUR_ID,
  );
  const [ready, setReady] = useState(false);
  const [androidId, setAndroidId] = useState("");
  const [profile, setProfile] = useState<LocalUserProfile | null>(null);
  const [bootstrap, setBootstrap] = useState<BootstrapPayload | null>(null);
  const [isOffline, setIsOffline] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [favorites, setFavorites] = useState<FavoriteSnapshot[]>([]);
  const [activeProduct, setActiveProduct] = useState<ProductDetailsPayload | null>(null);
  const [activeOfferSnapshot, setActiveOfferSnapshotState] =
    useState<OfferDetailsPayload | null>(null);
  const [activeOfferSnapshotCountsOnOpen, setActiveOfferSnapshotCountsOnOpen] = useState(false);

  const setActiveOfferSnapshot = useCallback(
    (snapshot: OfferDetailsPayload | null, countOnOpen = false) => {
      setActiveOfferSnapshotState(snapshot);
      setActiveOfferSnapshotCountsOnOpen(countOnOpen);
    },
    [],
  );

  const bootstrapVersionRef = useRef<string | null>(null);
  const favoriteSyncChainRef = useRef<Promise<void>>(Promise.resolve());
  const userSyncKeyRef = useRef<string | null>(null);

  const getOfferFavoriteSyncState = useCallback(
    (item: FavoriteSnapshot, isFavorite: boolean): PendingOfferFavoriteSync | null => {
      if (item.type !== "offer") return null;
      const savedIdMatch = item.savedId.match(/^offer_(\d+)$/);
      const offerId = item.offerSnapshot?.id ?? Number(savedIdMatch?.[1]);
      if (!Number.isInteger(offerId) || offerId <= 0) return null;
      return {
        modirateurId:
          item.offerSnapshot?.effective_modirateur_id ||
          item.offerSnapshot?.original_modirateur_id ||
          modirateurId,
        offerId,
        isFavorite,
      };
    },
    [modirateurId],
  );

  const syncQueuedOfferFavorites = useCallback(
    (updates: PendingOfferFavoriteSync[] = []) => {
      const operation = favoriteSyncChainRef.current.then(async () => {
        if (updates.length > 0) await queueOfferFavoriteSync(updates);
        if (!androidId) return;
        const pending = await loadPendingOfferFavoriteSync();
        for (const item of Object.values(pending)) {
          try {
            await setOfferFavoriteState({
              offerId: item.offerId,
              modirateurId: item.modirateurId,
              androidId,
              isFavorite: item.isFavorite,
            });
            await clearQueuedOfferFavoriteSync(item);
          } catch (error) {
            if ((error as { status?: number }).status === 404) {
              await clearQueuedOfferFavoriteSync(item);
              continue;
            }
            break;
          }
        }
      });
      const safeOperation = operation.catch(() => {});
      favoriteSyncChainRef.current = safeOperation;
      return safeOperation;
    },
    [androidId],
  );

  const language: LanguageCode = profile?.language ?? "ar";
  const country: CountryCode = profile?.country ?? "DZ";
  const isRTL = language === "ar";
  const t = translations[language];

  const refreshBootstrap = useCallback(
    async (overrideCountry?: CountryCode, overrideLang?: LanguageCode) => {
      const targetCountry = overrideCountry ?? country;
      const targetLang = overrideLang ?? language;
      setIsSyncing(true);
      try {
        const fresh = await fetchAppBootstrap(modirateurId, targetCountry, targetLang);
        setIsOffline(false);
        if (fresh.version !== bootstrapVersionRef.current) {
          bootstrapVersionRef.current = fresh.version;
          setBootstrap(fresh);
          await saveCachedBootstrap(fresh);
        }
      } catch {
        setIsOffline(true);
      } finally {
        setIsSyncing(false);
      }
    },
    [modirateurId, country, language]
  );

  useEffect(() => {
    if (!browserIdentifier) return;
    try {
      window.sessionStorage.setItem(BROWSER_MARKETER_SESSION_KEY, browserIdentifier);
    } catch {}
    if (browserIdentifier !== browserIdentifierRef.current) {
      browserIdentifierRef.current = browserIdentifier;
      setModirateurId(browserIdentifier);
    }
  }, [browserIdentifier]);

  // Section 19: On app opening -> display cached data immediately, then check backend once in background
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [deviceId, savedProfile, cachedBoot, savedFavs] = await Promise.all([
        getOrCreateStableDeviceId(),
        loadUserProfile(),
        loadCachedBootstrap(),
        loadFavorites(),
      ]);
      if (cancelled) return;

      let launchProfile = savedProfile;
      if (Platform.OS === "android" && !launchProfile?.onboarded) {
        try {
          const restored = await restoreAppUserProfile({
            modirateur_id: modirateurId,
            android_id: deviceId,
          });
          const restoredUser = restored.user;
          if (restoredUser?.user_name.trim()) {
            const restoredCountry = SUPPORTED_COUNTRIES.find(
              ({ code }) => code === restoredUser.country.trim().toUpperCase(),
            )?.code ?? "DZ";
            const restoredLanguage: LanguageCode =
              restoredUser.language.trim().toLowerCase() === "en" ? "en" : "ar";
            launchProfile = {
              userName: restoredUser.user_name.trim(),
              country: restoredCountry,
              language: restoredLanguage,
              onboarded: true,
            };
            await saveUserProfile(launchProfile);
          }
        } catch {
          // Keep onboarding available if the backend cannot restore the profile.
        }
      }
      if (cancelled) return;

      await seedPendingOfferFavoriteSync(
        savedFavs
          .map((item) => getOfferFavoriteSyncState(item, true))
          .filter((item): item is PendingOfferFavoriteSync => item !== null),
      ).catch(() => {});
      if (cancelled) return;

      setAndroidId(deviceId);
      setProfile(launchProfile);
      setFavorites(savedFavs);
      const expectedCachedId = browserIdentifier || MARKETER_CONFIG.MODIRATEUR_ID;
      if (cachedBoot?.original_modirateur_id === expectedCachedId) {
        bootstrapVersionRef.current = cachedBoot.version;
        setBootstrap(cachedBoot);
      }
      setReady(true);

      // Background refresh on launch only (no continuous polling)
      const cc = launchProfile?.country ?? "DZ";
      const lang = launchProfile?.language ?? "ar";
      try {
        const fresh = await fetchAppBootstrap(modirateurId, cc, lang);
        if (cancelled) return;
        setIsOffline(false);
        if (fresh.version !== bootstrapVersionRef.current) {
          bootstrapVersionRef.current = fresh.version;
          setBootstrap(fresh);
          await saveCachedBootstrap(fresh);
        }
      } catch {
        if (!cancelled) setIsOffline(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [browserIdentifier, getOfferFavoriteSyncState, modirateurId]);

  useEffect(() => {
    if (!ready || !androidId || !profile?.onboarded) return;

    const syncKey = JSON.stringify([
      modirateurId,
      androidId,
      profile.userName,
      profile.country,
      profile.language,
    ]);
    if (userSyncKeyRef.current === syncKey) return;
    userSyncKeyRef.current = syncKey;

    void syncAppUser({
      modirateur_id: modirateurId,
      android_id: androidId,
      user_name: profile.userName,
      language: profile.language,
      country: profile.country,
    }).catch(() => {
      if (userSyncKeyRef.current === syncKey) userSyncKeyRef.current = null;
    });
  }, [ready, androidId, modirateurId, profile]);

  useEffect(() => {
    if (!ready || !androidId) return;
    void syncQueuedOfferFavorites();
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active") void syncQueuedOfferFavorites();
    });
    return () => subscription.remove();
  }, [ready, androidId, syncQueuedOfferFavorites]);

  const completeOnboarding = useCallback(
    async (userName: string, selectedCountry: CountryCode, selectedLang: LanguageCode) => {
      const nextProfile: LocalUserProfile = {
        userName: userName.trim(),
        country: selectedCountry,
        language: selectedLang,
        onboarded: true,
      };
      setProfile(nextProfile);
      await saveUserProfile(nextProfile);

      const deviceId = androidId || (await getOrCreateStableDeviceId());
      setAndroidId(deviceId);

      await refreshBootstrap(selectedCountry, selectedLang);
    },
    [androidId, refreshBootstrap]
  );

  const updateCountry = useCallback(
    async (nextCountry: CountryCode) => {
      if (!profile || nextCountry === profile.country) return;
      const updated: LocalUserProfile = { ...profile, country: nextCountry };
      setProfile(updated);
      await saveUserProfile(updated);

      await refreshBootstrap(nextCountry, updated.language);
    },
    [profile, refreshBootstrap]
  );

  const updateLanguage = useCallback(
    async (nextLang: LanguageCode) => {
      if (!profile || nextLang === profile.language) return;
      const updated: LocalUserProfile = { ...profile, language: nextLang };
      setProfile(updated);
      await saveUserProfile(updated);

      await refreshBootstrap(updated.country, nextLang);
    },
    [profile, refreshBootstrap]
  );

  const addFavorite = useCallback(
    async (item: FavoriteSnapshot): Promise<"saved" | "exists"> => {
      if (favorites.some((f) => f.savedId === item.savedId)) {
        return "exists";
      }
      const next = [item, ...favorites];
      setFavorites(next);
      await saveFavoritesList(next);
      const syncState = getOfferFavoriteSyncState(item, true);
      if (syncState) void syncQueuedOfferFavorites([syncState]).catch(() => {});
      return "saved";
    },
    [favorites, getOfferFavoriteSyncState, syncQueuedOfferFavorites]
  );

  const removeFavorite = useCallback(
    async (savedId: string) => {
      const removed = favorites.find((favorite) => favorite.savedId === savedId);
      const next = favorites.filter((f) => f.savedId !== savedId);
      setFavorites(next);
      await saveFavoritesList(next);
      if (removed) {
        const syncState = getOfferFavoriteSyncState(removed, false);
        if (syncState) void syncQueuedOfferFavorites([syncState]).catch(() => {});
      }
    },
    [favorites, getOfferFavoriteSyncState, syncQueuedOfferFavorites]
  );

  const clearAllFavorites = useCallback(async () => {
    const syncStates = favorites
      .map((favorite) => getOfferFavoriteSyncState(favorite, false))
      .filter((item): item is PendingOfferFavoriteSync => item !== null);
    setFavorites([]);
    await saveFavoritesList([]);
    if (syncStates.length > 0) {
      void syncQueuedOfferFavorites(syncStates).catch(() => {});
    }
  }, [favorites, getOfferFavoriteSyncState, syncQueuedOfferFavorites]);

  const isFavorite = useCallback(
    (savedId: string) => favorites.some((f) => f.savedId === savedId),
    [favorites]
  );

  return (
    <AppContext.Provider
      value={{
        ready,
        androidId,
        modirateurId,
        profile,
        language,
        country,
        isRTL,
        t,
        bootstrap,
        isOffline,
        isSyncing,
        favorites,
        activeProduct,
        setActiveProduct,
        activeOfferSnapshot,
        activeOfferSnapshotCountsOnOpen,
        setActiveOfferSnapshot,
        completeOnboarding,
        updateCountry,
        updateLanguage,
        refreshBootstrap,
        addFavorite,
        removeFavorite,
        clearAllFavorites,
        isFavorite,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
