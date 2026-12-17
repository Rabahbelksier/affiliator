import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Linking,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import * as Haptics from "expo-haptics";
import { Feather, FontAwesome5, Ionicons } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import colors from "@/constants/colors";
import {
  MARKETER_CONFIG,
  SUPPORTED_COUNTRIES,
  type CountryCode,
  type LanguageCode,
} from "@/constants/marketerConfig";
import { getMarketerIconSource } from "@/constants/marketerIcons";
import { useApp } from "@/contexts/AppContext";
import {
  fetchOfferDetailsById,
  processProductLink,
  type OfferCardSummary,
  type OfferDetailsPayload,
} from "@/lib/api";
import {
  createOfferDetailsCacheKey,
  isOfferDetailsCacheFresh,
  loadCachedOfferDetails,
  saveCachedOfferDetails,
  type CachedOfferDetails,
  type OfferDetailsCache,
} from "@/lib/storage";
import { getContentTextStyle } from "@/lib/textDirection";
import { getTopContentPadding } from "@/lib/layoutInsets";

const C = colors.light;
const H = colors.home;

export default function HomeScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const {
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
    favorites,
    completeOnboarding,
    updateCountry,
    updateLanguage,
    setActiveProduct,
    setActiveOfferSnapshot,
    addFavorite,
    removeFavorite,
    isFavorite,
  } = useApp();

  // First-launch onboarding state
  const [onboardName, setOnboardName] = useState("");
  const [onboardLang, setOnboardLang] = useState<LanguageCode>("ar");
  const [onboardCountry, setOnboardCountry] = useState<CountryCode>("DZ");
  const [savingOnboard, setSavingOnboard] = useState(false);

  // Home state
  const [urlInput, setUrlInput] = useState("");
  const [loadingProduct, setLoadingProduct] = useState(false);
  const [savingLink, setSavingLink] = useState(false);
  const [countryModalOpen, setCountryModalOpen] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [offerDetailsCache, setOfferDetailsCache] = useState<OfferDetailsCache>({});
  const prefetchRequestsRef = useRef<Map<string, Promise<OfferDetailsPayload>>>(new Map());
  const offers = bootstrap?.offers ?? [];

  const showToast = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? null : prev)), 2500);
  };

  useEffect(() => {
    if (!ready || !profile?.onboarded || !androidId || offers.length === 0) return;

    let cancelled = false;
    const userName = profile.userName;

    const preloadOffers = async () => {
      let cache: OfferDetailsCache = {};
      try {
        cache = await loadCachedOfferDetails();
      } catch {}
      if (cancelled) return;

      setOfferDetailsCache((current) => ({ ...cache, ...current }));

      const offersToLoad = offers.filter((card) => {
        const key = createOfferDetailsCacheKey({
          offerId: card.id,
          modirateurId,
          country,
          language,
        });
        return !isOfferDetailsCacheFresh(cache[key]);
      });

      for (let index = 0; index < offersToLoad.length; index += 2) {
        const batch = offersToLoad.slice(index, index + 2);
        await Promise.all(
          batch.map(async (card) => {
            const cacheKey = createOfferDetailsCacheKey({
              offerId: card.id,
              modirateurId,
              country,
              language,
            });

            let request = prefetchRequestsRef.current.get(cacheKey);
            if (!request) {
              request = fetchOfferDetailsById({
                offerId: card.id,
                modirateur_id: modirateurId,
                android_id: androidId,
                country,
                language,
                user_name: userName,
                countRequest: false,
              });
              prefetchRequestsRef.current.set(cacheKey, request);
              void request.then(
                () => {
                  if (prefetchRequestsRef.current.get(cacheKey) === request) {
                    prefetchRequestsRef.current.delete(cacheKey);
                  }
                },
                () => {
                  if (prefetchRequestsRef.current.get(cacheKey) === request) {
                    prefetchRequestsRef.current.delete(cacheKey);
                  }
                },
              );
            }

            try {
              const details = await request;
              if (cancelled) return;

              let entry: CachedOfferDetails = { payload: details, cachedAt: Date.now() };
              try {
                entry = await saveCachedOfferDetails(cacheKey, details);
              } catch {}
              if (cancelled) return;

              setOfferDetailsCache((current) => ({ ...current, [cacheKey]: entry }));
              if (details.image_url) {
                void Image.prefetch(details.image_url).catch(() => {});
              }
            } catch {
              // Keep the home cards usable when a background preload fails.
            }
          }),
        );
      }
    };

    void preloadOffers();
    return () => {
      cancelled = true;
    };
  }, [ready, profile, androidId, offers, modirateurId, country, language]);

  const topPad = getTopContentPadding(insets.top);
  const bottomPad = Platform.OS === "web" ? 34 : Math.max(insets.bottom, 16);

  if (!ready) {
    return (
      <View style={[styles.centerScreen, { backgroundColor: C.background }]}>
        <ActivityIndicator size="large" color={C.primary} />
      </View>
    );
  }

  // ── Section 15.1: First-Launch Onboarding ──────────────────────────────────
  if (!profile || !profile.onboarded) {
    const obRTL = onboardLang === "ar";
    const handleSaveOnboarding = async () => {
      if (!onboardName.trim()) {
        Alert.alert("", onboardLang === "ar" ? "يرجى إدخال الاسم" : "Please enter your name");
        return;
      }
      setSavingOnboard(true);
      try {
        if (Platform.OS !== "web") {
          await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
        }
        await completeOnboarding(onboardName.trim(), onboardCountry, onboardLang);
      } finally {
        setSavingOnboard(false);
      }
    };

    return (
      <View style={[styles.screen, { paddingTop: topPad, paddingBottom: bottomPad }]}>
        <ScrollView contentContainerStyle={styles.onboardScroll} keyboardShouldPersistTaps="handled">
          <View style={styles.onboardLogoWrap}>
            <LinearGradient
              colors={[C.primaryLight, C.primaryDark]}
              style={styles.logoBag}
              start={{ x: 0, y: 0 }}
              end={{ x: 1, y: 1 }}
            >
              <Feather name="shopping-bag" size={28} color="#FFFFFF" />
            </LinearGradient>
            <Text style={styles.brandTitle}>
              {bootstrap?.app_name || MARKETER_CONFIG.FALLBACK_APP_NAME}
            </Text>
            <Text style={styles.onboardSubtitle}>
              {onboardLang === "ar"
                ? "أدخل بياناتك لتخصيص أفضل عروض وأكواد خصم AliExpress"
                : "Set up your profile to get personalized AliExpress deals and promo codes"}
            </Text>
          </View>

          <View style={styles.card}>
            <Text style={[styles.fieldLabel, obRTL && styles.textRight]}>
              {onboardLang === "ar" ? "الاسم" : "Your Name"}
            </Text>
            <TextInput
              style={[styles.textInput, obRTL && styles.textRight]}
              placeholder={onboardLang === "ar" ? "أدخل اسمك..." : "Enter your name..."}
              placeholderTextColor={C.mutedForeground}
              value={onboardName}
              onChangeText={setOnboardName}
              testID="input-onboarding-name"
            />

            <Text style={[styles.fieldLabel, obRTL && styles.textRight, { marginTop: 18 }]}>
              {onboardLang === "ar" ? "اختر اللغة" : "Language"}
            </Text>
            <View style={[styles.chipRow, obRTL && styles.rowReverse]}>
              {(
                [
                  { code: "ar", label: "العربية" },
                  { code: "en", label: "English" },
                ] as const
              ).map((item) => {
                const active = onboardLang === item.code;
                return (
                  <Pressable
                    key={item.code}
                    onPress={() => setOnboardLang(item.code)}
                    style={[styles.optionChip, active && styles.optionChipActive]}
                    testID={`btn-onboard-lang-${item.code}`}
                  >
                    <Text style={[styles.optionChipText, active && styles.optionChipTextActive]}>
                      {item.label}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <Text style={[styles.fieldLabel, obRTL && styles.textRight, { marginTop: 18 }]}>
              {onboardLang === "ar" ? "اختر البلد" : "Country"}
            </Text>
            <View style={[styles.countryGrid, obRTL && styles.rowReverse]}>
              {SUPPORTED_COUNTRIES.map((c) => {
                const active = onboardCountry === c.code;
                return (
                  <Pressable
                    key={c.code}
                    onPress={() => setOnboardCountry(c.code)}
                    style={[styles.countryTile, active && styles.optionChipActive]}
                    testID={`btn-onboard-country-${c.code}`}
                  >
                    <Text style={[styles.countryCode, active && styles.optionChipTextActive]}>
                      {c.code}
                    </Text>
                    <Text style={[styles.countryName, active && styles.optionChipTextActive]}>
                      {onboardLang === "ar" ? c.nameAr : c.nameEn}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <Pressable
              onPress={handleSaveOnboarding}
              disabled={savingOnboard}
              style={{ marginTop: 24 }}
              testID="btn-onboard-save"
            >
              <LinearGradient
                colors={[C.primaryLight, C.primaryDark]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0 }}
                style={styles.primaryPillBtn}
              >
                {savingOnboard ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={styles.primaryPillBtnText}>
                    {onboardLang === "ar" ? "حفظ والمتابعة" : "Save & Continue"}
                  </Text>
                )}
              </LinearGradient>
            </Pressable>
          </View>
        </ScrollView>
      </View>
    );
  }

  // ── Home Screen Handlers ───────────────────────────────────────────────────
  const appName = bootstrap?.app_name || MARKETER_CONFIG.FALLBACK_APP_NAME;
  const homeIconId =
    Platform.OS === "web"
      ? bootstrap?.effective_modirateur_id || MARKETER_CONFIG.MODIRATEUR_ID
      : MARKETER_CONFIG.MODIRATEUR_ID;
  const homeIconSource = getMarketerIconSource(
    homeIconId,
    MARKETER_CONFIG.MODIRATEUR_ID,
  );
  const socialLinks = bootstrap?.social_links;

  const handleShareApp = async () => {
    const defaultShareTemplate = `${appName} — ${t.appSubtitle}\n{link_page}`;
    const shareTemplate =
      language === "ar"
        ? bootstrap?.sharing_ar || defaultShareTemplate
        : bootstrap?.sharing_en || defaultShareTemplate;
    const shareText = shareTemplate
      .split("{link_page}")
      .join(bootstrap?.link_page ?? "");
    try {
      await Share.share({ message: shareText });
    } catch {}
  };

  const handleGetOffers = async () => {
    const trimmed = urlInput.trim();
    if (!trimmed) {
      showToast(t.invalidLink);
      return;
    }
    setLoadingProduct(true);
    try {
      const data = await processProductLink({
        modirateur_id: modirateurId,
        android_id: androidId,
        url: trimmed,
        country,
        language,
        user_name: profile.userName,
      });
      setActiveProduct(data);
      router.push("/product-details");
    } catch (err) {
      const status = (err as { status?: number }).status;
      showToast(status === 400 ? t.invalidLink : t.linkFetchError);
    } finally {
      setLoadingProduct(false);
    }
  };

  // Section 15.2: Save link retrieves product details in background & saves to Favorites WITHOUT navigating
  const handleSaveLink = async () => {
    const trimmed = urlInput.trim();
    if (!trimmed) {
      showToast(t.invalidLink);
      return;
    }
    setSavingLink(true);
    try {
      const data = await processProductLink({
        modirateur_id: modirateurId,
        android_id: androidId,
        url: trimmed,
        country,
        language,
        user_name: profile.userName,
      });
      const result = await addFavorite({
        savedId: `product_${data.product_id}`,
        type: "product",
        title: data.title,
        imageUrl: data.image_url,
        price: data.price,
        finalPrice: data.final_price,
        savedAt: new Date().toISOString(),
        productSnapshot: data,
      });
      if (Platform.OS !== "web") {
        await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      }
      showToast(result === "saved" ? t.savedToFavorites : t.alreadyInFavorites);
      setUrlInput("");
    } catch (err) {
      const status = (err as { status?: number }).status;
      showToast(status === 400 ? t.invalidLink : t.linkFetchError);
    } finally {
      setSavingLink(false);
    }
  };

  const handleOpenOffer = (card: OfferCardSummary) => {
    const cachedDetails = offerDetailsCache[getCardCacheKey(card)]?.payload ?? null;
    setActiveOfferSnapshot(cachedDetails, Boolean(cachedDetails));
    router.push({ pathname: "/offer-details", params: { offerId: String(card.id) } });
  };

  const handleToggleOfferFavorite = async (card: OfferCardSummary) => {
    const savedId = `offer_${card.id}`;
    try {
      if (isFavorite(savedId)) {
        await removeFavorite(savedId);
        showToast(t.removedFromFavorites);
        return;
      }

      const cacheKey = getCardCacheKey(card);
      let details = offerDetailsCache[cacheKey]?.payload ?? null;
      if (!details) {
        let request = prefetchRequestsRef.current.get(cacheKey);
        if (!request) {
          request = fetchOfferDetailsById({
            offerId: card.id,
            modirateur_id: modirateurId,
            android_id: androidId,
            country,
            language,
            user_name: profile.userName,
            countRequest: false,
          });
          prefetchRequestsRef.current.set(cacheKey, request);
        }

        try {
          details = await request;
        } finally {
          if (prefetchRequestsRef.current.get(cacheKey) === request) {
            prefetchRequestsRef.current.delete(cacheKey);
          }
        }

        const entry: CachedOfferDetails = { payload: details, cachedAt: Date.now() };
        setOfferDetailsCache((current) => ({ ...current, [cacheKey]: entry }));
        void saveCachedOfferDetails(cacheKey, details).catch(() => {});
      }

      const result = await addFavorite({
        savedId,
        type: "offer",
        title: details.title,
        imageUrl: details.image_url,
        price: details.current_price,
        finalPrice: details.final_price,
        savedAt: new Date().toISOString(),
        offerSnapshot: details,
      });
      if (Platform.OS !== "web") {
        await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      }
      showToast(result === "saved" ? t.savedToFavorites : t.alreadyInFavorites);
    } catch {
      showToast(t.linkFetchError);
    }
  };

  const openExternal = (url?: string) => {
    if (url && url.trim()) {
      Linking.openURL(url.trim()).catch(() => {});
    }
  };

  const getCardCacheKey = (card: OfferCardSummary) =>
    createOfferDetailsCacheKey({
      offerId: card.id,
      modirateurId,
      country,
      language,
    });

  const computeDiscountBadge = (
    card: OfferCardSummary,
    details?: OfferDetailsPayload,
  ): string => {
    const officialDiscount = (details?.discount || card.discount || "").trim();
    return officialDiscount && officialDiscount !== "0%" && officialDiscount !== "N/A"
      ? officialDiscount
      : "50%";
  };

  return (
    <View style={[styles.screen, styles.homeScreen]}>
      <Image
        pointerEvents="none"
        source={require("../assets/images/offers365-reference-wallpaper.jpg")}
        style={styles.homeWallpaper}
        contentFit="cover"
        transition={0}
      />
      {toastMsg ? (
        <View style={[styles.toastBanner, { top: topPad + 8 }]}>
          <Text style={styles.toastText}>{toastMsg}</Text>
        </View>
      ) : null}

      <View style={[styles.fixedTopPanel, { paddingTop: topPad }]}>
        {/* ── Top Bar ── */}
        <View style={styles.headerRow}>
          <Pressable
            onPress={() => router.push("/favorites")}
            style={styles.headerIconBtn}
            testID="btn-nav-favorites"
          >
            <Ionicons
              name={favorites.length > 0 ? "heart" : "heart-outline"}
              size={27}
              color={favorites.length > 0 ? C.badgeRed : C.foreground}
            />
            {favorites.length > 0 ? (
              <View style={styles.favCountDot}>
                <Text style={styles.favCountText}>{favorites.length}</Text>
              </View>
            ) : null}
          </Pressable>

          <View style={styles.brandCenter}>
            <View style={styles.brandTitleRow}>
              <Image
                source={homeIconSource}
                style={styles.homeBrandIcon}
                contentFit="contain"
                transition={0}
              />
              <Text style={[styles.brandTitle, styles.homeBrandTitle]} numberOfLines={1}>
                {appName}
              </Text>
            </View>
            <Text style={styles.brandSubtitle}>{t.appSubtitle}</Text>
          </View>

          <Pressable onPress={handleShareApp} style={styles.headerIconBtn} testID="btn-share-app">
            <Ionicons name="share-social-outline" size={26} color={C.foreground} />
          </Pressable>
        </View>

        {/* ── Country and language selectors ── */}
        <View style={[styles.selectorsRow, isRTL && styles.rowReverse]}>
          <Pressable
            onPress={() => setCountryModalOpen(true)}
            style={styles.selectorPill}
            testID="btn-select-country"
          >
            <Feather name="globe" size={13} color={C.primary} />
            <Text style={styles.selectorPillText}>{country}</Text>
            <Feather name="chevron-down" size={13} color={C.mutedForeground} />
          </Pressable>

          <Pressable
            onPress={() => updateLanguage(language === "ar" ? "en" : "ar")}
            style={styles.selectorPill}
            testID="btn-toggle-language"
          >
            <Text style={styles.selectorPillText}>
              {language === "ar" ? "العربية" : "English"}
            </Text>
          </Pressable>

          {isOffline ? (
            <View style={styles.offlineChip}>
              <Feather name="wifi-off" size={12} color={C.secondaryForeground} />
              <Text style={styles.offlineChipText}>Offline</Text>
            </View>
          ) : null}
        </View>

        {/* ── Product-link card stays fixed while offers scroll ── */}
        <LinearGradient
          colors={[H.surface, H.surfaceSoft, H.surfaceTinted]}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }}
          style={styles.heroCard}
        >
          <View style={[styles.urlInputWrap, isRTL && styles.rowReverse]}>
            <Feather name="link-2" size={18} color={C.mutedForeground} />
            <TextInput
              style={[styles.urlInput, isRTL && styles.textRight]}
              placeholder={t.pastePlaceholder}
              placeholderTextColor={C.mutedForeground}
              value={urlInput}
              onChangeText={setUrlInput}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              underlineColorAndroid="transparent"
              returnKeyType="go"
              testID="input-aliexpress-url"
            />
            {urlInput.length > 0 ? (
              <Pressable
                onPress={() => setUrlInput("")}
                hitSlop={8}
                testID="btn-clear-aliexpress-url"
                accessibilityRole="button"
                accessibilityLabel={language === "ar" ? "مسح الرابط" : "Clear link"}
              >
                <Feather name="x-circle" size={16} color={C.mutedForeground} />
              </Pressable>
            ) : null}
          </View>

          <View style={[styles.heroActionsRow, isRTL && styles.rowReverse]}>
            <Pressable
              onPress={handleGetOffers}
              disabled={loadingProduct || savingLink}
              style={{ flex: 1.5 }}
              testID="btn-get-offers"
            >
              <LinearGradient
                colors={[C.primaryLight, C.primaryDark]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0 }}
                style={styles.heroPrimaryBtn}
              >
                {loadingProduct ? (
                  <ActivityIndicator color="#FFFFFF" size="small" />
                ) : (
                  <>
                    <Feather name="search" size={16} color="#FFFFFF" />
                    <Text style={styles.heroPrimaryBtnText}>{t.getOffers}</Text>
                  </>
                )}
              </LinearGradient>
            </Pressable>

            <Pressable
              onPress={handleSaveLink}
              disabled={loadingProduct || savingLink}
              style={[styles.heroSecondaryBtn, { flex: 1 }]}
              testID="btn-save-link"
            >
              {savingLink ? (
                <ActivityIndicator color={C.foreground} size="small" />
              ) : (
                <>
                  <Feather name="bookmark" size={15} color={C.foreground} />
                  <Text style={styles.heroSecondaryBtnText}>{t.saveLink}</Text>
                </>
              )}
            </Pressable>
          </View>
        </LinearGradient>
      </View>

      <ScrollView
        style={{ flex: 1 }}
        contentContainerStyle={[styles.homeScroll, { paddingBottom: bottomPad + 86 }]}
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
      >
        {/* ── Top Offers Section (Matches Screenshot 4) ── */}
        <View style={styles.sectionHeaderRow}>
          <View style={styles.sectionRule} />
          <View
            style={styles.sectionDotCluster}
            pointerEvents="none"
            accessible={false}
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
          >
            {Array.from({ length: 8 }, (_, index) => (
              <View
                key={`left-dot-${index}`}
                style={[styles.sectionDot, { opacity: 0.34 + (index % 4) * 0.14 }]}
              />
            ))}
          </View>
          <LinearGradient
            colors={[C.primaryLight, C.primaryDark]}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 0 }}
            style={[styles.sectionHeaderTitle, isRTL && styles.rowReverse]}
          >
            <Text style={styles.sectionHeaderText}>{t.topOffers}</Text>
          </LinearGradient>
          <View
            style={styles.sectionDotCluster}
            pointerEvents="none"
            accessible={false}
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
          >
            {Array.from({ length: 8 }, (_, index) => (
              <View
                key={`right-dot-${index}`}
                style={[styles.sectionDot, { opacity: 0.34 + (index % 4) * 0.14 }]}
              />
            ))}
          </View>
          <View style={styles.sectionRule} />
        </View>

        {offers.length === 0 ? (
          <View style={styles.emptyOffersCard}>
            <Feather name="tag" size={28} color={C.mutedForeground} />
            <Text style={styles.emptyOffersText}>{t.noOffers}</Text>
          </View>
        ) : (
          offers.map((card) => {
            const details = offerDetailsCache[getCardCacheKey(card)]?.payload;
            const badge = computeDiscountBadge(card, details);
            const imageUrl = details?.image_url || card.image_url;
            const saved = isFavorite(`offer_${card.id}`);
            return (
              <Pressable
                key={card.id}
                onPress={() => handleOpenOffer(card)}
                style={styles.offerCard}
                testID={`card-offer-${card.id}`}
              >
                <View style={styles.offerCardInner}>
                  <View style={styles.offerImageBox}>
                    {imageUrl ? (
                      <Image
                        source={{ uri: imageUrl }}
                        style={styles.offerImage}
                        contentFit="cover"
                        cachePolicy="memory-disk"
                      />
                    ) : (
                      <View style={styles.offerImagePlaceholder}>
                        <Feather name="shopping-bag" size={26} color={C.primary} />
                      </View>
                    )}
                    <View style={styles.discountBadgeTop}>
                      <Text style={styles.discountBadgeTopText}>{badge}</Text>
                    </View>
                  </View>

                  <View style={styles.offerInfoCol}>
                    <View style={[styles.offerTitleRow, isRTL && styles.rowReverse]}>
                      <Text
                        style={[styles.offerTitle, getContentTextStyle(card.title)]}
                        numberOfLines={2}
                      >
                        {card.title}
                      </Text>
                      <Pressable
                        onPress={(event) => {
                          event.stopPropagation();
                          void handleToggleOfferFavorite(card);
                        }}
                        hitSlop={8}
                        accessibilityRole="button"
                        accessibilityLabel={
                          saved ? t.removedFromFavorites : t.savedToFavorites
                        }
                        testID={`btn-toggle-favorite-offer-${card.id}`}
                      >
                        <Ionicons
                          name={saved ? "heart" : "heart-outline"}
                          size={19}
                          color={saved ? C.badgeRed : C.mutedForeground}
                        />
                      </Pressable>
                    </View>

                    {card.observation ? (
                      <Text
                        style={[styles.offerMetaText, getContentTextStyle(card.observation)]}
                        numberOfLines={1}
                      >
                        {card.observation}
                      </Text>
                    ) : null}

                    <View style={[styles.offerPriceRow, isRTL && styles.rowReverse]}>
                      <View style={[styles.priceGroup, isRTL && styles.rowReverse]}>
                        <Text style={styles.offerFinalPrice}>{card.final_price}</Text>
                        {card.current_price && card.current_price !== card.final_price ? (
                          <Text style={styles.offerOldPrice}>{card.current_price}</Text>
                        ) : null}
                      </View>
                      <View style={styles.discountChipSoft}>
                        <Text style={styles.discountChipSoftText}>{badge}</Text>
                      </View>
                    </View>
                  </View>
                </View>
              </Pressable>
            );
          })
        )}
      </ScrollView>

      {/* ── Bottom Floating Social Links Bar (Matches Screenshot 4) ── */}
      <View style={[styles.socialBarWrap, { bottom: bottomPad }]}>
        <View style={styles.socialBarPill}>
          <Pressable
            onPress={() => openExternal(socialLinks?.telegram_link)}
            style={styles.socialCircle}
            testID="btn-social-telegram"
          >
            <FontAwesome5 name="telegram-plane" size={20} color={C.primary} />
          </Pressable>
          <Pressable
            onPress={() => openExternal(socialLinks?.facebook_link)}
            style={styles.socialCircle}
            testID="btn-social-facebook"
          >
            <FontAwesome5 name="facebook-f" size={20} color={C.primary} />
          </Pressable>
          <Pressable
            onPress={() => openExternal(socialLinks?.instagram_link)}
            style={styles.socialCircle}
            testID="btn-social-instagram"
          >
            <FontAwesome5 name="instagram" size={20} color={C.primary} />
          </Pressable>
          <Pressable
            onPress={() => openExternal(socialLinks?.bot_link)}
            style={styles.socialCircle}
            testID="btn-social-bot"
          >
            <FontAwesome5 name="robot" size={18} color={C.primary} />
          </Pressable>
        </View>
      </View>

      {/* ── Country Picker Modal ── */}
      <Modal
        visible={countryModalOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setCountryModalOpen(false)}
      >
        <Pressable style={styles.modalBackdrop} onPress={() => setCountryModalOpen(false)}>
          <View style={styles.modalCard}>
            <Text style={[styles.modalTitle, isRTL && styles.textRight]}>{t.selectCountry}</Text>
            {SUPPORTED_COUNTRIES.map((c) => {
              const active = country === c.code;
              return (
                <Pressable
                  key={c.code}
                  onPress={() => {
                    setCountryModalOpen(false);
                    updateCountry(c.code);
                  }}
                  style={[
                    styles.modalRow,
                    isRTL && styles.rowReverse,
                    active && styles.modalRowActive,
                  ]}
                  testID={`btn-pick-country-${c.code}`}
                >
                  <Text style={[styles.modalRowText, active && { color: C.primary, fontWeight: "700" }]}>
                    {language === "ar" ? `${c.nameAr} (${c.code})` : `${c.nameEn} (${c.code})`}
                  </Text>
                  {active ? <Feather name="check" size={18} color={C.primary} /> : null}
                </Pressable>
              );
            })}
          </View>
        </Pressable>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.background },
  homeScreen: { backgroundColor: H.background, overflow: "hidden" },
  homeWallpaper: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
  },
  fixedTopPanel: {
    backgroundColor: H.background,
    borderBottomLeftRadius: 24,
    borderBottomRightRadius: 24,
    paddingBottom: 4,
    zIndex: 1,
    shadowColor: H.shadow,
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 3,
  },
  centerScreen: { flex: 1, alignItems: "center", justifyContent: "center" },
  textRight: { textAlign: "right" },
  rowReverse: { flexDirection: "row-reverse" },
  toastBanner: {
    position: "absolute",
    left: 20,
    right: 20,
    zIndex: 50,
    backgroundColor: "#1A1A1A",
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 14,
    alignItems: "center",
  },
  toastText: { color: "#FFFFFF", fontSize: 13, fontWeight: "600" },

  // Onboarding
  onboardScroll: { padding: 20, paddingBottom: 40 },
  onboardLogoWrap: { alignItems: "center", marginBottom: 24, marginTop: 12 },
  logoBag: {
    width: 64,
    height: 64,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 12,
  },
  onboardSubtitle: {
    fontSize: 14,
    color: C.mutedForeground,
    textAlign: "center",
    marginTop: 6,
    lineHeight: 20,
  },
  card: {
    backgroundColor: C.card,
    borderRadius: 20,
    padding: 20,
    shadowColor: "#000",
    shadowOpacity: 0.05,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 3 },
    elevation: 2,
  },
  fieldLabel: { fontSize: 14, fontWeight: "700", color: C.foreground, marginBottom: 8 },
  textInput: {
    backgroundColor: C.muted,
    borderRadius: 14,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: C.foreground,
  },
  chipRow: { flexDirection: "row", gap: 10 },
  optionChip: {
    flex: 1,
    paddingVertical: 11,
    borderRadius: 14,
    backgroundColor: C.muted,
    alignItems: "center",
  },
  optionChipActive: { backgroundColor: C.primary },
  optionChipText: { fontSize: 14, fontWeight: "600", color: C.foreground },
  optionChipTextActive: { color: "#FFFFFF" },
  countryGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  countryTile: {
    width: "31%",
    paddingVertical: 10,
    paddingHorizontal: 6,
    borderRadius: 14,
    backgroundColor: C.muted,
    alignItems: "center",
  },
  countryCode: { fontSize: 14, fontWeight: "700", color: C.foreground },
  countryName: { fontSize: 11, color: C.mutedForeground, marginTop: 2 },
  primaryPillBtn: {
    height: 50,
    borderRadius: 25,
    alignItems: "center",
    justifyContent: "center",
  },
  primaryPillBtnText: { color: "#FFFFFF", fontSize: 16, fontWeight: "700" },

  // Header
  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 16,
    paddingVertical: 7,
  },
  headerIconBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: "transparent",
    alignItems: "center",
    justifyContent: "center",
  },
  favCountDot: {
    position: "absolute",
    top: 2,
    right: 2,
    minWidth: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: C.badgeRed,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 3,
  },
  favCountText: { color: "#FFFFFF", fontSize: 10, fontWeight: "700" },
  brandCenter: { alignItems: "center", flex: 1, paddingHorizontal: 8 },
  brandTitleRow: { flexDirection: "row", alignItems: "center", gap: 6 },
  homeBrandIcon: {
    width: 30,
    height: 30,
    borderRadius: 7,
  },
  brandTitle: { fontSize: 20, fontWeight: "800", color: C.primary },
  homeBrandTitle: { color: H.text },
  brandSubtitle: { fontSize: 11, color: H.mutedText, marginTop: 1 },

  // Selectors
  selectorsRow: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 18,
    paddingBottom: 9,
    paddingTop: 1,
    gap: 8,
    flexWrap: "wrap",
  },
  selectorPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    backgroundColor: H.selectorSurface,
    paddingHorizontal: 13,
    paddingVertical: 8,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: H.border,
    shadowColor: H.shadow,
    shadowOpacity: 0.05,
    shadowRadius: 7,
    shadowOffset: { width: 0, height: 2 },
    elevation: 1,
  },
  selectorPillText: { fontSize: 12, fontWeight: "700", color: "#50392D" },
  offlineChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: C.secondary,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 14,
  },
  offlineChipText: { fontSize: 11, fontWeight: "700", color: C.secondaryForeground },

  // Hero Card
  homeScroll: { paddingHorizontal: 16, paddingTop: 3 },
  heroCard: {
    borderRadius: 25,
    padding: 13,
    marginHorizontal: 16,
    marginBottom: 12,
    backgroundColor: H.surface,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.78)",
    shadowColor: H.shadow,
    shadowOpacity: 0.09,
    shadowRadius: 14,
    shadowOffset: { width: 0, height: 5 },
    elevation: 4,
  },
  urlInputWrap: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: H.inputSurface,
    borderRadius: 17,
    paddingHorizontal: 14,
    height: 48,
    gap: 8,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: H.inputBorder,
  },
  urlInput: {
    flex: 1,
    minWidth: 0,
    borderWidth: 0,
    borderColor: "transparent",
    outlineWidth: 0,
    outlineColor: "transparent",
    paddingHorizontal: 0,
    paddingVertical: 0,
    backgroundColor: "transparent",
    fontSize: 15,
    color: C.foreground,
  },
  heroActionsRow: { flexDirection: "row", gap: 9 },
  heroPrimaryBtn: {
    height: 48,
    borderRadius: 24,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  heroPrimaryBtnText: { color: "#FFFFFF", fontSize: 15, fontWeight: "700" },
  heroSecondaryBtn: {
    height: 48,
    borderRadius: 24,
    backgroundColor: H.surfaceSoft,
    borderWidth: 1,
    borderColor: H.border,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
  },
  heroSecondaryBtnText: { color: C.foreground, fontSize: 14, fontWeight: "700" },

  // Offers list
  sectionHeaderRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 10,
    marginTop: 1,
    gap: 5,
  },
  sectionHeaderTitle: {
    minHeight: 38,
    maxWidth: "75%",
    paddingHorizontal: 17,
    paddingVertical: 7,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
  },
  sectionHeaderText: {
    fontSize: 18,
    fontWeight: "800",
    color: "#FFFFFF",
    textAlign: "center",
  },
  sectionRule: {
    flex: 1,
    height: 1,
    backgroundColor: "rgba(242,104,34,0.48)",
  },
  sectionDotCluster: {
    width: 16,
    height: 18,
    flexDirection: "row",
    flexWrap: "wrap",
    alignContent: "center",
    justifyContent: "center",
    gap: 3,
  },
  sectionDot: {
    width: 3,
    height: 3,
    borderRadius: 2,
    backgroundColor: C.primary,
  },
  emptyOffersCard: {
    backgroundColor: H.surfaceSoft,
    borderRadius: 22,
    padding: 28,
    alignItems: "center",
    gap: 8,
  },
  emptyOffersText: { fontSize: 14, color: C.mutedForeground, textAlign: "center" },
  offerCard: {
    backgroundColor: "rgba(255,255,255,0.91)",
    borderRadius: 23,
    padding: 10,
    marginBottom: 9,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.92)",
    shadowColor: H.shadow,
    shadowOpacity: 0.08,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 3,
  },
  offerCardInner: { flexDirection: "row", gap: 10, alignItems: "center" },
  offerImageBox: {
    width: 82,
    height: 82,
    borderRadius: 15,
    overflow: "hidden",
    backgroundColor: H.inputSurface,
    position: "relative",
  },
  offerImage: { width: "100%", height: "100%" },
  offerImagePlaceholder: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: C.secondary,
  },
  discountBadgeTop: {
    position: "absolute",
    top: 5,
    left: 5,
    backgroundColor: C.primary,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 10,
  },
  discountBadgeTopText: { color: "#FFFFFF", fontSize: 11, fontWeight: "800" },
  offerInfoCol: { flex: 1, justifyContent: "space-between", gap: 6, minWidth: 0 },
  offerTitleRow: { flexDirection: "row", alignItems: "flex-start", gap: 6 },
  offerTitle: { flex: 1, fontSize: 14, fontWeight: "700", color: H.text, lineHeight: 19 },
  offerMetaText: { fontSize: 12, color: H.mutedText },
  offerPriceRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginTop: 2,
  },
  priceGroup: { flexDirection: "row", alignItems: "baseline", gap: 6 },
  offerFinalPrice: { fontSize: 16, fontWeight: "800", color: H.accentText },
  offerOldPrice: {
    fontSize: 12,
    color: C.mutedForeground,
    textDecorationLine: "line-through",
  },
  discountChipSoft: {
    backgroundColor: H.accentSurface,
    paddingHorizontal: 9,
    paddingVertical: 5,
    borderRadius: 13,
  },
  discountChipSoftText: { color: H.accentMuted, fontSize: 11, fontWeight: "700" },

  // Social floating bar
  socialBarWrap: {
    position: "absolute",
    left: "15%",
    right: "15%",
    alignItems: "center",
  },
  socialBarPill: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-around",
    width: "100%",
    backgroundColor: "rgba(255,249,246,0.94)",
    borderRadius: 32,
    paddingVertical: 9,
    paddingHorizontal: 11,
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.9)",
    shadowColor: H.shadow,
    shadowOpacity: 0.14,
    shadowRadius: 17,
    shadowOffset: { width: 0, height: 5 },
    elevation: 6,
  },
  socialCircle: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: "rgba(255,106,0,0.10)",
    alignItems: "center",
    justifyContent: "center",
  },

  // Country modal
  modalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.45)",
    justifyContent: "center",
    padding: 24,
  },
  modalCard: {
    backgroundColor: C.card,
    borderRadius: 20,
    padding: 18,
  },
  modalTitle: { fontSize: 17, fontWeight: "800", color: C.foreground, marginBottom: 12 },
  modalRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 12,
    paddingHorizontal: 10,
    borderRadius: 12,
  },
  modalRowActive: { backgroundColor: C.secondary },
  modalRowText: { fontSize: 15, color: C.foreground },
});
