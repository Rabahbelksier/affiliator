import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  MARKETER_CONFIG,
  type CountryCode,
  type LanguageCode,
} from "@/constants/marketerConfig";
import { translations } from "@/constants/translations";
import {
  fetchAppBootstrap,
  syncAppUser,
  type BootstrapPayload,
  type OfferDetailsPayload,
  type ProductDetailsPayload,
} from "@/lib/api";
import {
  getOrCreateStableDeviceId,
  loadCachedBootstrap,
  loadFavorites,
  loadUserProfile,
  saveCachedBootstrap,
  saveFavoritesList,
  saveUserProfile,
  type FavoriteSnapshot,
  type LocalUserProfile,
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

export function AppProvider({ children }: { children: React.ReactNode }) {
  const modirateurId = MARKETER_CONFIG.MODIRATEUR_ID;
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

      setAndroidId(deviceId);
      setProfile(savedProfile);
      setFavorites(savedFavs);
      if (cachedBoot) {
        bootstrapVersionRef.current = cachedBoot.version;
        setBootstrap(cachedBoot);
      }
      setReady(true);

      // Background refresh on launch only (no continuous polling)
      const cc = savedProfile?.country ?? "DZ";
      const lang = savedProfile?.language ?? "ar";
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
  }, [modirateurId]);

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

      // Sync to users_app (non-blocking if offline)
      syncAppUser({
        modirateur_id: modirateurId,
        android_id: deviceId,
        user_name: nextProfile.userName,
        language: nextProfile.language,
        country: nextProfile.country,
      }).catch(() => {});

      await refreshBootstrap(selectedCountry, selectedLang);
    },
    [androidId, modirateurId, refreshBootstrap]
  );

  const updateCountry = useCallback(
    async (nextCountry: CountryCode) => {
      if (!profile || nextCountry === profile.country) return;
      const updated: LocalUserProfile = { ...profile, country: nextCountry };
      setProfile(updated);
      await saveUserProfile(updated);

      // Update DB immediately; never modify Favorites (Section 15.3)
      syncAppUser({
        modirateur_id: modirateurId,
        android_id: androidId,
        user_name: updated.userName,
        language: updated.language,
        country: nextCountry,
      }).catch(() => {});

      await refreshBootstrap(nextCountry, updated.language);
    },
    [profile, modirateurId, androidId, refreshBootstrap]
  );

  const updateLanguage = useCallback(
    async (nextLang: LanguageCode) => {
      if (!profile || nextLang === profile.language) return;
      const updated: LocalUserProfile = { ...profile, language: nextLang };
      setProfile(updated);
      await saveUserProfile(updated);

      // Update DB immediately; never modify Favorites (Section 15.3)
      syncAppUser({
        modirateur_id: modirateurId,
        android_id: androidId,
        user_name: updated.userName,
        language: nextLang,
        country: updated.country,
      }).catch(() => {});

      await refreshBootstrap(updated.country, nextLang);
    },
    [profile, modirateurId, androidId, refreshBootstrap]
  );

  const addFavorite = useCallback(
    async (item: FavoriteSnapshot): Promise<"saved" | "exists"> => {
      if (favorites.some((f) => f.savedId === item.savedId)) {
        return "exists";
      }
      const next = [item, ...favorites];
      setFavorites(next);
      await saveFavoritesList(next);
      return "saved";
    },
    [favorites]
  );

  const removeFavorite = useCallback(
    async (savedId: string) => {
      const next = favorites.filter((f) => f.savedId !== savedId);
      setFavorites(next);
      await saveFavoritesList(next);
    },
    [favorites]
  );

  const clearAllFavorites = useCallback(async () => {
    setFavorites([]);
    await saveFavoritesList([]);
  }, []);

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
