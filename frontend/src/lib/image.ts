/**
 * Telefon fotoğraflarını (5-12 MB) yüklemeden önce makul boyuta indirir; mobil veride yükleme hızlanır.
 * Nihai sıkıştırmayı yine backend (Pillow) yapar. Tarayıcı çözemezse (ör. HEIC) orijinal dosya gönderilir.
 */
export async function prepareImage(file: File, maxEdge = 2000, quality = 0.85): Promise<File> {
  if (file.size < 1_200_000) return file
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, maxEdge / Math.max(bmp.width, bmp.height))
    const w = Math.round(bmp.width * scale)
    const h = Math.round(bmp.height * scale)
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    const ctx = canvas.getContext('2d')
    if (!ctx) return file
    ctx.drawImage(bmp, 0, 0, w, h)
    bmp.close?.()
    const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, 'image/jpeg', quality))
    if (!blob || blob.size >= file.size) return file
    return new File([blob], `${file.name.replace(/\.\w+$/, '')}.jpg`, { type: 'image/jpeg' })
  } catch {
    return file
  }
}
