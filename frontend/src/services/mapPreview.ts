// Keep only the latest opted-in preview in memory, outside localStorage and history.
let latest: {id: string; src: string} | undefined
export function setPreviewForMap(id: string, src?: string) {
  latest = src ? {id, src} : undefined
}

export function getPreviewForMap(id: string) {
  return latest?.id === id ? latest.src : undefined
}

export function clearPreviewForMap(id: string) {
  if (latest?.id === id) latest = undefined
}
