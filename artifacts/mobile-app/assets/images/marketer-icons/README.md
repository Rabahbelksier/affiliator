# Marketer app icons

Add one square PNG per marketer, named exactly `<modirateur_id>.png`.
The image for the current `MODIRATEUR_ID` is used in the home header and as
the app icon when the native app is built. Browser marketer routes use the
resolved marketer ID and load its matching image from this folder.

For example, `MODIRATEUR_ID: "00000"` requires `00000.png`.
