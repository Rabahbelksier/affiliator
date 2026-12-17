-- Store localized product-flow bot messages in the existing language rows.
ALTER TABLE "design_bot"
    ADD COLUMN IF NOT EXISTS "message_invalid_input" TEXT,
    ADD COLUMN IF NOT EXISTS "message_searching_offers" TEXT,
    ADD COLUMN IF NOT EXISTS "message_invalid_product_link" TEXT,
    ADD COLUMN IF NOT EXISTS "message_product_error" TEXT;
