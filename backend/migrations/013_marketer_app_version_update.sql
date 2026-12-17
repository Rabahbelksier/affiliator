-- Store required mobile-app version messaging and each marketer's update link.
ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "version" TEXT,
    ADD COLUMN IF NOT EXISTS "text_version_ar" TEXT,
    ADD COLUMN IF NOT EXISTS "text_version_en" TEXT,
    ADD COLUMN IF NOT EXISTS "link_page" TEXT;
