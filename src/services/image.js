/**
 * image.js — Resize and re-encode photos in the browser before upload.
 *
 * Why: phone photos are often 4-12 MB and sometimes HEIC. Re-encoding to a
 * JPEG of at most 1600 px keeps uploads fast, stays well under the 3.75 MB
 * Bedrock image limit and strips EXIF metadata (including GPS) from the file.
 */

const MAX_DIMENSION = 1600;
const QUALITY = 0.85;
const MAX_INPUT_BYTES = 25 * 1024 * 1024;

export async function prepareImage(file) {
    if (!file || !file.type?.startsWith('image/')) {
        throw new Error('Please choose an image file.');
    }
    if (file.size > MAX_INPUT_BYTES) {
        throw new Error('This photo is too large (max 25 MB).');
    }

    let bitmap;
    try {
        bitmap = await createImageBitmap(file);
    } catch {
        throw new Error('This image format is not supported by your browser. Please use JPEG or PNG.');
    }

    const scale = Math.min(1, MAX_DIMENSION / Math.max(bitmap.width, bitmap.height));
    const width = Math.round(bitmap.width * scale);
    const height = Math.round(bitmap.height * scale);

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d').drawImage(bitmap, 0, 0, width, height);
    bitmap.close?.();

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', QUALITY));
    if (!blob) throw new Error('Could not process this image.');
    return { blob, type: 'image/jpeg', width, height };
}
