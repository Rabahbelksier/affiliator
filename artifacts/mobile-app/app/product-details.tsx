import React, { useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import * as Clipboard from "expo-clipboard";
import * as Haptics from "expo-haptics";
import { Feather, Ionicons } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import colors from "@/constants/colors";
import { PromoCouponSection } from "@/components/PromoCouponSection";
import { useApp } from "@/contexts/AppContext";
import { getContentTextStyle } from "@/lib/textDirection";
import { getTopContentPadding } from "@/lib/layoutInsets";
import { downloadImageToGallery } from "@/lib/imageDownload";

const C = colors.light;

export default function ProductDetailsScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const {
    activeProduct,
    language,
    isRTL,
    t,
    addFavorite,
    removeFavorite,
    isFavorite,
  } = useApp();

  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [isDownloadingImage, setIsDownloadingImage] = useState(false);
  const showToast = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? null : prev)), 2000);
  };

  const topPad = getTopContentPadding(insets.top);
  const bottomPad = Platform.OS === "web" ? 34 : Math.max(insets.bottom, 20);

  if (!activeProduct) {
    return (
      <View style={[styles.emptyWrap, { paddingTop: topPad }]}>
        <Text style={styles.emptyText}>{t.linkFetchError}</Text>
        <Pressable onPress={() => router.back()} style={styles.backFallbackBtn}>
          <Text style={styles.backFallbackText}>Back</Text>
        </Pressable>
      </View>
    );
  }

  const savedId = `product_${activeProduct.product_id}`;
  const saved = isFavorite(savedId);

  const handleToggleFavorite = async () => {
    if (Platform.OS !== "web") {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    }
    if (saved) {
      await removeFavorite(savedId);
      showToast(t.removedFromFavorites);
    } else {
      await addFavorite({
        savedId,
        type: "product",
        title: activeProduct.title,
        imageUrl: activeProduct.image_url,
        price: activeProduct.price,
        finalPrice: activeProduct.final_price,
        savedAt: new Date().toISOString(),
        productSnapshot: activeProduct,
      });
      showToast(t.savedToFavorites);
    }
  };

  const handleCopyText = async (text: string) => {
    await Clipboard.setStringAsync(text);
    if (Platform.OS !== "web") {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
    }
    showToast(t.copied);
  };

  const handleOpenLink = (url: string) => {
    if (url && url !== "N/A") {
      Linking.openURL(url).catch(() => {});
    }
  };

  const handleDownloadImage = async (url: string) => {
    if (!url || url === "N/A" || isDownloadingImage) return;
    if (Platform.OS === "web") {
      handleOpenLink(url);
      showToast(t.imageOpened);
      return;
    }

    setIsDownloadingImage(true);
    try {
      await downloadImageToGallery(
        url,
        `product_${activeProduct.product_id}`,
      );
      showToast(t.imageSaved);
    } catch {
      showToast(t.imageSaveFailed);
    } finally {
      setIsDownloadingImage(false);
    }
  };

  const storeTarget =
    activeProduct.affiliate_store_url && activeProduct.affiliate_store_url !== "N/A"
      ? activeProduct.affiliate_store_url
      : activeProduct.shop_url;

  return (
    <View style={[styles.screen, { paddingTop: topPad }]}>
      {toastMsg ? (
        <View style={[styles.toastBanner, { top: topPad + 8 }]}>
          <Text style={styles.toastText}>{toastMsg}</Text>
        </View>
      ) : null}

      {/* ── Top Bar (Matches Screenshots 2 & 3) ── */}
      <View style={styles.headerRow}>
        <Pressable onPress={() => router.back()} style={styles.circleBtn} testID="btn-back">
          <Feather name="arrow-left" size={20} color={C.foreground} />
        </Pressable>
        <Text style={styles.headerTitle}>{t.productDetails}</Text>
        <Pressable
          onPress={handleToggleFavorite}
          style={styles.circleBtn}
          testID="btn-toggle-favorite"
        >
          <Ionicons
            name={saved ? "heart" : "heart-outline"}
            size={22}
            color={saved ? C.badgeRed : C.foreground}
          />
        </Pressable>
      </View>

      <ScrollView
        contentContainerStyle={[styles.scrollContent, { paddingBottom: bottomPad + 16 }]}
        showsVerticalScrollIndicator={false}
      >
        {/* ── Product Image Card ── */}
        <View style={styles.imageCard}>
          {activeProduct.image_url ? (
            <Image
              source={{ uri: activeProduct.image_url }}
              style={styles.productImage}
              contentFit="cover"
            />
          ) : (
            <View style={styles.imagePlaceholder}>
              <Feather name="shopping-bag" size={44} color={C.primary} />
            </View>
          )}
          {activeProduct.image_url ? (
            <Pressable
              onPress={() => handleDownloadImage(activeProduct.image_url!)}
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

        {/* ── Product Title ── */}
        <Text style={[styles.productTitle, getContentTextStyle(activeProduct.title)]}>
          {activeProduct.title}
        </Text>

        {/* ── Pricing Card (NO Seller Coupon here — Section 9) ── */}
        <View style={styles.infoCard}>
          <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
            <Text style={styles.priceLabel}>{t.originalPrice}</Text>
            <Text style={styles.priceOriginalVal}>{activeProduct.original_price}</Text>
          </View>
          <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
            <Text style={styles.priceLabel}>{t.currentPrice}</Text>
            <Text style={styles.priceOrangeVal}>{activeProduct.price}</Text>
          </View>
          <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
            <Text style={styles.priceLabel}>{t.shippingFee}</Text>
            <Text style={styles.priceOrangeVal}>
              {activeProduct.shipping_fees || "N/A"}
            </Text>
          </View>
          <View style={[styles.priceLine, isRTL && styles.rowReverse]}>
            <Text style={styles.priceLabel}>{t.finalPrice}</Text>
            <Text style={styles.priceOrangeVal}>{activeProduct.final_price}</Text>
          </View>
          <PromoCouponSection
            label={t.aliexpressCoupons}
            couponValue={activeProduct.coupon_value}
            promoCodes={activeProduct.promo_codes}
            isRTL={isRTL}
            onCopy={handleCopyText}
          />

          {storeTarget && storeTarget !== "N/A" ? (
            <Pressable
              onPress={() => handleOpenLink(storeTarget)}
              style={styles.visitStoreRow}
              testID="btn-visit-store"
            >
              <Text style={styles.visitStoreText}>{t.visitStore}</Text>
              <Feather name="chevron-right" size={16} color={C.primary} />
            </Pressable>
          ) : null}
        </View>

        {/* ── Store & Metrics Card (Matches Screenshots 2 & 3) ── */}
        <View style={styles.infoCard}>
          <View style={[styles.metricsGrid, isRTL && styles.rowReverse]}>
            <View style={styles.metricCol}>
              <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                <Feather name="tag" size={14} color={C.badgeRed} />
                <Text style={styles.metricText}>
                  {t.discountRate} {activeProduct.discount}
                </Text>
              </View>
              <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                <Ionicons name="star" size={14} color={C.star} />
                <Text style={styles.metricText}>
                  {activeProduct.evaluate_rate} {t.storeRating}
                </Text>
              </View>
            </View>

            <View style={styles.metricDivider} />

            <View style={styles.metricCol}>
              <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                <Feather name="shopping-bag" size={14} color={C.mutedForeground} />
                  <Text
                    style={[styles.metricText, getContentTextStyle(activeProduct.store_name)]}
                    numberOfLines={1}
                  >
                    {activeProduct.store_name}
                </Text>
              </View>
              <View style={[styles.metricLine, isRTL && styles.rowReverse]}>
                <Feather name="trending-up" size={14} color={C.primary} />
                <Text style={styles.metricText}>
                  {activeProduct.orders} {t.sales}
                </Text>
              </View>
            </View>
          </View>

          <View style={[styles.categoryFooter, isRTL && styles.rowReverse]}>
            <Feather name="list" size={14} color={C.mutedForeground} />
            <Text style={[styles.categoryText, getContentTextStyle(activeProduct.category_name)]}>
              {activeProduct.category_name}
            </Text>
          </View>
        </View>

        {/* ── 8 Affiliate Offer Buttons with Copy Button Beside Each (Matches Screenshot 2) ── */}
        <View style={styles.offersList}>
          {activeProduct.offers.map((offer, idx) => {
            const label = language === "ar" ? offer.name_ar : offer.name_en;
            return (
              <View key={offer.key || idx} style={styles.offerBtnRow}>
                <Pressable
                  onPress={() => handleOpenLink(offer.link)}
                  style={{ flex: 1 }}
                  testID={`btn-affiliate-offer-${idx}`}
                >
                  <LinearGradient
                    colors={[C.primaryLight, C.primaryDark]}
                    start={{ x: 0, y: 0 }}
                    end={{ x: 1, y: 0 }}
                    style={styles.orangePillBtn}
                  >
                    <Text style={[styles.orangePillBtnText, getContentTextStyle(label)]}>
                      {label}
                    </Text>
                  </LinearGradient>
                </Pressable>

                <Pressable
                  onPress={() => handleCopyText(offer.link)}
                  style={styles.copyCircleBtn}
                  testID={`btn-copy-offer-${idx}`}
                >
                  <Feather name="copy" size={19} color={C.primary} />
                </Pressable>
              </View>
            );
          })}
        </View>
      </ScrollView>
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
  emptyWrap: { flex: 1, alignItems: "center", justifyContent: "center", padding: 24, gap: 14 },
  emptyText: { fontSize: 15, color: C.mutedForeground, textAlign: "center" },
  backFallbackBtn: {
    backgroundColor: C.primary,
    paddingHorizontal: 22,
    paddingVertical: 10,
    borderRadius: 20,
  },
  backFallbackText: { color: "#FFFFFF", fontWeight: "700" },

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
  priceOriginalVal: { fontSize: 16, fontWeight: "800", color: C.foreground },
  priceOrangeVal: { fontSize: 18, fontWeight: "800", color: C.primary },
  visitStoreRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 4,
    borderTopWidth: 1,
    borderTopColor: C.border,
    marginTop: 10,
    paddingTop: 10,
  },
  visitStoreText: { fontSize: 14, fontWeight: "700", color: C.primary },

  metricsGrid: { flexDirection: "row", alignItems: "center" },
  metricCol: { flex: 1, gap: 8 },
  metricDivider: { width: 1, height: 42, backgroundColor: C.border, marginHorizontal: 10 },
  metricLine: { flexDirection: "row", alignItems: "center", gap: 6 },
  metricText: { fontSize: 12, fontWeight: "600", color: C.foreground, flexShrink: 1 },
  categoryFooter: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    borderTopWidth: 1,
    borderTopColor: C.border,
    marginTop: 12,
    paddingTop: 10,
  },
  categoryText: { fontSize: 13, fontWeight: "600", color: C.foreground },

  offersList: { gap: 11, marginTop: 4 },
  offerBtnRow: { flexDirection: "row", alignItems: "center", gap: 10 },
  orangePillBtn: {
    height: 50,
    borderRadius: 25,
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 18,
    shadowColor: "#FF6B00",
    shadowOpacity: 0.22,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
    elevation: 3,
  },
  orangePillBtnText: { color: "#FFFFFF", fontSize: 15, fontWeight: "700" },
  copyCircleBtn: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: C.card,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: "#000",
    shadowOpacity: 0.06,
    shadowRadius: 6,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },
});
