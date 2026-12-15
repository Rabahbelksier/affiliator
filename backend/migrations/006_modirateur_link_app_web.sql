-- Store each marketer's browser version URL separately from the APK download.
ALTER TABLE "modirateur"
    ADD COLUMN IF NOT EXISTS "link_app_web" TEXT;
