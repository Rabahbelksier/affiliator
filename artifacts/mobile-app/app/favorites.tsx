import React from "react";
import {
  Alert,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { Image } from "expo-image";
import * as Haptics from "expo-haptics";
import { Feather, Ionicons } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import colors from "@/constants/colors";
import { useApp } from "@/contexts/AppContext";
import type { FavoriteSnapshot } from "@/lib/storage";
import { getContentTextStyle } from "@/lib/textDirection";
import { getTopContentPadding } from "@/lib/layoutInsets";

const C = colors.light;

export default function FavoritesScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const {
    favorites,
    isRTL,
    t,
    removeFavorite,
    clearAllFavorites,
    setActiveProduct,
    setActiveOfferSnapshot,
  } = useApp();

  const topPad = getTopContentPadding(insets.top);
  const bottomPad = Platform.OS === "web" ? 34 : Math.max(insets.bottom, 18);

  const handleOpenFavorite = (item: FavoriteSnapshot) => {
    if (item.type === "product" && item.productSnapshot) {
      setActiveProduct(item.productSnapshot);
      router.push("/product-details");
    } else if (item.type === "offer" && item.offerSnapshot) {
      setActiveOfferSnapshot(item.offerSnapshot);
      router.push({
        pathname: "/offer-details",
        params: { offerId: String(item.offerSnapshot.id) },
      });
    }
  };

  const handleDeleteOne = async (savedId: string) => {
    if (Platform.OS !== "web") {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
    }
    await removeFavorite(savedId);
  };

  const handleClearAll = () => {
    if (Platform.OS === "web") {
      clearAllFavorites();
      return;
    }
    Alert.alert(t.clearAll, t.clearAllConfirm, [
      { text: t.cancel, style: "cancel" },
      {
        text: t.delete,
        style: "destructive",
        onPress: () => clearAllFavorites(),
      },
    ]);
  };

  return (
    <View style={[styles.screen, { paddingTop: topPad }]}>
      <View style={styles.headerRow}>
        <Pressable onPress={() => router.back()} style={styles.circleBtn} testID="btn-back">
          <Feather name="arrow-left" size={20} color={C.foreground} />
        </Pressable>
        <Text style={styles.headerTitle}>{t.favorites}</Text>
        <View style={{ width: 40 }} />
      </View>

      {favorites.length === 0 ? (
        <View style={styles.emptyBox}>
          <Ionicons name="heart-outline" size={48} color={C.mutedForeground} />
          <Text style={styles.emptyTitle}>{t.emptyFavorites}</Text>
          <Text style={styles.emptyHint}>{t.emptyFavoritesHint}</Text>
        </View>
      ) : (
        <>
          <ScrollView
            contentContainerStyle={[styles.scrollContent, { paddingBottom: bottomPad + 84 }]}
            showsVerticalScrollIndicator={false}
          >
            {favorites.map((item) => (
              <Pressable
                key={item.savedId}
                onPress={() => handleOpenFavorite(item)}
                style={styles.favCard}
                testID={`card-favorite-${item.savedId}`}
              >
                <View style={[styles.favRow, isRTL && styles.rowReverse]}>
                  <View style={styles.thumbBox}>
                    {item.imageUrl ? (
                      <Image
                        source={{ uri: item.imageUrl }}
                        style={styles.thumbImg}
                        contentFit="cover"
                      />
                    ) : (
                      <View style={styles.thumbPlaceholder}>
                        <Feather name="shopping-bag" size={24} color={C.primary} />
                      </View>
                    )}
                    <View style={styles.typeBadge}>
                      <Text style={styles.typeBadgeText}>
                        {item.type === "offer" ? t.offerBadge : t.productBadge}
                      </Text>
                    </View>
                  </View>

                  <View style={styles.infoCol}>
                    <Text
                      style={[styles.favTitle, getContentTextStyle(item.title)]}
                      numberOfLines={2}
                    >
                      {item.title}
                    </Text>

                    <View style={[styles.priceRow, isRTL && styles.rowReverse]}>
                      <Text style={styles.finalPrice}>{item.finalPrice || item.price}</Text>
                      {item.price && item.price !== item.finalPrice ? (
                        <Text style={styles.oldPrice}>{item.price}</Text>
                      ) : null}
                    </View>
                  </View>

                  <Pressable
                    onPress={() => handleDeleteOne(item.savedId)}
                    style={styles.deleteIconBtn}
                    hitSlop={8}
                    testID={`btn-delete-favorite-${item.savedId}`}
                  >
                    <Feather name="trash-2" size={18} color={C.destructive} />
                  </Pressable>
                </View>
              </Pressable>
            ))}
          </ScrollView>

          <View style={[styles.footerBar, { paddingBottom: bottomPad }]}>
            <Pressable
              onPress={handleClearAll}
              style={styles.clearAllBtn}
              testID="btn-clear-all-favorites"
            >
              <Feather name="trash-2" size={17} color="#FFFFFF" />
              <Text style={styles.clearAllText}>{t.clearAll}</Text>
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
  emptyBox: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    padding: 32,
    gap: 10,
  },
  emptyTitle: { fontSize: 17, fontWeight: "800", color: C.foreground, textAlign: "center" },
  emptyHint: { fontSize: 13, color: C.mutedForeground, textAlign: "center", lineHeight: 20 },
  scrollContent: { paddingHorizontal: 16, paddingTop: 6 },
  favCard: {
    backgroundColor: C.card,
    borderRadius: 18,
    padding: 12,
    marginBottom: 12,
    shadowColor: "#000",
    shadowOpacity: 0.05,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 2 },
    elevation: 2,
  },
  favRow: { flexDirection: "row", alignItems: "center", gap: 12 },
  thumbBox: {
    width: 82,
    height: 82,
    borderRadius: 14,
    overflow: "hidden",
    backgroundColor: C.muted,
    position: "relative",
  },
  thumbImg: { width: "100%", height: "100%" },
  thumbPlaceholder: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: C.secondary,
  },
  typeBadge: {
    position: "absolute",
    bottom: 4,
    left: 4,
    backgroundColor: "rgba(26,26,26,0.78)",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
  },
  typeBadgeText: { color: "#FFFFFF", fontSize: 10, fontWeight: "700" },
  infoCol: { flex: 1, gap: 6 },
  favTitle: { fontSize: 14, fontWeight: "700", color: C.foreground, lineHeight: 19 },
  priceRow: { flexDirection: "row", alignItems: "baseline", gap: 6 },
  finalPrice: { fontSize: 16, fontWeight: "800", color: C.primary },
  oldPrice: {
    fontSize: 12,
    color: C.mutedForeground,
    textDecorationLine: "line-through",
  },
  deleteIconBtn: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: C.chipSoftRed,
    alignItems: "center",
    justifyContent: "center",
  },
  footerBar: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: 0,
    paddingHorizontal: 16,
    paddingTop: 12,
    backgroundColor: C.background,
    borderTopWidth: 1,
    borderTopColor: C.border,
  },
  clearAllBtn: {
    height: 48,
    borderRadius: 24,
    backgroundColor: C.destructive,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  clearAllText: { color: "#FFFFFF", fontSize: 15, fontWeight: "700" },
});
