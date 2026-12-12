from src.server.loader.included_texts import included_keys, tooltip_strings, with_included


STRINGS = {
    "spell_dariusr_name": "Noxian Guillotine",
    "spell_khazixq_tooltip": "{{Spell_KhazixQ_Tooltip_@IsEvolved@}}",
    "spell_khazixq_tooltip_0": "slashes, see {{ Item_Keyword_OnHit }}",
    "spell_khazixq_tooltip_1": "evolved",
    "item_keyword_onhit": "On-hit",
    "unrelated": "text",
}


def test_an_include_names_its_key_in_any_case():
    assert included_keys(["killed by {{Spell_DariusR_Name}}"], STRINGS) == {"spell_dariusr_name"}


def test_a_variant_picked_at_runtime_takes_all_variants_and_what_they_include():
    assert included_keys(["{{Spell_KhazixQ_Tooltip_@IsEvolved@}}"], STRINGS) == {
        "spell_khazixq_tooltip_0", "spell_khazixq_tooltip_1", "item_keyword_onhit"}


def test_an_unknown_include_is_left_out():
    assert tooltip_strings("{{ Item_Cooldown }} @Cooldown@", STRINGS) == {}


def test_the_raw_selection_keeps_its_entries_and_adds_the_included_ones():
    selected = {"spell_khazixq_tooltip": STRINGS["spell_khazixq_tooltip"]}

    assert set(with_included(selected, STRINGS)) == {"spell_khazixq_tooltip", "spell_khazixq_tooltip_0",
                                                     "spell_khazixq_tooltip_1", "item_keyword_onhit"}
