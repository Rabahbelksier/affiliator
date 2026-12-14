import React from "react";
import { Ionicons, Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";
import colors from "@/constants/colors";

const C = colors.light;

interface PromoCouponSectionProps {
  label: string;
  couponValue?: string | null;
  promoCodes?: readonly string[] | null;
  isRTL: boolean;
  onCopy: (code: string) => void;
}

export function PromoCouponSection({
  label,
  couponValue,
  promoCodes,
  isRTL,
  onCopy,
}: PromoCouponSectionProps) {
  const codes = (promoCodes ?? []).filter((code) => code.trim()).slice(0, 3);
  const value = couponValue?.trim() ?? "";
  if (!value && codes.length === 0) return null;

  return (
    <View>
      <View style={[styles.banner, isRTL && styles.rowReverse]}>
        <Ionicons name="ticket-outline" size={18} color={C.accentForeground} />
        <Text style={styles.bannerText}>
          {label} {value}
        </Text>
      </View>
      {codes.length > 0 ? (
        <View style={[styles.codesWrap, isRTL && styles.rowReverse]}>
          {codes.map((code, index) => (
            <Pressable
              key={`${code}-${index}`}
              onPress={() => onCopy(code)}
              style={styles.codeChip}
              testID={`btn-copy-promo-${index}`}
              accessibilityRole="button"
              accessibilityLabel={`${label} ${code}`}
            >
              <Text style={styles.codeText}>{code}</Text>
              <Feather name="copy" size={14} color={C.mutedForeground} />
            </Pressable>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  rowReverse: { flexDirection: "row-reverse" },
  banner: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: C.accent,
    borderRadius: 14,
    paddingVertical: 10,
    paddingHorizontal: 14,
    marginTop: 12,
  },
  bannerText: { fontSize: 14, fontWeight: "800", color: C.accentForeground },
  codesWrap: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    marginTop: 10,
  },
  codeChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: C.muted,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 16,
  },
  codeText: { fontSize: 14, fontWeight: "800", color: C.foreground },
});
