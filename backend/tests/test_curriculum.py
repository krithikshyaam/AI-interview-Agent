"""Curriculum loading and mission -> day mapping."""

from __future__ import annotations

from app.curriculum.mapper import map_mission, objectives_for, resolved_title
from app.models.candidate import Mission


def test_all_31_days_load(curriculum):
    assert len(curriculum.by_day) == 31
    assert curriculum.all_days == list(range(1, 32))


def test_module_ranges_expand(curriculum):
    # modules[].days is an inclusive [start, end] range, not an enumeration.
    assert curriculum.module_title(7) == "Embeddings & Vector Search"
    assert curriculum.module_title(9) == "Embeddings & Vector Search"
    assert curriculum.module_title(13) == "LLM Core, Prompting & Fine-Tuning"
    assert curriculum.module_title(31) == "Production & Capstone"
    # Every day belongs to exactly one module.
    assert all(curriculum.module_title(d) for d in curriculum.all_days)


def test_mission_maps_to_day_number(curriculum):
    mission = Mission(day=10, title="Retrieval & Matching Engine", passed=True)
    entry = map_mission(mission, curriculum)

    assert entry is not None
    assert entry.day == 10
    assert entry.type == "SHIP_IT"


def test_curriculum_title_overrides_drifted_mission_title(curriculum):
    # Mission labels in candidates.json do not match the curriculum exactly.
    drifted = [
        (10, "Retrieval & Matching Engine", "The Retrieval & Matching Engine"),
        (13, "Function Calling & Structured Outputs",
             "Advanced Prompting: Function Calling & Structured Outputs"),
        (21, "LangChain Agents", "Agentic Frameworks: LangChain Agents & Tool Use"),
        (18, "Streaming Responses", "Full-Stack Integration & Streaming Responses"),
    ]
    for day, mission_title, curriculum_title in drifted:
        assert resolved_title(Mission(day=day, title=mission_title), curriculum) == curriculum_title


def test_unknown_day_is_handled(curriculum):
    assert map_mission(Mission(day=99), curriculum) is None
    assert resolved_title(Mission(day=99, title="Ghost Day"), curriculum) == "Ghost Day"
    assert objectives_for(99, curriculum) == []


def test_objectives_are_available_for_question_grounding(curriculum):
    objectives = objectives_for(10, curriculum)
    assert any("router" in o.lower() for o in objectives)
