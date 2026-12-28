import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import * as Clipboard from "expo-clipboard";
import * as Haptics from "expo-haptics";
import { Feather, Ionicons } from "@expo/vector-icons";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import colors from "@/constants/colors";
import { PromoCouponSection } from "@/components/PromoCouponSection";
import { useApp } from "@/contexts/AppContext";
import { fetchOfferDetailsById, type OfferDetailsPayload } from "@/lib/api";
import { getContentTextStyle } from "@/lib/textDirection";
import { getTopContentPadding } from "@/lib/layoutInsets";
import { downloadImageToGallery } from "@/lib/imageDownload";
import {
  createOfferDetailsCacheKey,
  loadCachedOfferDetails,
  removeCachedOfferDetails,
  saveCachedOfferDetails,
} from "@/lib/storage";

const C = colors.light;

export default function OfferDetailsScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { offerId } = useLocalSearchParams<{ offerId?: string }>();
  const {
    activeOfferSnapshot,
    activeOfferSnapshotCountsOnOpen,
    modirateurId,
    androidId,
    profile,
    country,
    language,
    isRTL,
    t,
    addFavorite,
    removeFavorite,
    isFavorite,
  } = useApp();

  const [details, setDetails] = useState<OfferDetailsPayload | null>(activeOfferSnapshot);
  const [loading, setLoading] = useState(!activeOfferSnapshot);
  const [unavailable, setUnavailable] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [isDownloadingImage, setIsDownloadingImage] = useState(false);

  const showToast = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? null : prev)), 2200);
  };

  useEffect(() => {
    const numericId = Number(offerId);
    if (!Number.isFinite(numericId)) {
      setUnavailable(true);
      setLoading(false);
      return;
    }

    const matchingSnapshot =
      activeOfferSnapshot?.id === numericId ? activeOfferSnapshot : null;
    // Saved offer snapshots stay local; home preloads display immediately and are revalidated.
    if (matchingSnapshot && !activeOfferSnapshotCountsOnOpen) {
      setDetails(matchingSnapshot);
      setLoading(false);
      setUnavailable(false);
      return;
    }

    let cancelled = false;
    (async () => {
      setUnavailable(false);
      let cachedDetails: OfferDetailsPayload | null = matchingSnapshot;
      if (matchingSnapshot) {
        setDetails(matchingSnapshot);
        setLoading(false);
      } else {
        setLoading(true);
      }
      const cacheKey = createOfferDetailsCacheKey({
        offerId: numericId,
        modirateurId,
        country,
        language,
      });

      if (!cachedDetails) {
        try {
          const cache = await loadCachedOfferDetails();
          cachedDetails = cache[cacheKey]?.payload ?? null;
          if (!cancelled && cachedDetails) {
            setDetails(cachedDetails);
            setLoading(false);
          }
        } catch {}
      }

      if (cancelled) return;
      try {
        const res = await fetchOfferDetailsById({
          offerId: numericId,
          modirateur_id: modirateurId,
          android_id: androidId,
          country,
          language,
          user_name: profile?.userName ?? "",
          countRequest: true,
        });
        if (!cancelled) {
          setDetails(res);
          setUnavailable(false);
          await saveCachedOfferDetails(cacheKey, res).catch(() => {});
        }
      } catch (err) {
        if (!cancelled) {
          const status = (err as { status?: number }).status;
          if (status === 404) {
            setUnavailable(true);
            setDetails(null);
            void removeCachedOfferDetails(cacheKey).catch(() => {});
          } else if (!cachedDetails) {
            setDetails(null);
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [
    offerId,
    activeOfferSnapshot,
    activeOfferSnapshotCountsOnOpen,
    modirateurId,
    androidId,
    country,
    language,
    profile?.userName,
  ]);

  const topPad = getTopContentPadding(insets.top);
  const bottomPad = Platform.OS === "web" ? 34 : Math.max(insets.bottom, 18);

  const handleCopyText = async (text: string) => {
    if (!text) return;
    await Clipboard.setStringAsync(text);
    if (Platform.OS !== "web") {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
    }
    showToast(t.copied);
  };

  const handleShareOffer = async () => {
    if (!details) return;
    const text = language === "ar" ? details.share_text_ar : details.share_text_en;
    try {
      await Share.share({ message: text || details.share_text });
    } catch {}
  };

  const handleOpenExternal = (url?: string | null) => {
    if (url && url !== "N/A") {
      Linking.openURL(url).catch(() => {});
    }
  };

  const handleDownloadImage = async (url?: string | null) => {
    if (!url || url === "N/A" || isDownloadingImage) return;
    if (Platform.OS === "web") {
      handleOpenExternal(url);
      showToast(t.imageOpened);
      return;
    }

    setIsDownloadingImage(true);
    try {
      await downloadImageToGallery(url, `offer_${details?.id ?? "image"}`);
      showToast(t.imageSaved);
    } catch {
      showToast(t.imageSaveFailed);
    } finally {
      setIsDownloadingImage(false);
    }
  };

  const savedId = details ? `offer_${details.id}` : "";
  const saved = savedId ? isFavorite(savedId) : false;

  const handleToggleFavorite = async () => {
    if (!details) return;
    if (Platform.OS !== "web") {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    }
    if (saved) {
      await removeFavorite(savedId);
      showToast(t.removedFromFavorites);
    } else {
      await addFavorite({
        savedId,
        type: "offer",
        title: details.title,
        imageUrl: details.image_url,
        price: details.current_price,
        finalPrice: details.final_price,
        savedAt: new Date().toISOString(),
        offerSnapshot: details,
      });
      showToast(t.savedToFavorites);
    }
  };

  const shareText = details
    ? language === "ar"
      ? details.share_text_ar
      : details.share_text_en
    : "";

  return (
    <View style={[styles.screen, { paddingTop: topPad }]}>
      {toastMsg ? (
        <View style={[styles.toastBanner, { top: topPad + 8 }]}>
          <Text style={styles.toastText}>{toastMsg}</Text>
        </View>
      ) : null}

      {/* ── Top Bar (Matches Screenshot 1) ── */}
      <View style={styles.headerRow}>
        <Pressable onPress={() => router.back()} style={styles.circleBtn} testID="btn-back">
          <Feather name="arrow-left" size={20} color={C.foreground} />
        </Pressable>
        <Text style={styles.headerTitle}>{t.offerDetails}</Text>
        <Pressable
          onPress={handleToggleFavorite}
          style={styles.circleBtn}
          disabled={!details}
          testID="btn-toggle-favorite"
        >
          <Ionicons
            name={saved ? "heart" : "heart-outline"}
            size={22}
            color={saved ? C.badgeRed : C.foreground}
          />
        </Pressable>
      </View>

      {loading ? (
        <View style={styles.centerBox}>
          <ActivityIndicator size="large" color={C.primary} />
          <Text style={styles.loadingText}>{t.loading}</Text>
        </View>
      ) : unavailable || !details ? (
        <View style={styles.centerBox}>
          <Feather name="alert-circle" size={40} color={C.mutedForeground} />
          <Text style={styles.unavailableText}>{t.unavailableOffer}</Text>
        </View>
      ) : (
        <>
          <ScrollView
            contentContainerStyle={[styles.scrollContent, { paddingBottom: bottomPad + 92 }]}
            showsVerticalScrollIndicator={false}
          >
            {/* ── Image Card with Download Action ── */}
            <View style={styles.imageCard}>
              {details.image_url ? (
                <Image
                  source={{ uri: details.image_url }}
                  style={styles.productImage}
                  contentFit="cover"
                />
              ) : (
                <View style={styles.imagePlaceholder}>
                  <Feather name="shopping-bag" size={44} color={C.primary} />
                </View>
              )}
              {details.image_url ? (
                <Pressable
                  onPress={() => handleDownloadImage(details.image_url)}
                  disabled={isDownloadingImage}
                  style={styles.downloadBadgeBtn}
                  testID="btn-download-image"
                >
                  {isDownloadingImage ? (
                    <ActivityIndicator size="small" color={C.primary} />
                  ) : (
                    <Feather name="download" size={18} color={C.primary} />
                  )}
                </Pressable>
              ) : null}
            </View>

            {/* ── Title ── */}
            <Text style={[styles.productTitle, getContentTextStyle(details.title)]}>
              {details.title}
            </Text>

            {/* ── Pricing + Seller Coupon + Green AliExpress Promo Codes Card (Matches Screenshot 1) ── */}
            <View style={styles.infoCard}>
              <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
                <Text style={styles.priceLabel}>{t.currentPrice}</Text>
                <Text style={styles.priceOrangeVal}>{details.current_price}</Text>
              </View>
              <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
                <Text style={styles.priceLabel}>{t.finalPrice}</Text>
                <Text style={styles.priceOrangeVal}>{details.final_price}</Text>
              </View>

              {details.seller_coupon ? (
                <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
                  <Text style={styles.priceLabel}>{t.sellerCoupon}</Text>
                  <Text style={styles.sellerCouponVal}>{details.seller_coupon}</Text>
                </View>
              ) : null}

              {details.observation ? (
                <View style={[styles.observationRow, isRTL && styles.rowReverse]}>
                  <Feather name="file-text" size={14} color={C.mutedForeground} />
                  <Text style={styles.observationLabel}>{t.observation}:</Text>
                  <Text
                    style={[
                      styles.observationText,
                      getContentTextStyle(details.observation),
                    ]}
                  >
                    {details.observation}
                  </Text>
                </View>
              ) : null}

              <PromoCouponSection
                label={t.aliexpressCoupons}
                couponValue={details.coupon_value}
                promoCodes={details.promo_codes}
                isRTL={isRTL}
                onCopy={handleCopyText}
              />
            </View>

            {/* ── Store & Metrics Card (Matches Screenshot 1) ── */}
            <View style={styles.infoCard}>
              <View style={[styles.metricsGrid, isRTL && styles.rowReverse]}>
                <View style={styles.metricCol}>
                  <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                    <Feather name="tag" size={14} color={C.badgeRed} />
                    <Text style={styles.metricText}>
                      {t.discountRate} {details.discount}
                    </Text>
                  </View>
                  <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                    <Ionicons name="star" size={14} color={C.star} />
                    <Text style={styles.metricText}>
                      {details.evaluate_rate} {t.storeRating}
                    </Text>
                  </View>
                </View>

                <View style={styles.metricDivider} />

                <View style={styles.metricCol}>
                  <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                    <Feather name="shopping-bag" size={14} color={C.mutedForeground} />
                    <Text
                      style={[styles.metricText, getContentTextStyle(details.store_name)]}
                      numberOfLines={1}
                    >
                      {details.store_name}
                    </Text>
                  </View>
                  <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                    <Feather name="trending-up" size={14} color={C.primary} />
                    <Text style={styles.metricText}>
                      {details.orders} {t.sales}
                    </Text>
                  </View>
                </View>
              </View>

              <View style={[styles.categoryFooter, isRTL && styles.rowReverse]}>
                <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                  <Feather name="list" size={14} color={C.mutedForeground} />
                  <Text
                    style={[styles.categoryText, getContentTextStyle(details.category_name)]}
                  >
                    {details.category_name}
                  </Text>
                </View>
                {details.affiliate_store_url && details.affiliate_store_url !== "N/A" ? (
                  <Pressable
                    onPress={() => handleOpenExternal(details.affiliate_store_url)}
                    style={styles.visitLinkBtn}
                  >
                    <Text style={styles.visitLinkText}>{t.visit}</Text>
                    <Feather name="external-link" size={13} color={C.primary} />
                  </Pressable>
                ) : null}
              </View>
            </View>
          </ScrollView>

          {/* ── Bottom Action Row: Buy Now + Share + Copy (Matches Screenshot 1) ── */}
          <View style={[styles.bottomActionBar, { paddingBottom: bottomPad }]}>
            <Pressable
              onPress={() => handleOpenExternal(details.buy_now_url)}
              style={{ flex: 1 }}
              testID="btn-buy-now"
            >
              <LinearGradient
                colors={[C.primaryLight, C.primaryDark]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0 }}
                style={styles.buyNowBtn}
              >
                <Feather name="shopping-cart" size={18} color="#FFFFFF" />
                <Text style={styles.buyNowText}>{t.buyNow}</Text>
              </LinearGradient>
            </Pressable>

            <Pressable
              onPress={handleShareOffer}
              style={styles.actionCircleBtn}
              testID="btn-share-offer"
            >
              <Ionicons name="share-social-outline" size={20} color={C.primary} />
            </Pressable>

            <Pressable
              onPress={() => handleCopyText(shareText)}
              style={styles.actionCircleBtn}
              testID="btn-copy-offer-text"
            >
              <Feather name="copy" size={19} color={C.primary} />
            </Pressable>
          </View>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.background },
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
  centerBox: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24, gap: 12 },
  loadingText: { fontSize: 14, color: C.mutedForeground },
  unavailableText: { fontSize: 16, fontWeight: "700", color: C.foreground, textAlign: "center" },

  headerRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  headerTitle: { fontSize: 18, fontWeight: "800", color: C.foreground },
  circleBtn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: C.card,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000",
    shadowOpacity: 0.06,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },

  scrollContent: { paddingHorizontal: 16, paddingTop: 4 },
  imageCard: {
    width: "100%",
    aspectRatio: 1.08,
    borderRadius: 22,
    overflow: "hidden",
    backgroundColor: C.card,
    marginBottom: 14,
    position: "relative",
  },
  productImage: { width: "100%", height: "100%" },
  imagePlaceholder: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: C.secondary,
  },
  downloadBadgeBtn: {
    position: "absolute",
    top: 12,
    right: 12,
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: "rgba(255,255,255,0.92)",
    alignItems: "center",
    justifyContent: "center",
  },
  productTitle: {
    fontSize: 16,
    fontWeight: "800",
    color: C.foreground,
    lineHeight: 22,
    marginBottom: 12,
  },
  infoCard: {
    backgroundColor: C.card,
    borderRadius: 18,
    padding: 16,
    marginBottom: 12,
    shadowColor: "#000",
    shadowOpacity: 0.05,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },
  priceLine: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 5,
  },
  priceLabel: { fontSize: 15, fontWeight: "700", color: C.foreground },
  priceOrangeVal: { fontSize: 18, fontWeight: "800", color: C.primary },
  sellerCouponVal: { fontSize: 16, fontWeight: "800", color: C.foreground },
  observationRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginTop: 6,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: C.border,
    flexWrap: "wrap",
  },
  observationLabel: { fontSize: 13, fontWeight: "700", color: C.primary },
  observationText: { fontSize: 13, color: C.mutedForeground, flexShrink: 1 },
  metricsGrid: { flexDirection: "row", alignItems: "center" },
  metricCol: { flex: 1, gap: 8 },
  metricDivider: { width: 1, height: 42, backgroundColor: C.border, marginHorizontal: 10 },
  metricLine: { flexDirection: "row", alignItems: "center", gap: 6 },
  metricText: { fontSize: 12, fontWeight: "600", color: C.foreground, flexShrink: 1 },
  categoryFooter: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderTopWidth: 1,
    borderTopColor: C.border,
    marginTop: 12,
    paddingTop: 10,
  },
  categoryText: { fontSize: 13, fontWeight: "600", color: C.foreground },
  visitLinkBtn: { flexDirection: "row", alignItems: "center", gap: 4 },
  visitLinkText: { fontSize: 13, fontWeight: "700", color: C.primary },

  bottomActionBar: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingHorizontal: 16,
    paddingTop: 12,
    backgroundColor: C.background,
    borderTopWidth: 1,
    borderTopColor: C.border,
  },
  buyNowBtn: {
    height: 52,
    borderRadius: 26,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    shadowColor: "#FF6B00",
    shadowOpacity: 0.28,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 4 },
    elevation: 4,
  },
  buyNowText: { color: "#FFFFFF", fontSize: 17, fontWeight: "800" },
  actionCircleBtn: {
    width: 50,
    height: 50,
    borderRadius: 25,
    backgroundColor: C.card,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000",
    shadowOpacity: 0.08,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 3,
  },
});
