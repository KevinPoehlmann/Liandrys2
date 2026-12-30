// The game's stat icons (CommunityDragon's texticons/lol/statsicon), by file name: the shop's filter keys. `active` is
// drawn by hand.
export const STAT_ICONS: Record<string, string> = Object.fromEntries(
  Object.entries(import.meta.glob<string>('../../assets/stats/*.{png,svg}', { eager: true, import: 'default' }))
    .map(([path, url]) => [path.split('/').pop()!.replace(/\.\w+$/, ''), url]))
