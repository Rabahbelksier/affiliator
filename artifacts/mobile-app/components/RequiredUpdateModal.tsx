import React, { useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Linking,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import Constants from "expo-constants";
import { Ionicons } from "@expo/vector-icons";
import { useGetAppUpdateInfo } from "@workspace/api-client-react";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { useApp } from "@/contexts/AppContext";
import { useColors } from "@/hooks/useColors";

const INSTALLED_APP_VERSION = Constants.expoConfig?.version ?? "1.0.0";

interface ParsedVersion {
  parts: number[];
  prerelease: string[] | null;
}

function parseVersion(version: string): ParsedVersion | null {
  const match = version
    .trim()
    .match(/^v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/i);
  if (!match) return null;

  const parts = match[1].split(".").map(Number);
  if (parts.some((part) => !Number.isSafeInteger(part))) return null;

  return {
    parts,
    prerelease: match[2] ? match[2].split(".") : null,
  };
}

function isNewerVersion(requiredVersion: string, installedVersion: string): boolean {
  const required = parseVersion(requiredVersion);
  const installed = parseVersion(installedVersion);
  if (!required || !installed) return false;

  const partCount = Math.max(required.parts.length, installed.parts.length);
  for (let index = 0; index < partCount; index += 1) {
    const requiredPart = required.parts[index] ?? 0;
    const installedPart = installed.parts[index] ?? 0;
    if (requiredPart !== installedPart) return requiredPart > installedPart;
  }

  if (required.prerelease === null || installed.prerelease === null) {
    return required.prerelease === null && installed.prerelease !== null;
  }

  const prereleaseCount = Math.max(required.prerelease.length, installed.prerelease.length);
  for (let index = 0; index < prereleaseCount; index += 1) {
    const requiredPart = required.prerelease[index];
    const installedPart = installed.prerelease[index];
    if (requiredPart === undefined || installedPart === undefined) {
      return requiredPart !== undefined;
    }
    if (requiredPart === installedPart) continue;

    const requiredNumeric = /^\d+$/.test(requiredPart);
    const installedNumeric = /^\d+$/.test(installedPart);
    if (requiredNumeric && installedNumeric) {
      return Number(requiredPart) > Number(installedPart);
    }
    if (requiredNumeric !== installedNumeric) return !requiredNumeric;
    return requiredPart > installedPart;
  }

  return false;
}

export default function RequiredUpdateModal() {
  const { modirateurId, language } = useApp();
  const insets = useSafeAreaInsets();
  const colors = useColors();
  const [opening, setOpening] = useState(false);
  const { data } = useGetAppUpdateInfo(modirateurId, {
    query: {
      enabled: Boolean(modirateurId),
      retry: 1,
      refetchOnReconnect: true,
    },
  });

  const updateRequired = Boolean(
    data && isNewerVersion(data.version, INSTALLED_APP_VERSION),
  );
  const isArabic = language === "ar";
  const message =
    (isArabic ? data?.text_version_ar : data?.text_version_en)?.trim() ||
    (isArabic
      ? "يتطلب استخدام التطبيق تثبيت الإصدار الجديد."
      : "Install the latest version to continue using the app.");
  const validUpdateLink = /^https?:\/\//i.test(data?.link_page.trim() ?? "");

  const openUpdatePage = async () => {
    if (!validUpdateLink || !data?.link_page.trim()) {
      Alert.alert(
        isArabic ? "رابط التحديث غير متوفر" : "Update link unavailable",
        isArabic
          ? "يرجى التواصل مع المسوّق لتوفير رابط التحديث."
          : "Please contact the marketer to provide an update link.",
      );
      return;
    }

    setOpening(true);
    try {
      await Linking.openURL(data.link_page.trim());
    } catch {
      Alert.alert(
        isArabic ? "تعذر فتح الرابط" : "Could not open link",
        isArabic
          ? "تحقق من اتصال الإنترنت ثم حاول مرة أخرى."
          : "Check your internet connection and try again.",
      );
    } finally {
      setOpening(false);
    }
  };

  return (
    <Modal
      animationType="fade"
      onRequestClose={() => undefined}
      statusBarTranslucent
      transparent={false}
      visible={updateRequired}
    >
      <View
        accessibilityViewIsModal
        style={[
          styles.screen,
          {
            backgroundColor: colors.background,
            paddingTop: insets.top + 24,
            paddingBottom: insets.bottom + 24,
          },
        ]}
      >
        <View
          style={[
            styles.card,
            {
              backgroundColor: colors.card,
              borderColor: colors.border,
              borderRadius: colors.radius + 8,
              shadowColor: colors.foreground,
            },
          ]}
        >
          <View style={[styles.iconContainer, { backgroundColor: colors.secondary }]}>
            <Ionicons name="cloud-download-outline" size={30} color={colors.primary} />
          </View>

          <Text style={[styles.title, { color: colors.foreground }]}>
            {isArabic ? "تحديث التطبيق" : "App update"}
          </Text>

          <ScrollView
            style={styles.messageScroller}
            contentContainerStyle={styles.messageContent}
            showsVerticalScrollIndicator={false}
          >
            <Text
              style={[
                styles.message,
                {
                  color: colors.mutedForeground,
                  writingDirection: isArabic ? "rtl" : "ltr",
                  textAlign: isArabic ? "right" : "left",
                },
              ]}
              testID="required-update-message"
            >
              {message}
            </Text>
          </ScrollView>

          <Pressable
            accessibilityRole="button"
            accessibilityLabel={isArabic ? "تحديث التطبيق" : "Update app"}
            disabled={opening}
            onPress={openUpdatePage}
            style={({ pressed }) => [
              styles.updateButton,
              {
                backgroundColor: colors.primary,
                borderRadius: colors.radius,
                opacity: opening ? 0.72 : pressed ? 0.86 : 1,
              },
            ]}
            testID="required-update-button"
          >
            {opening ? (
              <ActivityIndicator color={colors.primaryForeground} />
            ) : (
              <Text style={[styles.updateButtonText, { color: colors.primaryForeground }]}>
                {isArabic ? "تحديث" : "UPDATE"}
              </Text>
            )}
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    justifyContent: "center",
    alignItems: "center",
    paddingHorizontal: 22,
  },
  card: {
    width: "100%",
    maxWidth: 430,
    maxHeight: "88%",
    borderWidth: 1,
    paddingHorizontal: 24,
    paddingTop: 28,
    paddingBottom: 22,
    alignItems: "stretch",
    shadowOpacity: 0.12,
    shadowRadius: 24,
    shadowOffset: { width: 0, height: 12 },
    elevation: 10,
  },
  iconContainer: {
    width: 62,
    height: 62,
    borderRadius: 31,
    alignItems: "center",
    justifyContent: "center",
    alignSelf: "center",
    marginBottom: 20,
  },
  title: {
    fontSize: 22,
    fontWeight: "700",
    textAlign: "center",
    marginBottom: 14,
  },
  messageScroller: {
    flexShrink: 1,
    maxHeight: 320,
  },
  messageContent: {
    flexGrow: 1,
    justifyContent: "center",
  },
  message: {
    fontSize: 16,
    lineHeight: 26,
  },
  updateButton: {
    minHeight: 54,
    alignItems: "center",
    justifyContent: "center",
    marginTop: 24,
    paddingHorizontal: 20,
  },
  updateButtonText: {
    fontSize: 16,
    fontWeight: "700",
    letterSpacing: 0.4,
  },
});
