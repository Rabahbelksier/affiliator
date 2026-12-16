/**
 * Marketer-specific build configuration (Section 5.2).
 *
 * Before each marketer-specific EAS Build, the owner manually updates:
 * 1. MODIRATEUR_ID here
 * 2. Application display name, Android package name, and icon in app.json
 */
export const MARKETER_CONFIG = {
  MODIRATEUR_ID: "11111",
  FALLBACK_APP_NAME: "Rabah Coupons",
} as const;

export const SUPPORTED_COUNTRIES = [
  { code: "DZ", nameAr: "الجزائر", nameEn: "Algeria", flag: "DZ" },
  { code: "FR", nameAr: "فرنسا", nameEn: "France", flag: "FR" },
  { code: "ES", nameAr: "إسبانيا", nameEn: "Spain", flag: "ES" },
  { code: "BR", nameAr: "البرازيل", nameEn: "Brazil", flag: "BR" },
  { code: "SA", nameAr: "السعودية", nameEn: "Saudi Arabia", flag: "SA" },
  { code: "US", nameAr: "الولايات المتحدة", nameEn: "United States", flag: "US" },
] as const;

export type CountryCode = (typeof SUPPORTED_COUNTRIES)[number]["code"];
export type LanguageCode = "ar" | "en";
