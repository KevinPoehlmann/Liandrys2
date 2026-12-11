// Typing "kaisa" finds Kai'Sa, "nunu" Nunu & Willump, "wukong" and "monkeyking" both find Wukong.
export const normalize = (text: string) =>
  text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '')

/** The entries whose texts contain the query, those starting with it first; the rest keeps its order. */
export function search<T>(entries: T[], query: string, textsOf: (entry: T) => string[]): T[] {
  const wanted = normalize(query)
  if (!wanted) return entries
  const starts: T[] = []
  const contains: T[] = []
  for (const entry of entries) {
    const texts = textsOf(entry).map(normalize)
    if (texts.some(text => text.startsWith(wanted))) starts.push(entry)
    else if (texts.some(text => text.includes(wanted))) contains.push(entry)
  }
  return [...starts, ...contains]
}
