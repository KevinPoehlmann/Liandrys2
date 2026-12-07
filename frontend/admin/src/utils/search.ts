// Accents, case, apostrophes and spaces don't count, so "kaisa" finds Kai'Sa and "liandrys" Liandry's Torment.
function normalized(text: string): string {
  return text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '')
}

export function matchesSearch(name: string, query: string): boolean {
  return normalized(name).includes(normalized(query))
}
