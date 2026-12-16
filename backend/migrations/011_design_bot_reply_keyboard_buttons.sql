-- Optional per-marketer, per-language ReplyKeyboard buttons and message images.
ALTER TABLE "design_bot"
    ADD COLUMN IF NOT EXISTS "name_button_markup_1" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_markup_2" TEXT,
    ADD COLUMN IF NOT EXISTS "name_button_markup_3" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_markup_1" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_markup_2" TEXT,
    ADD COLUMN IF NOT EXISTS "message_button_markup_3" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_markup_1" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_markup_2" TEXT,
    ADD COLUMN IF NOT EXISTS "img_button_markup_3" TEXT;
