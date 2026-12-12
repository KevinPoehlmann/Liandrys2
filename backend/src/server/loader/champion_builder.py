"""Builds the loader's part of a champion from its raw data: named values and tooltips per ability."""
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

from src.server.loader.cdragon import SpellValues, bin_field, format_number, spell_values
from src.server.loader.champion_source import loc_keys
from src.server.loader.dash_hint import dash_hint
from src.server.loader.included_texts import tooltip_strings
from src.server.loader.helper import wiki_to_riot_patch
from src.server.loader.patchexceptions import PatcherError
from src.server.loader.wiki_text import blocked_by_spell_shields, template_params
from src.server.models.ability import Ability, ChampionAbility, DashHint, ExtraAbility
from src.server.models.champion import NewChampion, RawChampion, WikiTemplate
from src.server.models.enums import (CASTING_RESOURCES, DEFAULT_GAMEPLAY_RADIUS, AdaptiveType, ChampionClass, CostResource,
                                    RangeType, ResourceType, Role)
from src.server.models.image import Image
from src.server.models.json_validation import ChampionJson
from src.server.models.passive import ChampionPassive, Passive
from src.server.models.missile import Missile
from src.server.models.pet import PetRecord
from src.server.models.raw_source import RawSource, SpellChoice


SLOTS = ("q", "w", "e", "r")
DEFAULT_COOLDOWN = "cooldownTime"
WIKI_SLOTS = {"Q": "q", "W": "w", "E": "e", "R": "r", "I": "passive"}  # the wiki calls the passive "I" (innate)
REDIRECT = re.compile(r"#REDIRECT\s*\[\[(.+?)\]\]", re.I)
DATA_TEMPLATE = "Template:Data "
NAME_PARTS = re.compile(r"\s+[/|]\s+")  # "Abscond / Abduct", Yunara's "Arc of Judgment | Arc of Ruin"
# A text that only points to another one picked in game: Aphelios' Calibrum Q is "{{ Spell_ApheliosQ_Name_@f7@ }}",
# where @f7@ stands for his two current weapons.
RUNTIME_TEXT = re.compile(r"\s*\{\{[^{}]*@f\d+@[^{}]*\}\}\s*")
# A number, "{{fd|0.25}}" or "none"; with several the first is the first cast's: "{{dv|{{tt|{{fd|0.25}}|Initial cast}}|…".
WIKI_CAST_TIME = re.compile(r"^(?:\{\{(?:dv|tt)\|)*(?:\{\{fd\|)?(?:(\d*\.?\d+)|none|false)\b", re.I)
SKIN_VARIANT = re.compile(r"_skin\d+\.\w+$")  # apheliosp_skin01.dds, not Wukong's monkeykingstoneskin.dds
INSTANT_CAST = 0x4  # bit of the spell's `flags` (Riot's SpellDataFlags)
DEFAULT_SPELL_CAST_TIME = 0.5  # `spellCastTime`'s default, which the bin files leave out
WIKI_POSITIONS = {"Top": Role.TOP, "Jungle": Role.JUNGLE, "Middle": Role.MID, "Bottom": Role.BOT, "Support": Role.SUPPORT}
CDRAGON_CLASSES = {champion_class.value.lower(): champion_class for champion_class in ChampionClass}


def build_champion(raw: RawChampion, entry: ChampionJson) -> NewChampion:
    """A newly loaded champion: stats and named values from CDragon, list data (key, ranks, resource, images) from Data Dragon."""
    max_ranks = {slot: spell.maxrank for slot, spell in zip(SLOTS, entry.spells)}
    spells = loaded_spells(raw, max_ranks)
    resource_type = ResourceType(entry.partype or ResourceType.NONE)
    levels = rank_levels(raw.cdragon, max_ranks)
    abilities = {slot: _new_ability(spells[slot], ddragon_spell.name, ddragon_spell.maxrank, levels[slot],
                                    ddragon_spell.image, resource_type)
                 for slot, ddragon_spell in zip(SLOTS, entry.spells)}
    champion = NewChampion(
        key=entry.key, name=entry.name, champion_id=raw.champion_id, patch=raw.patch,
        last_changed=last_changed_patch(raw.champion_data), positions=positions(raw.champion_data),
        classes=champion_classes(raw.cdragon), resource_type=resource_type, image=entry.image,
        passive=ChampionPassive(name=spells["passive"].name or entry.passive.name, image=entry.passive.image,
                                blocked_by_spell_shield=_blocked_by_spell_shields(spells["passive"])),
        **abilities, **champion_stats(raw.cdragon), missiles=missiles(raw.cdragon),
    )
    apply_loader_part(champion, spells)
    return champion


def last_changed_patch(champion_data: dict) -> str | None:
    """The wiki's "V26.07" as our patch "16.7.1"."""
    try:
        return wiki_to_riot_patch(champion_data["changes"])
    except (KeyError, PatcherError):
        return None


def positions(champion_data: dict) -> list[Role]:
    # `client_positions` is what the client filters by; `external_positions` are the stats sites' (more per champion).
    return [WIKI_POSITIONS[name] for name in champion_data.get("client_positions", []) if name in WIKI_POSITIONS]


def champion_classes(cdragon: dict) -> list[ChampionClass]:
    tools = _character_record(cdragon).get("characterToolData", {})
    tags = [tools.get("searchTags", ""), tools.get("searchTagsSecondary", "")]
    return [CDRAGON_CLASSES[tag] for tag in tags if tag in CDRAGON_CLASSES]


# Module:ChampionData's stat names and the factor into our units (regeneration per 5 s, attack speed growth in %).
WIKI_STATS = {
    "hp_base": ("hp", 1), "hp_lvl": ("hp_per_lvl", 1), "mp_base": ("mana", 1), "mp_lvl": ("mana_per_lvl", 1),
    "arm_base": ("armor", 1), "arm_lvl": ("armor_per_lvl", 1), "mr_base": ("mr", 1), "mr_lvl": ("mr_per_lvl", 1),
    "hp5_base": ("hp_regen", 1 / 5), "hp5_lvl": ("hp_regen_per_lvl", 1 / 5),
    "mp5_base": ("mana_regen", 1 / 5), "mp5_lvl": ("mana_regen_per_lvl", 1 / 5),
    "dam_base": ("ad", 1), "dam_lvl": ("ad_per_lvl", 1), "as_base": ("attackspeed", 1), "as_ratio": ("attackspeed_ratio", 1),
    "as_lvl": ("attackspeed_per_lvl", 1 / 100), "range": ("attackrange", 1), "ms": ("movementspeed", 1),
    "missile_speed": ("missile_speed", 1), "windup_modifier": ("windup_modifier", 1),
}


def wiki_mismatches(champion: NewChampion, champion_data: dict) -> list[str]:
    """Where our CDragon values differ from the wiki. Only logged: the wiki has errors too (Annie's HP per level)."""
    stats = champion_data.get("stats", {})
    expected = {field: stats[name] * factor for name, (field, factor) in WIKI_STATS.items() if name in stats}
    if windup := _wiki_windup(stats):
        expected["attack_windup"] = windup
    mismatches = [f"{field}: wiki {value:g}, CDragon {getattr(champion, field):g}" for field, value in expected.items()
                  if not math.isclose(getattr(champion, field), value, rel_tol=1e-3, abs_tol=1e-3)]
    for name, field in (("rangetype", "range_type"), ("adaptivetype", "adaptive_type")):
        ours = getattr(champion, field)
        if name in champion_data and ours and champion_data[name].lower() != ours.value.lower():
            mismatches.append(f"{field}: wiki {champion_data[name]}, CDragon {ours.value}")
    return mismatches


def missing_cooldowns(champion: NewChampion) -> list[str]:
    """Slots still on the default cooldown although CDragon's is 0. Often a script sets the real one (Annie E, Lux Q,
    Tahm Kench R), so it has to be entered by hand; "0" there confirms an ability without a cooldown (Vayne W)."""
    return [slot for slot in SLOTS
            if (ability := getattr(champion, slot)).cooldown == DEFAULT_COOLDOWN
            and ability.values.get(DEFAULT_COOLDOWN) == "0"]


def _wiki_windup(stats: dict) -> float | None:
    if "attack_cast_time" in stats and "attack_total_time" in stats:
        return stats["attack_cast_time"] / stats["attack_total_time"]
    if "attack_delay_offset" in stats:
        return 0.3 + stats["attack_delay_offset"]
    return None


def _new_ability(spell: "LoadedSpell", ddragon_name: str, max_rank: int, levels: list[int], image: Image,
                 resource_type: ResourceType) -> ChampionAbility:
    ability = ChampionAbility(name=spell.name or ddragon_name, maxrank=max_rank, rank_levels=levels, image=image,
                              blocked_by_spell_shield=_blocked_by_spell_shields(spell), cast_time=spell.cast_time,
                              cost_resource=default_cost_resource(resource_type, spell.values.values))
    initial_structure(ability, spell.values.values)
    return ability


def default_cost_resource(resource_type: ResourceType, values: dict[str, str]) -> CostResource:
    """What the loaded `mana` cost is paid with. Free abilities pay nothing; health costs (Dr. Mundo, Vladimir) are
    percentages that CDragon's `mana` doesn't hold, so they are entered by hand."""
    if values.get("mana", "0") == "0":
        return CostResource.NONE
    return CASTING_RESOURCES.get(resource_type, CostResource.NONE)


def default_cast_time(spell: dict, wiki: WikiTemplate | None) -> str:
    """The spell record's lock, which is the cast bar measured in game (decisions "CDragon timing fields"). The wiki's
    `none` wins (dashes, channels, charges), its number fills in where the record has no lock (InstantCast, charge
    releases)."""
    text = dict(template_params(wiki.text)).get("cast time", "") if wiki else ""
    match = WIKI_CAST_TIME.match(text)
    if match and not match.group(1):
        return "0"
    cdragon = cdragon_cast_time(spell)
    return match.group(1) if match and cdragon == 0 else format_number(cdragon)


def cdragon_cast_time(spell: dict) -> float:
    """An InstantCast spell locks nothing itself; where its ability still locks, the server script casts a second
    spell that holds the lock (Lux R: `LuxRMis` 1.0). Otherwise `mCastTime` overrides `spellCastTime`. `castFrame` is
    a frame of the animation, not the lock. The effect usually lands at the end of the lock, but a script can fire it
    earlier (Riven W at once, Maokai Q at 0.3 of 0.375)."""
    if spell.get("flags", 0) & INSTANT_CAST:
        return 0.0
    return max(spell.get("mCastTime", spell.get("spellCastTime", DEFAULT_SPELL_CAST_TIME)), 0.0)  # Vladimir E: -2.0


def _blocked_by_spell_shields(spell: "LoadedSpell") -> bool:
    return spell.wiki is not None and blocked_by_spell_shields(spell.wiki.text)


@dataclass
class LoadedSpell:
    script_name: str
    name: str
    tooltip: str
    values: SpellValues
    wiki: WikiTemplate | None
    dash_hint: DashHint | None = None
    tooltip_strings: dict[str, str] = field(default_factory=dict)
    cast_time: str = "0"  # only a new ability's default, hand-owned afterwards
    from_document: bool = False  # rebuilt from a stored document: no untranslated names, no calculations


def loaded_spells(raw: RawChampion, max_ranks: dict[str, int],
                  extras: Sequence[ExtraAbility] = ()) -> dict[str, LoadedSpell]:
    """Q, W, E, R and the passive, found through the champion's own record (the passive has no ranks), plus the
    spells the extra abilities name, under their slots x1, x2, …"""
    strings = _lower_keys(raw.strings)
    templates = _wiki_by_slot(raw.wiki)
    slots = _slots_by_spell(raw.cdragon, extras)
    spells = {slot: loaded_spell(record, max_ranks.get(slot, 0), strings, templates.get(slot), slots)
              for slot, record in _spell_records(raw.cdragon).items()}
    return spells | extra_spells(raw, extras)


def extra_spells(raw: RawChampion, extras: Sequence[ExtraAbility]) -> dict[str, LoadedSpell]:
    """The spells the extra abilities name; one Riot renamed or removed is missing."""
    strings = _lower_keys(raw.strings)
    slots = _slots_by_spell(raw.cdragon, extras)
    return {slot: loaded_spell(record, extra.maxrank, strings, _wiki_by_name(raw.wiki, _extra_name(extra, record, strings)),
                               slots)
            for slot, (extra, record) in _extra_records(raw.cdragon, extras).items()}


def _extra_name(extra: ExtraAbility, record: dict, strings: dict[str, str]) -> str:
    """The name the wiki knows an extra ability by: its spell's, or the hand-picked one for a spell without (Aphelios'
    weapon Qs: "Severum" finds the weapon's page, which "Onslaught" follows)."""
    return spell_name(record, strings) or extra.name


def spell_sources(raw: RawChampion, extras: Sequence[ExtraAbility] = ()) -> dict[str, RawSource]:
    """The raw data of the passive, Q/W/E/R and the extra abilities (by their key, which survives a removal of
    another one) for the editor, found like `loaded_spells`. The wiki list starts with the ability's own template,
    followed by those of its recasts and upgrades."""
    strings = _lower_keys(raw.strings)
    by_slot = _wiki_by_slot(raw.wiki)
    own = {slot: (record, spell_name(record, strings), by_slot.get(slot))
           for slot, record in _spell_records(raw.cdragon).items()}
    for extra, record in _extra_records(raw.cdragon, extras).values():
        name = _extra_name(extra, record, strings)
        own[extra.key] = (record, name, _wiki_by_name(raw.wiki, name))
    taken = {template.title for _, _, template in own.values() if template}
    return {key: RawSource(record=record, wiki=[template, *_followers(raw.wiki, template, name, taken)]
                           if template else [])
            for key, (record, name, template) in own.items()}


def spell_icons(raw: RawChampion) -> dict[str, str]:
    """The game asset of each slot's icon. Some spells list more (Nidalee R: both forms, Darius' passive: its buff); the first is the spell's own."""
    return {slot: ((record.get("mSpell") or {}).get("mImgIconName") or [""])[0]
            for slot, record in _spell_records(raw.cdragon).items()}


def own_icons(raw: RawChampion) -> list[str]:
    """Every icon in the champion's own HUD folder, from all its spells: recasts and forms have their own (Sion's W
    recast, Nidalee's cougar spells). Other folders hold borrowed placeholders (Sion's Q missile shows Ezreal's R),
    and skin variants only change the look."""
    folder = f"assets/characters/{raw.champion_id.lower()}/hud/"
    return sorted({asset for record in raw.cdragon.values() if isinstance(record, dict)
                   for asset in (record.get("mSpell") or {}).get("mImgIconName") or []
                   if asset.lower().startswith(folder) and not SKIN_VARIANT.search(asset.lower())})


def _spell_records(cdragon: dict) -> dict[str, dict]:
    record = _character_record(cdragon)
    paths = dict(zip(SLOTS, record["spells"])) | {"passive": record["mCharacterPassiveSpell"]}
    return {slot: cdragon[path] for slot, path in paths.items()}


def _extra_records(cdragon: dict, extras: Sequence[ExtraAbility]) -> dict[str, tuple[ExtraAbility, dict]]:
    by_name = {record["mScriptName"].lower(): record for record in cdragon.values()
               if isinstance(record, dict) and record.get("mScriptName") and record.get("mSpell")}
    return {f"x{index}": (extra, by_name[extra.spell.lower()]) for index, extra in enumerate(extras, start=1)
            if extra.spell and extra.spell.lower() in by_name}


def _slots_by_spell(cdragon: dict, extras: Sequence[ExtraAbility]) -> dict[str, str]:
    """Lowercased script name -> slot, for the values that read another spell's (Elise R: her spider E's)."""
    records = _spell_records(cdragon) | {slot: record for slot, (_, record) in _extra_records(cdragon, extras).items()}
    return {record["mScriptName"].lower(): slot for slot, record in records.items()}


def spell_choices(raw: RawChampion) -> list[SpellChoice]:
    """The champion's spells that an extra ability can take its data from: not the slots' own, and only those with a
    tooltip, their own or a borrowed one (Aphelios' weapon Qs show Calibrum's). Attacks, missiles, buffs and helper
    spells have none. Named ones first; Calibrum's name is picked at runtime, so it counts as none."""
    strings = _lower_keys(raw.strings)
    taken = {record["mScriptName"] for record in _spell_records(raw.cdragon).values()}
    icons = set(own_icons(raw))
    records = [record for record in raw.cdragon.values()
               if isinstance(record, dict) and record.get("mSpell") and record.get("mScriptName")
               and record["mScriptName"] not in taken]
    choices = [SpellChoice(spell=record["mScriptName"], name=spell_name(record, strings), icon=_own_icon(record, icons))
               for record in records if loc_keys(record).get("keyName") or _borrows_tooltip(record)]
    return sorted(choices, key=lambda choice: (not choice.name, choice.name or choice.spell))


def _borrows_tooltip(record: dict) -> bool:
    return bool(record["mSpell"].get("mClientData", {}).get("mUseTooltipFromAnotherSpell"))


def _own_icon(record: dict, icons: set[str]) -> str | None:
    assets = record["mSpell"].get("mImgIconName") or []
    return asset_name(assets[0]) if assets and assets[0] in icons else None


def asset_name(asset: str) -> str:
    """The asset's file name ("nidalee_q2"): the stored image's name and the key of `Champion.icons`."""
    return asset.lower().rsplit("/", 1)[-1].rsplit(".", 1)[0]


def loaded_spell(record: dict, max_rank: int, strings: dict[str, str], wiki: WikiTemplate | None,
                 spell_slots: Mapping[str, str] = MappingProxyType({})) -> LoadedSpell:
    keys = loc_keys(record)
    tooltip = _known_text(strings.get(keys.get("keyTooltip", "").lower(), ""))
    return LoadedSpell(
        script_name=record["mScriptName"],
        name=spell_name(record, strings),
        tooltip=tooltip,
        tooltip_strings=tooltip_strings(tooltip, strings),
        values=spell_values(record["mSpell"], max_rank, spell_slots),
        wiki=wiki,
        dash_hint=dash_hint(record["mSpell"], wiki),
        cast_time=default_cast_time(record["mSpell"], wiki),
    )


def spell_name(record: dict, strings: dict[str, str]) -> str:
    """`strings` with lower-case keys."""
    return _known_text(strings.get(loc_keys(record).get("keyName", "").lower(), ""))


def _known_text(text: str) -> str:
    return "" if RUNTIME_TEXT.fullmatch(text) else text


def _lower_keys(strings: dict[str, str]) -> dict[str, str]:
    return {key.lower(): text for key, text in strings.items()}


def _wiki_by_slot(templates: dict[str, WikiTemplate]) -> dict[str, WikiTemplate]:
    # "Template:Data Veigar/Q" redirects to "Template:Data Veigar/Baleful Strike".
    return {slot: page for title in templates
            if (slot := WIKI_SLOTS.get(title.rsplit("/", 1)[-1])) and (page := _page(templates, title))}


def _wiki_by_name(templates: dict[str, WikiTemplate], name: str) -> WikiTemplate | None:
    # Extra abilities have no slot page, but the wiki names a page after each ability: "Data Nidalee/Takedown" for
    # Riot's "Takedown / Javelin Toss", "Data Elise/Spider Form / Human Form" with both parts.
    titles = {title.split("/", 1)[-1]: title for title in templates}
    title = titles.get(name) or titles.get(own_name(name))
    return _page(templates, title) if title else None


def _followers(templates: dict[str, WikiTemplate], main: WikiTemplate, name: str, taken: set[str]) -> list[WikiTemplate]:
    """The templates of an ability's recasts and upgrades: those that name `main` as the one they follow ("Data
    Sylas/Abduct" has `pre-blurb = Sylas/Abscond`), and those named after a later part of Riot's name ("Abscond /
    Abduct"). A later part can also be another form's spell (Nidalee's "Javelin Toss / Takedown"); once an extra
    ability holds it, it is `taken`."""
    page = main.title.removeprefix(DATA_TEMPLATE)
    prefix = main.title.split("/", 1)[0]
    by_name = [_page(templates, f"{prefix}/{part}") for part in NAME_PARTS.split(name)[1:]]
    by_link = [template for template in templates.values() if _followed_page(template) == page]
    found = {template.title: template for template in by_name + by_link if template}
    return [template for title, template in found.items() if title not in taken]


def _followed_page(template: WikiTemplate) -> str:
    return _wiki_title(dict(template_params(template.text)).get("pre-blurb", ""))


def _page(templates: dict[str, WikiTemplate], title: str) -> WikiTemplate | None:
    template = templates.get(title)
    target = REDIRECT.match(template.text) if template else None
    return templates.get(_wiki_title(target.group(1))) if target else template


def _wiki_title(title: str) -> str:
    # The wiki accepts one title in several spellings: "Data Mel/Solar_Snare", "Template: Data LeBlanc/Mimic".
    return re.sub(r"^Template:\s*", "Template:", title.replace("_", " ").strip())


def own_name(name: str) -> str:
    """A form's own part of Riot's name: "Takedown" of "Takedown / Javelin Toss" (the other form's comes second)."""
    return NAME_PARTS.split(name, 1)[0].strip()


def champion_stats(cdragon: dict) -> dict:
    """The champion's base stats in our units. Riot leaves out fields that have their default value."""
    record = _character_record(cdragon)
    resource = record.get("primaryAbilityResource", {})
    stat = lambda source, name, default=0.0: bin_field(source, name, {}).get("baseValue", default)
    attack_speed = stat(record, "attackSpeedModifiable")
    return {
        "hp": stat(record, "baseHPModifiable"), "hp_per_lvl": stat(record, "hpPerLevelModifiable"),
        "ad": stat(record, "baseDamageModifiable"), "ad_per_lvl": stat(record, "damagePerLevelModifiable"),
        "mana": stat(resource, "arBaseModifiable"), "mana_per_lvl": stat(resource, "arPerLevelModifiable"),
        "armor": stat(record, "baseArmorModifiable"), "armor_per_lvl": stat(record, "armorPerLevelModifiable"),
        "mr": stat(record, "baseMR"), "mr_per_lvl": stat(record, "mrPerLevel"),
        "movementspeed": stat(record, "baseMoveSpeedModifiable"), "attackrange": stat(record, "attackRangeModifiable"),
        # Per second like Riot (the wiki and Data Dragon show per 5 seconds).
        "hp_regen": stat(record, "baseStaticHPRegenModifiable"), "hp_regen_per_lvl": stat(record, "hpRegenPerLevelModifiable"),
        "mana_regen": stat(resource, "arBaseStaticRegenModifiable"), "mana_regen_per_lvl": stat(resource, "arRegenPerLevelModifiable"),
        "attackspeed": attack_speed, "attackspeed_ratio": stat(record, "attackSpeedRatioModifiable", attack_speed),
        "attackspeed_per_lvl": stat(record, "attackSpeedPerLevelModifiable") / 100,
        "crit_damage": record.get("critDamageMultiplier", 2.0),
        "attack_windup": _attack_windup(record.get("basicAttack", {})),
        "windup_modifier": record.get("basicAttack", {}).get("mAttackDelayCastOffsetPercentAttackSpeedRatio", 1.0),
        "missile_speed": _missile_speed(cdragon, record),
        "gameplay_radius": record.get("overrideGameplayCollisionRadius", DEFAULT_GAMEPLAY_RADIUS),
        "range_type": _range_type(cdragon, record),
        "adaptive_type": AdaptiveType.MAGIC if record.get("mAdaptiveForceToAbilityPowerWeight") else AdaptiveType.PHYSICAL,
    }


def rank_levels(cdragon: dict, max_ranks: dict[str, int]) -> dict[str, list[int]]:
    """The champion level each rank of Q/W/E/R needs. Riot lists them only where they differ from the default (15
    champions); a rank without a level requirement is learnable at level 1. Buff requirements (Hwei, Viego) only
    matter in game, between fights."""
    listed = _character_record(cdragon).get("SpellLevelUpInfoList", {}).get("List", [])
    levels = {}
    for index, slot in enumerate(SLOTS):
        ranks = listed[index].get("mRequirements", []) if index < len(listed) else []
        found = [_required_level(rank) for rank in ranks]
        default = _default_rank_levels(slot, max_ranks[slot])
        levels[slot] = [found[rank] if rank < len(found) else default[rank] for rank in range(max_ranks[slot])]
    return levels


def _required_level(rank: dict) -> int:
    requirements = rank.get("mRequirements", [])
    return max((r.get("mLevel", 1) for r in requirements if r.get("__type") == "CharacterLevelRequirement"), default=1)


def _default_rank_levels(slot: str, max_rank: int) -> list[int]:
    if slot == "r":
        return [6 + 5 * rank for rank in range(max_rank)]
    return [1 + 2 * rank for rank in range(max_rank)]


def pet_characters(champion: NewChampion) -> frozenset[str]:
    """The CommunityDragon characters the champion's pets name; Riot's champion data never links them."""
    return frozenset(pet.character for container in champion.containers if isinstance(container, Ability)
                     for pet in container.pets if pet.character)


def pet_records(raw: RawChampion) -> dict[str, PetRecord]:
    # A pet's character has a CharacterRecord like a champion, so the champion stats read it.
    records = {}
    for name, cdragon in raw.pets.items():
        stats = champion_stats(cdragon)
        records[name] = PetRecord(**{field: stats[field] for field in PetRecord.__fields__})
    return records


def missiles(cdragon: dict) -> dict[str, Missile]:
    """Every spell object with a missile, except copies of the basic attack's (BasicAttack2, CritAttack, ...),
    which `missile_speed` covers. Special attacks stay: Jinx's rockets fly slower than her bullets."""
    found = {}
    for record in cdragon.values():
        if isinstance(record, dict) and record.get("mSpell", {}).get("mMissileSpec", {}).get("movementComponent"):
            found[record["mScriptName"]] = _missile(record["mSpell"])
    attack = _attack_spell(cdragon, _character_record(cdragon)).get("mSpell")
    if attack and attack.get("mMissileSpec", {}).get("movementComponent"):
        basic = _missile(attack)
        found = {name: missile for name, missile in found.items() if missile != basic}
    return found


def _missile(spell: dict) -> Missile:
    movement = spell["mMissileSpec"]["movementComponent"]
    numbers = {name: round(value, 3) for name, value in movement.items() if isinstance(value, float)}
    missile = Missile(
        movement=movement.get("__type", ""), speed=numbers.get("mSpeed", numbers.get("mInitialSpeed", 0.0)),
        acceleration=numbers.get("mAcceleration", 0.0), min_speed=numbers.get("mMinSpeed", 0.0),
        max_speed=numbers.get("mMaxSpeed", 0.0), travel_time=numbers.get("mTravelTime"),
        range=round((spell.get("castRange") or [0.0])[0], 3), width=spell.get("mLineWidth", 0.0))
    if missile.movement not in Missile.SIMULATED:
        missile.other = numbers
    return missile


def _attack_windup(attack: dict) -> float:
    # Riot's base is 30 % of the attack time, shifted per champion; a few give cast and total time instead (Vladimir).
    # An offset of 0 is left out like every default (Alistar, Volibear: 0 in the wiki).
    if "mAttackCastTime" in attack:
        return attack["mAttackCastTime"] / attack["mAttackTotalTime"]
    return 0.3 + attack.get("mAttackDelayCastOffsetPercent", 0.0)


def _missile_speed(cdragon: dict, record: dict) -> float:
    # Only the missile's movement component is real; the spell's `missileSpeed` is outdated (Veigar 1100 instead of 1500)
    # and set on attacks without a missile too (Riven, Thresh). No missile spec = the attack hits at once.
    # Accelerating missiles start at their initial speed, which is what the wiki lists (Aurelion Sol, Ivern).
    movement = _attack_spell(cdragon, record).get("mSpell", {}).get("mMissileSpec", {}).get("movementComponent", {})
    return movement.get("mSpeed", movement.get("mInitialSpeed", 0.0))


def _range_type(cdragon: dict, record: dict) -> RangeType:
    # Form champions (Elise, Gnar, Jayce, Kayle, Nidalee) list both; the record holds one form, which its attack tells.
    identities = record.get("purchaseIdentities", ["Melee"])
    if len(identities) == 1:
        return RangeType(identities[0])
    return RangeType.RANGED if _missile_speed(cdragon, record) else RangeType.MELEE


def _attack_spell(cdragon: dict, record: dict) -> dict:
    # Riot names the attack only when it isn't the default; the game hashes names in lower case (FiddleSticksBasicAttack).
    name = record.get("basicAttack", {}).get("mAttackName", f"{record['mCharacterName']}BasicAttack").lower()
    return next((r for r in cdragon.values() if isinstance(r, dict) and r.get("mScriptName", "").lower() == name), {})


def _character_record(cdragon: dict) -> dict:
    return next(r for r in cdragon.values() if isinstance(r, dict) and r.get("__type") == "CharacterRecord")


def apply_loader_part(champion: NewChampion, spells: dict[str, LoadedSpell]) -> None:
    """Overwrites what the loader owns; rules, buffs, stages and formula fields stay as they are."""
    containers = dict(slot_containers(champion))
    for slot, spell in spells.items():
        container = containers[slot]
        container.name = spell.name or container.name
        container.values = spell.values.values
        container.tooltip, container.tooltip_strings = spell.tooltip, spell.tooltip_strings
        if isinstance(container, Ability):
            container.dash_hint = spell.dash_hint


def add_missing_values(champion: NewChampion, spells: dict[str, LoadedSpell]) -> None:
    """Adds the values that resolve only now that an extra ability holds the spell they read (Elise R's reference
    to her spider E). Existing values stay; replacing them is the next load's job, with the patch's diff."""
    for slot, container in slot_containers(champion):
        if slot in spells:
            container.values |= {name: formula for name, formula in spells[slot].values.values.items()
                                 if name not in container.values}


def slot_containers(champion: NewChampion) -> list[tuple[str, Ability | Passive]]:
    """The passive, Q/W/E/R and the extra abilities under their slots x1, x2, … (ActionType)."""
    extras = list(zip(extra_slots(champion), champion.extra_abilities))
    return [(slot, getattr(champion, slot)) for slot in ("passive",) + SLOTS] + extras


def extra_slots(champion: NewChampion) -> list[str]:
    return [f"x{index}" for index in range(1, len(champion.extra_abilities) + 1)]


def initial_structure(ability: Ability, values: dict[str, str]) -> None:
    """A newly loaded ability starts with the defaults that fit almost every ability; afterwards they are hand-owned."""
    ability.cost = "mana"
    ability.cooldown = DEFAULT_COOLDOWN
    if "maxAmmo" in values:
        ability.charges = "maxAmmo"
        ability.recharge = "ammoRechargeTime"
