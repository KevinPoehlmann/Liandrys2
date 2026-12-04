import { isObject } from '@/utils/schema'
import type { JsonObject } from '@/utils/schema'

export interface MissileChoice { name: string, label: string }

// The champion's CDragon missiles (`Champion.missiles`, kept by the loader) for a rule's `missile`, with their flight.
export function missileChoices(document: JsonObject | null): MissileChoice[] {
  const missiles = document?.missiles
  if (!isObject(missiles)) return []
  return Object.entries(missiles).filter(([, missile]) => isObject(missile))
    .map(([name, missile]) => ({ name, label: `${name} · ${flight(missile as JsonObject)}` }))
    .sort((a, b) => a.name.localeCompare(b.name))
}

function flight(missile: JsonObject): string {
  const { movement, speed, acceleration, min_speed: minSpeed, max_speed: maxSpeed, travel_time: travelTime } = missile
  if (movement === 'FixedTimeMovement') return `${travelTime} s at any distance`
  if (movement === 'FixedSpeedMovement') return `${speed} units/s`
  if (movement !== 'AcceleratingMovement') return `${movement}, not simulated`
  const limit = Number(acceleration) < 0 ? minSpeed : maxSpeed
  return `${speed} → ${limit} units/s at ${acceleration}/s²`
}
