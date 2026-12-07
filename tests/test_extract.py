import pytest

from duka.extract import Extractor, parse_text, refine


def lines(text):
    return [(line.text, line.quantity) for line in parse_text(text).lines]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("unga ya jogoo 2kg 3", [("unga ya jogoo 2kg", 3)]),
        ("3 sukari mumias 2kg", [("sukari mumias 2kg", 3)]),
        ("Fresh Fri 3 lita x4", [("Fresh Fri 3L", 4)]),
        ("OMO 1KG X 12", [("OMO 1kg", 12)]),
        ("10 x Jogoo unga 2kg", [("Jogoo unga 2kg", 10)]),
        ("Please send 5 packets of kimbo 1kg", [("kimbo 1kg", 5)]),
        ("mumias sugar 2kg - 10 bags", [("mumias sugar 2kg", 10)]),
        ("sukari mumias kilo mbili tatu", [("sukari mumias 2kg", 3)]),
        ("maziwa ya brookside nusu lita 6", [("maziwa ya brookside 500ml", 6)]),
        ("rosy toilet paper 4 roll 3", [("rosy toilet paper 4 roll", 3)]),
        ("ketepa 250", [("ketepa 250", None)]),
        ("wanted: santa lucia spaghetti 400g, 6 pcs", [("santa lucia spaghetti 400g", 6)]),
        ("jogoo 2kg unga, 5", [("jogoo 2kg unga", 5)]),
    ],
)
def test_single_line_parsing(text, expected):
    assert lines(text) == expected


def test_swahili_multi_item_message():
    text = "Habari, nataka unga ya Jogoo 2kg paketi tatu na sukari ya Mumias 2kg mbili"
    assert lines(text) == [("unga ya Jogoo 2kg", 3), ("sukari ya Mumias 2kg", 2)]


def test_numbered_list_with_dash_quantities():
    text = "1. Omo 1kg - 5\n2. Geisha soap - 12\n3. Ketepa pride 250g - 4"
    assert lines(text) == [("Omo 1kg", 5), ("Geisha soap", 12), ("Ketepa pride 250g", 4)]


def test_two_numbers_in_one_segment_are_not_guessed():
    assert lines("sukari 2 3") == [("sukari 2 3", None)]


def test_size_tokens_are_never_quantities():
    assert lines("omo 500g") == [("omo 500g", None)]
    assert lines("elianto lita mbili") == [("elianto 2L", None)]


def test_usual_intent_variants():
    assert parse_text("send the usual").intent == "usual"
    assert parse_text("Kama kawaida tafadhali").intent == "usual"
    assert parse_text("send the usual").lines == ()


def test_usual_with_extra_items():
    extraction = parse_text("the usual plus 2 omo 1kg")
    assert extraction.intent == "usual"
    assert [(line.text, line.quantity) for line in extraction.lines] == [("omo 1kg", 2)]


def test_chatter_has_no_lines():
    extraction = parse_text("Habari za asubuhi")
    assert extraction.intent == "other"
    assert extraction.lines == ()
    assert parse_text("hi").intent == "other"


def test_order_intent_and_segment_are_kept():
    extraction = parse_text("send blue band 500g")
    assert extraction.intent == "order"
    assert extraction.lines[0].segment == "send blue band 500g"
    assert extraction.lines[0].quantity is None


def entity(text, start, score=0.9, label="product"):
    return {"text": text, "label": label, "score": score, "start": start, "end": start + len(text)}


def test_refine_keeps_size_tokens_the_model_dropped():
    assert refine("unga ya jogoo 2kg sana", [entity("unga ya jogoo", 0)], 0.3) == "unga ya jogoo 2kg"


def test_refine_ignores_low_score_and_other_labels():
    text = "unga ya jogoo 2kg"
    assert refine(text, [entity("jogoo", 8, score=0.1)], 0.3) == text
    assert refine(text, [entity("jogoo", 8, label="person")], 0.3) == text
    assert refine(text, [], 0.3) == text


def test_refine_deduplicates_repeated_spans():
    entities = [entity("omo", 0), entity("omo", 0)]
    assert refine("omo 1kg", entities, 0.3) == "omo 1kg"


def test_extractor_without_ner_makes_no_sie_calls(sie, settings):
    extraction = Extractor(sie, settings).extract("omo 1kg 5")
    assert extraction.lines[0].quantity == 5
    assert sie.calls == []


def test_extractor_with_ner_refines_each_line(sie, settings):
    extraction = Extractor(sie, settings, use_ner=True).extract("unga ya jogoo 2kg 3 tafadhali")
    assert [line.text for line in extraction.lines] == ["unga ya jogoo 2kg"]
    assert sie.calls == [("extract", 1)]


def test_extractor_skips_ner_when_no_lines(sie, settings):
    Extractor(sie, settings, use_ner=True).extract("Habari za asubuhi")
    assert sie.calls == []
