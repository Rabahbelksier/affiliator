import * as FileSystem from "expo-file-system/legacy";
import * as MediaLibrary from "expo-media-library/legacy";

export async function downloadImageToGallery(
  imageUrl: string,
  fileName: string,
): Promise<void> {
  let url = imageUrl.trim();
  if (url.startsWith("//")) url = `https:${url}`;
  url = url.replace(/\d+x\d+/, "1536x1536");

  const { status: permissionStatus } =
    await MediaLibrary.requestPermissionsAsync(true);
  if (permissionStatus !== "granted") {
    throw new Error("Photo library write access was not granted");
  }

  const directory = FileSystem.documentDirectory;
  if (!directory) {
    throw new Error("App document directory is unavailable");
  }

  const destination = `${directory}${fileName}_${Date.now()}.jpg`;
  const { uri, status } = await FileSystem.downloadAsync(url, destination);
  if (status !== 200) {
    throw new Error(`Image download failed with status ${status}`);
  }

  const fileInfo = await FileSystem.getInfoAsync(uri);
  if (!fileInfo.exists || (fileInfo.size !== undefined && fileInfo.size < 1024)) {
    throw new Error("Downloaded image file is missing or incomplete");
  }

  await MediaLibrary.saveToLibraryAsync(uri);
}
