// How Riot's tooltip markup shows here: its tags map to a few looks, colored like the chart (magic, physical, true).

const LOOKS: Record<string, string> = {
  magicDamage: 'magic', physicalDamage: 'physical', trueDamage: 'true', truedamage: 'true',
  healing: 'heal', heal: 'heal', health: 'heal', lifeSteal: 'heal', omnivamp: 'heal',
  shield: 'shield', status: 'status', slow: 'status', speed: 'speed',
  keywordMajor: 'keyword', keyword: 'keyword', keywordStealth: 'keyword', Keyword: 'keyword', keywordName: 'keyword',
  passive: 'name', active: 'name', spellPassive: 'name', spellActive: 'name', spellName: 'name', unique: 'name',
  recast: 'name', toggle: 'name', charge: 'name', release: 'name', evolve: 'name', OnHit: 'name',
  attention: 'strong', b: 'strong', statGood: 'strong',
  rules: 'rule', flavorText: 'rule', i: 'rule', specialRules: 'rule',
  scaleAD: 'ad', scaleAP: 'ap', scaleHealth: 'heal', scaleArmor: 'armor', scaleMR: 'mr', scaleMana: 'mana',
  scaleLevel: 'strong', scaleLethality: 'ad', gold: 'gold'
}

export const lookOf = (style: string | null): string | null => (style ? LOOKS[style] ?? null : null)

// Riot's stat icons (%i:scaleAP%) that have a file in assets/stats; the others are left out.
const ICON_FILES: Record<string, string> = {
  scaleAD: 'ad', scaleAP: 'ap', scaleHealth: 'hp', scaleHPRegen: 'hpregen', scaleArmor: 'armor', scaleMR: 'mr',
  scaleAS: 'as', scaleCrit: 'crit', scaleCritMult: 'crit', scaleCooldown: 'haste', scaleAH: 'haste', scaleMS: 'ms',
  scaleMana: 'mana', scaleManaRegen: 'manaregen', scaleAPen: 'armorpen', scaleMPen: 'magicpen',
  scaleHealShield: 'healshield', scaleLS: 'vamp', scaleSV: 'omnivamp', scaleTenacity: 'tenacity', scaleRange: 'range'
}

export const iconFile = (icon: string): string | null => ICON_FILES[icon] ?? null
