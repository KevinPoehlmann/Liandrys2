import pytest

from src.server.loader.patch_notes import wikitext_to_text
from src.server.loader.wiki_text import (blocked_by_spell_shields, data_texts, notes_texts, template_texts, wiki_texts,
                                         wikitext_to_lines)
from src.server.models.champion import WikiTemplate
from src.server.models.raw_source import RawSource, WikiText

DATA_TEMPLATE = """{{{{{1<noinclude>|Ability data</noinclude>}}}|Baleful Strike|{{{2|}}}
|skill        = Q
|description  = {{sbc|Active:}} '''Veigar''' blasts a dark bolt that deals {{as|magic damage}}.
|leveling     = {{st|Magic Damage|{{ap|80 to 240}} {{as|(+ {{ap|50 to 70}}% AP)}}}}
|description2 = If this kills an enemy, it generates 1 stack.
|cooldown     = {{ap|6 to 4}}
|grounded     =
|notes        =
* Killing two champions grants {{tt|{{as|+14 AP}}|+12 and +2}}.
**If the first target was killed, the second hit may deal 1 damage more.
{{Effect at cast time end}}
}}"""

ARTICLE = """'''Flash''' is a summoner spell.

== Notes ==
* '''Flash''' cannot be used while {{tip|root|rooted}}.<ref>a source</ref>
=== Bugs ===
* Sometimes it fails.
== Trivia ==
* Not a note."""


def test_a_data_template_gives_its_descriptions_leveling_and_notes_in_order():
    assert template_texts(DATA_TEMPLATE) == [
        WikiText(label="Description", text="Active: Veigar blasts a dark bolt that deals magic damage."),
        WikiText(label="Leveling", text="Magic Damage: 80 to 240 (+ 50 to 70% AP)"),
        WikiText(label="Description 2", text="If this kills an enemy, it generates 1 stack."),
        WikiText(label="Notes", text="• Killing two champions grants +14 AP (+12 and +2).\n"
                                     "  • If the first target was killed, the second hit may deal 1 damage more."),
    ]


def test_a_data_templates_classification_and_counters_become_one_text():
    template = """{{Ability data|Primordial Burst
|targeting    = Unit
|affects      = Enemies
|damagetype   = Magic
|spellshield  = True
|spelleffects = spellaoe
|projectile   = False
|grounded     =
|callforhelp  = True
}}"""
    assert template_texts(template) == [WikiText(
        label="Classification",
        text="Targeting: Unit · Affects: Enemies\nDamage: Area damage, Magic\n"
             "Blocked by spell shields: yes · Projectile: no · Draws minion aggro: yes")]


@pytest.mark.parametrize("cast_time, text", [
    ("{{fd|0.25}}", "Cast time: 0.25"),
    ("{{dv|{{tt|{{fd|0.25}}|Initial cast}}|{{tt|None|Recast}}}}", "Cast time: 0.25 (Initial cast) / None (Recast)"),
    ("{{pp|0.25 to 0.175 for 4|1;6;11;16|round=3}}", "Cast time: 0.25 to 0.175 (based on level)"),
])
def test_the_cast_time_keeps_every_case_with_its_explanation(cast_time, text):
    assert template_texts(f"{{{{Ability data|Test\n|cast time    = {cast_time}\n}}}}") == [
        WikiText(label="Classification", text=text)]


def test_the_cooldown_start_stands_next_to_the_cast_time():
    template = """{{Ability data|The Darkin Blade
|cast time    = none
|cdstart      = Cooldown starts on first cast and restarts on each successive recast
}}"""
    assert template_texts(template) == [WikiText(
        label="Classification",
        text="Cast time: none · Cooldown starts: Cooldown starts on first cast and restarts on each successive recast")]


@pytest.mark.parametrize("value, blocked", [("True", True), ("true", True), ("False", False), ("Special", False), ("", False)])
def test_only_a_plain_true_makes_an_ability_blocked_by_spell_shields(value, blocked):
    assert blocked_by_spell_shields(f"{{{{Ability data|Baleful Strike\n|spellshield  = {value}\n|projectile   = True\n}}}}") == blocked


def test_an_ability_without_the_field_is_not_blocked_by_spell_shields():
    assert not blocked_by_spell_shields("{{Ability data|Baleful Strike\n|projectile   = True\n}}")


def test_an_article_gives_its_notes_section_with_subsections():
    assert notes_texts(ARTICLE) == [WikiText(label="Notes", text="• Flash cannot be used while rooted.\nBugs\n"
                                                                  "• Sometimes it fails.")]
    assert notes_texts("No notes here.") == []


def test_wiki_data_gives_an_items_effects_and_a_summoner_spells_effect():
    item = {"effects": {"pass": {"name": "Spellblade", "description": "Next attack deals {{as|magic damage}}."},
                        "act": {"description": "Heal."}, "pass2": {"name": "Empty", "description": ""}}}
    assert data_texts(item) == [WikiText(label="Passive: Spellblade", text="Next attack deals magic damage."),
                                WikiText(label="Active", text="Heal.")]
    assert data_texts({"effect": "[[Blink]]s your [[champion]]."}) == [WikiText(label="Effect", text="Blinks your champion.")]


def test_a_recasts_template_is_labeled_with_its_name():
    own = WikiTemplate(title="Template:Data Sylas/Abscond", revision_id=1, text="|description = Dash.\n}}")
    recast = WikiTemplate(title="Template:Data Sylas/Abduct", revision_id=1, text="|description = Pull.\n}}")

    assert wiki_texts(RawSource(wiki=[own, recast])) == [WikiText(label="Description", text="Dash."),
                                                         WikiText(label="Abduct: Description", text="Pull.")]


def test_a_followers_name_with_a_slash_stays_whole():
    own = WikiTemplate(title="Template:Data Elise/Neurotoxin", revision_id=1, text="|description = Bite.\n}}")
    form = WikiTemplate(title="Template:Data Elise/Spider Form / Human Form", revision_id=1,
                        text="|description = Transform.\n}}")

    assert wiki_texts(RawSource(wiki=[own, form]))[1] == WikiText(label="Spider Form / Human Form: Description",
                                                                   text="Transform.")


def test_a_per_level_value_keeps_its_formula():
    pp = "{{pp|type=his '''missing''' health|key=%|0 to 100 for 11|key1=%|0 to 60|formula=1% per 0.6% of '''Sylas'''' missing health}}"

    assert wikitext_to_lines(f"Heals {pp}.") == ("Heals 0% to 100% (based on his missing health: "
                                                 "1% per 0.6% of Sylas' missing health).")


def test_a_hover_text_stays_in_parentheses_but_not_in_patch_notes():
    assert wikitext_to_lines("{{tt|950|Maximum range at center}}") == "950 (Maximum range at center)"
    assert wikitext_to_text("{{tt|950|Maximum range at center}}") == "950"


def test_html_line_breaks_and_lists_become_lines():
    assert wikitext_to_lines("A<br>B<ul><li>C</li><li>D</li></ul>E<!-- hidden -->") == "A\nB\n• C\n• D\nE"


def test_a_stat_line_keeps_its_value_in_patch_notes_too():
    assert wikitext_to_text("{{st|Magic Damage|{{ap|80 to 240}}}}") == "Magic Damage: 80 to 240"
