// Shared fake data and a stand-in simulation for the mockups. Each page defines the globals `state` and `sim`.
const TICK = 0.033;
const DD = 'https://ddragon.leagueoflegends.com/cdn/15.13.1/img/';
const COLORS = { AA: '#94a3b8', Q: '#38bdf8', W: '#f472b6', E: '#a78bfa', R: '#fbbf24', Ignite: '#f87171', Flash: '#e5e7eb' };
const ITEMS = {
  6655: { n: "Luden's Companion", ap: 100, g: 2850 }, 3020: { n: "Sorcerer's Shoes", g: 1100 }, 3089: { n: "Rabadon's Deathcap", ap: 130, g: 3600 },
  4645: { n: 'Shadowflame', ap: 110, g: 3200 }, 3135: { n: 'Void Staff', ap: 95, g: 3000 }, 3157: { n: "Zhonya's Hourglass", ap: 105, g: 3250 },
  6692: { n: 'Eclipse', ad: 60, g: 2900 }, 3047: { n: 'Plated Steelcaps', g: 1200 }, 6333: { n: "Death's Dance", ad: 60, g: 3300 },
  3071: { n: 'Black Cleaver', ad: 40, g: 3000 }, 6694: { n: "Serylda's Grudge", ad: 45, g: 3000 }, 3053: { n: "Sterak's Gage", g: 3200 },
  3153: { n: 'Blade of the Ruined King', ad: 40, g: 3200 }, 3006: { n: "Berserker's Greaves", g: 1100 }, 6672: { n: 'Kraken Slayer', ad: 45, g: 3000 },
  3124: { n: "Guinsoo's Rageblade", ad: 30, ap: 30, g: 3000 }, 3036: { n: "Lord Dominik's Regards", ad: 35, g: 3100 }, 3031: { n: 'Infinity Edge', ad: 65, g: 3450 },
};
const SUMMONERS = {
  Flash: { icon: 'SummonerFlash', cast: 0, cd: 300, dmg: () => 0 },
  Ignite: { icon: 'SummonerDot', cast: 0, cd: 180, dmg: () => 0, dot: true },
};
const CHAMPS = {
  Annie: {
    ad: 50, adPerLevel: 2.6, pool: [6655, 3020, 3089, 4645, 3135, 3157],
    inputs: [{ id: 'pyro', label: 'Pyromania stacks at start', min: 0, max: 3 }],
    spells: {
      AA: { cast: .32, cd: 1.6, travel: .15, type: 'phys', attack: true, dmg: c => c.ad },
      Q: { cast: .25, cd: 4, travel: .2, type: 'magic', spell: true, dmg: (c, r) => [80, 115, 150, 185, 220][r - 1] + .75 * c.ap },
      W: { cast: .25, cd: 8, travel: 0, type: 'magic', spell: true, dmg: (c, r) => [70, 115, 160, 205, 250][r - 1] + .85 * c.ap },
      E: { cast: 0, cd: 14, travel: 0, type: null, spell: true, dmg: () => 0, shield: (c, r) => [40, 90, 140, 190, 240][r - 1] + .4 * c.ap },
      R: { cast: .25, cd: 120, travel: 0, type: 'magic', spell: true, dmg: (c, r) => [150, 275, 400][r - 1] + .75 * c.ap },
    },
  },
  Varus: {
    ad: 59, adPerLevel: 3.4, pool: [3153, 3006, 6672, 3124, 3036, 3031], inputs: [],
    spells: {
      AA: { cast: .3, cd: 1.45, travel: .25, type: 'phys', attack: true, dmg: c => c.ad },
      // The charge is a per-cast input: longer charge, more damage (up to +50 %).
      Q: { cast: 0, cd: 16, travel: .3, type: 'phys', charge: { min: 0, max: 1.25, label: 'Charge time' },
        dmg: (c, r) => [10, 47, 83, 120, 157][r - 1] + 1.3 * c.ad },
      W: { cast: 0, cd: 40, travel: 0, type: null, dmg: () => 0 },
      E: { cast: .25, cd: 18, travel: .25, type: 'phys', dmg: (c, r) => [60, 100, 140, 180, 220][r - 1] + .9 * c.ad },
      R: { cast: .25, cd: 100, travel: .4, type: 'magic', dmg: (c, r) => [150, 250, 350][r - 1] + c.ap, root: 2 },
    },
  },
  Aatrox: {
    ad: 60, adPerLevel: 3, pool: [6692, 3047, 6333, 3071, 6694, 3053], inputs: [],
    spells: {
      AA: { cast: .4, cd: 1.55, travel: 0, type: 'phys', attack: true, dmg: c => c.ad },
      Q: { cast: .6, cd: 10, travel: 0, type: 'phys', stages: 3, dmg: (c, r) => [10, 30, 50, 70, 90][r - 1] + [.6, .675, .75, .825, .9][r - 1] * c.ad },
      W: { cast: .25, cd: 20, travel: .25, type: 'phys', dmg: (c, r) => [30, 40, 50, 60, 70][r - 1] + .4 * c.ad },
      E: { cast: .25, cd: 9, travel: 0, type: null, dmg: () => 0 },
      R: { cast: 0, cd: 120, travel: 0, type: null, dmg: () => 0, buff: { dur: 10, mult: 1.2, name: 'World Ender' } },
    },
  },
};
const MAX_RANK = { q: 5, w: 5, e: 5, r: 3 };
const KEYS = ['AA', 'Q', 'W', 'E', 'R', 'S1', 'S2'];
const HOTKEYS = { a: 'AA', q: 'Q', w: 'W', e: 'E', r: 'R', d: 'S1', f: 'S2' };

let uid = 0;
const act = (key, delay = 0, params = {}) => ({ id: ++uid, key, delay, crit: null, params });

// Picking a champion loads a ready-made setup and combo, so the mockup always has something to show.
const DEFAULT_SETUPS = {
  Annie: () => ({ setup: { champ: 'Annie', level: 11, ranks: { q: 5, w: 3, e: 1, r: 2 }, items: [6655, 3020, 3089, null, null, null],
    summs: ['Flash', 'Ignite'], runes: 'Electrocute · Domination + Sorcery', inputs: { pyro: 2 }, hp: 1450, armor: 30, mr: 30, crit: 0 },
    combo: [act('AA'), act('E'), act('Q'), act('W'), act('S2'), act('R'), act('AA', .3)] }),
  Aatrox: () => ({ setup: { champ: 'Aatrox', level: 8, ranks: { q: 4, w: 1, e: 2, r: 1 }, items: [6692, 3047, null, null, null, null],
    summs: ['Flash', 'Ignite'], runes: 'Conqueror · Precision + Resolve', inputs: {}, hp: 1500, armor: 45, mr: 40, crit: .2 },
    combo: [act('AA'), act('Q'), act('Q'), act('Q'), act('E'), act('W'), act('AA')] }),
  Varus: () => ({ setup: { champ: 'Varus', level: 9, ranks: { q: 5, w: 1, e: 2, r: 1 }, items: [3153, 3006, 6672, null, null, null],
    summs: ['Flash', 'Ignite'], runes: 'Lethal Tempo · Precision + Domination', inputs: {}, hp: 1300, armor: 35, mr: 32, crit: .25 },
    combo: [act('AA'), act('E'), act('Q', 0, { charge: .8 }), act('R'), act('AA')] }),
};

const other = side => side === 'blue' ? 'red' : 'blue';
const ceilTick = t => Math.ceil(t / TICK - 1e-6) * TICK;
const fmt = t => t.toFixed(2) + ' s';
const sum = (arr, f) => arr.reduce((s, x) => s + f(x), 0);

function icon(url, text, cls = '') {
  if (!url) return `<span class="icon ${cls}">${text}</span>`;
  return `<img class="icon ${cls}" src="${url}" alt="${text}" onerror="this.outerHTML='<span class=&quot;icon ${cls}&quot;>${text}</span>'">`;
}
function actionInfo(side, key) {
  const s = state.sides[side];
  if (key === 'S1' || key === 'S2') {
    const name = s.summs[key === 'S1' ? 0 : 1];
    return { name, def: SUMMONERS[name], url: DD + 'spell/' + SUMMONERS[name].icon + '.png', rank: 1 };
  }
  const def = CHAMPS[s.champ].spells[key];
  const rank = key === 'AA' ? 1 : s.ranks[key.toLowerCase()];
  return { name: key, def, url: key === 'AA' ? null : DD + 'spell/' + s.champ + key + '.png', rank };
}
function stats(side) {
  const s = state.sides[side], c = CHAMPS[s.champ], items = s.items.filter(Boolean).map(id => ITEMS[id]);
  return { ad: c.ad + c.adPerLevel * (s.level - 1) + sum(items, i => i.ad || 0), ap: sum(items, i => i.ap || 0) };
}
function mitigate(value, type, target) {
  if (type === 'phys') return value * 100 / (100 + target.armor);
  if (type === 'magic') return value * 100 / (100 + target.mr);
  return value;
}

// A stand-in for the real simulation: just enough rules (cooldowns, Aatrox Q stages, Annie's stun, Ignite, a damage buff)
// to show what the timeline would display. Blue runs first, because only Annie applies CC here.
function simulate() {
  const out = { lanes: {}, hits: [], heals: [], cc: { blue: [], red: [] }, buffs: { blue: [], red: [] }, errors: [] };
  for (const side of ['blue', 'red']) out.lanes[side] = simulateLane(side, out);
  out.end = Math.max(1, ...Object.values(out.lanes).flat().map(r => Math.max(r.end, r.hit)), ...out.hits.map(h => h.t));
  return out;
}
function simulateLane(side, out) {
  const s = state.sides[side], target = state.sides[other(side)], st = stats(side);
  const ready = {}, q = { stage: 0, firstStart: 0, lastEnd: -99 };
  let prevEnd = 0, stacks = s.inputs.pyro ?? 0;
  return state.combo[side].map((a, i) => {
    const { name, def, url, rank } = actionInfo(side, a.key);
    const earliest = prevEnd + a.delay;
    let cdReady = ready[a.key] ?? 0, stage = 0;
    if (def.stages) {
      const chained = q.stage > 0 && q.stage < def.stages && earliest - q.lastEnd <= 4;
      stage = chained ? q.stage + 1 : 1;
      cdReady = chained ? 0 : (q.stage ? q.firstStart + def.cd : 0);
    }
    const afterCd = Math.max(earliest, cdReady);
    let start = afterCd;
    // A root stops movement, not casting, so only stuns delay actions.
    for (const cc of out.cc[side]) if (cc.blocks && start >= cc.from - 1e-9 && start < cc.to) start = cc.to;
    const waitCc = start - afterCd;
    start = ceilTick(start);
    const charge = def.charge ? Math.min(def.charge.max, a.params.charge ?? def.charge.max) : 0;
    const end = start + def.cast + charge, hit = end + (def.travel || 0);
    const label = stage ? 'Q' + stage : name;
    const row = { i, id: a.id, key: a.key, side, label, name, url, rank, start, end, hit, prevEnd, earliest,
      waitCd: afterCd - earliest, waitCc, dmg: 0 };
    if (!rank) {
      row.error = `${label} has no ability points`;
      out.errors.push({ side, i, msg: `Action ${i + 1} (${s.champ} ${label}): ${row.error}. The real API refuses the whole combo.` });
      return row;
    }

    if (stage) {
      if (stage === 1) q.firstStart = start;
      q.stage = stage; q.lastEnd = end;
      if (stage === def.stages) Object.assign(row, { cdFrom: q.firstStart, cdTo: q.firstStart + def.cd });
    } else {
      ready[a.key] = start + def.cd;
      if (a.key !== 'AA') Object.assign(row, { cdFrom: start, cdTo: start + def.cd });
    }

    let raw = def.dmg(st, rank) * (stage ? [1, 1.25, 1.5][stage - 1] : 1) * (def.charge ? 1 + .5 * charge / def.charge.max : 1);
    if (def.charge) row.charge = charge;
    if (def.attack) raw *= 1 + (a.crit === null ? s.crit * .75 : a.crit ? .75 : 0);
    for (const b of out.buffs[side]) if (b.mult && hit >= b.from && hit < b.to) raw *= b.mult;
    row.dmg = mitigate(raw, def.type, target);
    const source = stage ? 'Q' : name;
    if (row.dmg > 0) out.hits.push({ t: hit, from: side, to: other(side), source, value: row.dmg, raw, type: def.type, id: a.id });

    if (s.champ === 'Annie' && def.spell) {
      if (stacks >= 4 && def.type) {
        row.stun = true; stacks = 0;
        out.cc[other(side)].push({ from: hit, to: hit + 1.25, name: 'Stun', blocks: true });
      } else stacks = Math.min(4, stacks + 1);
      row.stacks = stacks;
    }
    if (def.root) { row.root = true; out.cc[other(side)].push({ from: hit, to: hit + def.root, name: 'Root', blocks: false }); }
    if (def.shield) {
      row.shield = def.shield(st, rank);
      out.heals.push({ t: end, from: side, to: side, source: name, value: row.shield, kind: 'shield' });
      out.buffs[side].push({ from: end, to: end + 3, name: 'Molten Shield' });
    }
    if (def.dot) {
      const tickValue = (50 + 20 * s.level) / 5;
      for (let k = 1; k <= 5; k++) out.hits.push({ t: start + k, from: side, to: other(side), source: name, value: tickValue, raw: tickValue, type: 'true', id: a.id });
      row.dmg = tickValue * 5;
      out.buffs[other(side)].push({ from: start, to: start + 5, name, debuff: true });
    }
    if (def.buff) out.buffs[side].push({ from: end, to: end + def.buff.dur, name: def.buff.name, mult: def.buff.mult });
    prevEnd = end;
    return row;
  });
}

// Times on the other lane that an action may want to wait for (snap targets and the "start at" list).
function eventsFor(side) {
  const champ = state.sides[other(side)].champ, events = [];
  for (const r of sim.lanes[other(side)]) {
    events.push({ t: r.start, label: `${champ} ${r.label} starts` });
    if (r.end > r.start) events.push({ t: r.end, label: `${champ} ${r.label} ends` });
    if (r.hit > r.end && r.dmg) events.push({ t: r.hit, label: `${champ} ${r.label} hits` });
  }
  for (const cc of sim.cc[side]) events.push({ t: cc.to, label: `${cc.name} on ${state.sides[side].champ} ends` });
  return events.sort((a, b) => a.t - b.t);
}

