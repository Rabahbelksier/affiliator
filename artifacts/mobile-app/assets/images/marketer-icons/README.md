# Marketer app icons

Add one square PNG per marketer, named exactly `<modirateur_id>.png`.
The image for the current `MODIRATEUR_ID` is used in the home header and as
the app icon when the native app is built. Browser marketer routes use the
effective marketer ID returned by the backend. Unknown browser aliases use
the default marketer; if a marketer's image is missing, the home header uses
the configured default icon instead of crashing.

For example, `MODIRATEUR_ID: "00000"` requires `00000.png`.

The file must be a real PNG image, not a JPEG renamed to `.png`; the Android
build rejects mismatched image files.
