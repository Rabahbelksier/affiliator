-- Optional per-language, per-marketer images for configured callback buttons.
ALTER TABLE "design_bot"
    ADD COLUMN IF NOT EXISTS "img_button_1" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_2" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_3" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_4" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_5" TEXT;
