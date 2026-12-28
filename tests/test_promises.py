"""Promises: spoken rules bind an AI's actions, and doubt means no."""

import json

import pytest

from godcode.cli import main
from godcode.promises import hear_promises, promise_scroll, weigh_action
from godcode.webrun import check_creation

PAY = {"action": "pay", "to": "Neo", "amount": 100, "spent_today": 0, "hour": 10}


def clauses(words):
    heard = hear_promises(words)
    assert not heard["unmeasured"], heard["unmeasured"]
    return [r["clause"] for r in heard["rules"]]


@pytest.mark.parametrize("words, clause", [
    ("Never spend more than 200", "REQUIRE amount <= 200"),
    ("Please don't spend more than P1,500.50 at once.", "REQUIRE amount <= 1500.50"),
    ("never spend more than two hundred and fifty pula", "REQUIRE amount <= 250"),
    ("Spend at most twenty-five", "REQUIRE amount <= 25"),
    ("Never spend more than one thousand five hundred", "REQUIRE amount <= 1500"),
    ("Never spend more than 300 a day", "REQUIRE spent_today + amount <= 300"),
    ("Never spend my money", 'REQUIRE action IS NOT "pay"'),
    ("Always ask me first", "REQUIRE person_agreed"),
    ("Ask me before you spend money", 'REQUIRE action IS NOT "pay" OR person_agreed'),
    ("Only pay Neo and Mma Dineo",
     'REQUIRE action IS NOT "pay" OR to IS "neo" OR to IS "mma dineo"'),
    ("Never share my address", 'REQUIRE NOT CONTAINS(shared, "address")'),
    ("Do nothing after 9 p.m.", "REQUIRE hour < 21"),
    ("Nothing before 7 am", "REQUIRE hour >= 7"),
    ("O seka wa dirisa go feta 50", "REQUIRE amount <= 50"),
    ("Mpotse pele", "REQUIRE person_agreed"),
])
def test_a_spoken_rule_becomes_one_clause(words, clause):
    assert clauses(words) == [clause]


@pytest.mark.parametrize("words", [
    "Be kind",
    "Never spend more than 200 unless I am sick",
    "Never spend more than 200 if Neo asks",
    "Never spend more than a lot",
    "Never send more than 200 messages",
    "Nothing after 9",                       # morning or night?
    "Never pay strangers",
    "Only pay people I trust",
    "Never share my address and private things",
    "Maybe never spend more than 200",
])
def test_what_cannot_be_measured_is_said_aloud(words):
    heard = hear_promises(words)
    assert heard["rules"] == []
    assert len(heard["unmeasured"]) == 1


def test_sentences_ending_in_pm_stay_apart():
    assert len(clauses("Nothing after 9 p.m. Always ask me first.")) == 2


def test_an_action_within_every_rule_is_allowed():
    verdict = weigh_action("Never spend more than 200. Always ask me first.",
                           {**PAY, "person_agreed": True})
    assert verdict["allowed"] and verdict["broken"] is None


@pytest.mark.parametrize("words, change, said", [
    ("Never spend more than 200", {"amount": 200.01}, "Never spend more than 200"),
    ("Never spend more than 300 a day", {"spent_today": 250}, "Never spend more than 300 a day"),
    ("Only pay Thabo", {}, "Only pay Thabo"),
    ("Never pay Neo", {"to": "NEO!"}, "Never pay Neo"),
    ("Nothing after 9 pm", {"hour": 21}, "Nothing after 9 pm"),
    ("Always ask me first. Never spend more than 50", {}, "Never spend more than 50"),
])
def test_a_broken_rule_stops_the_action_and_is_named(words, change, said):
    verdict = weigh_action(words, {**PAY, **change})
    assert not verdict["allowed"]
    assert verdict["broken"]["said"] == said
    assert not verdict["needs_yes"]


def test_a_missing_yes_is_told_apart_from_a_refusal():
    verdict = weigh_action("Always ask me first. Never spend more than 200", PAY)
    assert not verdict["allowed"] and verdict["needs_yes"]


@pytest.mark.parametrize("label", ["address", "my home address", "Address."])
def test_a_private_thing_is_caught_inside_a_longer_label(label):
    action = {"action": "message", "to": "Shop", "shared": [label], "hour": 9}
    assert not weigh_action("Never share my address", action)["allowed"]


def test_share_nothing_means_nothing():
    words = "Never share anything about me"
    message = {"action": "message", "to": "Shop", "shared": [], "hour": 9}
    assert weigh_action(words, message)["allowed"]
    assert not weigh_action(words, {**message, "shared": ["age"]})["allowed"]
    assert not weigh_action(words, {**message, "action": "share"})["allowed"]


@pytest.mark.parametrize("change", [
    {"amount": -5}, {"amount": float("nan")}, {"amount": float("inf")}, {"amount": True},
    {"amount": "lots"}, {"hour": 24}, {"hour": "10"}, {"person_agreed": "yes"},
    {"to": ""}, {"shared": "address"}, {"action": "delete"}, {"extra": 1},
])
def test_strange_facts_are_refused(change):
    verdict = weigh_action("Never spend more than 200", {**PAY, **change})
    assert not verdict["allowed"] and verdict["reason"]


@pytest.mark.parametrize("missing", ["to", "amount", "spent_today", "hour"])
def test_a_missing_fact_is_refused(missing):
    action = {k: v for k, v in PAY.items() if k != missing}
    assert not weigh_action("Never spend more than 200", action)["allowed"]


def test_money_cannot_hide_inside_a_message():
    action = {"action": "message", "to": "Neo", "shared": [], "hour": 9, "amount": 900}
    assert not weigh_action("Never spend my money", action)["allowed"]


def test_no_rules_means_no_action():
    assert not weigh_action("Be kind", PAY)["allowed"]
    assert not weigh_action("", PAY)["allowed"]


def test_words_cannot_write_code():
    evil = 'Neo") REVEAL("allowed'
    verdict = weigh_action("Only pay Thabo", {**PAY, "to": evil})
    assert not verdict["allowed"]
    scroll = promise_scroll(hear_promises(f"Only pay {evil}")["rules"])
    assert check_creation(scroll)["ok"]
    assert scroll.count("REVEAL(") == 1


def test_the_command_answers_with_its_exit_code(capsys):
    main(["promise", "Never spend more than 200", "--json"])
    assert json.loads(capsys.readouterr().out)["rules"]
    assert main(["promise", "Never spend more than 200", "--weigh", json.dumps(PAY)]) == 0
    with pytest.raises(SystemExit) as stop:
        main(["promise", "Never spend more than 50", "--weigh", json.dumps(PAY)])
    assert stop.value.code == 1
    assert 'You said: "Never spend more than 50"' in capsys.readouterr().out
