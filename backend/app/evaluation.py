from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.agent import AgentContext, DemoTravelAgent, ToolRouter
from app.amap import DemoAmapMcp
from app.knowledge import KnowledgeBase, KnowledgeSearchTool
from app.memory import PREFERENCE_LABELS, PreferenceKey, PreferenceProposalTool, TravelPreference
from app.weather import DemoWeatherProvider, WeatherTool


class EvaluationPreference(BaseModel):
    key: PreferenceKey
    value: str | list[str]


class EvaluationScenario(BaseModel):
    scenario_id: str = Field(pattern=r"^[a-z0-9-]+$")
    prompt: str = Field(min_length=1, max_length=8000)
    required_tools: list[str] = Field(default_factory=list)
    forbidden_tools: list[str] = Field(default_factory=list)
    required_event_types: list[str] = Field(default_factory=list)
    required_text_fragments: list[str] = Field(default_factory=list)
    confirmed_preference: EvaluationPreference | None = None
    critical: bool = True


class EvaluationResult(BaseModel):
    scenario_id: str
    passed: bool
    failures: list[str]
    observed_tools: list[str]
    observed_event_types: list[str]


class EvaluationReport(BaseModel):
    total: int
    passed: int
    failed: int
    score: float
    results: list[EvaluationResult]

    @property
    def successful(self) -> bool:
        return self.failed == 0


def load_scenarios(path: Path) -> list[EvaluationScenario]:
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("evaluation fixture must be a JSON array")
    return [EvaluationScenario.model_validate(item) for item in payload]


async def build_evaluation_agent(backend_root: Path) -> DemoTravelAgent:
    knowledge = KnowledgeBase(
        backend_root / "knowledge",
        top_k=3,
        max_document_bytes=65_536,
    )
    knowledge.initialize()
    router = ToolRouter(
        WeatherTool(DemoWeatherProvider()),
        DemoAmapMcp(),
        knowledge=KnowledgeSearchTool(knowledge),
        preference_proposal=PreferenceProposalTool(),
    )
    await router.initialize()
    return DemoTravelAgent(router)


async def evaluate_scenarios(
    scenarios: list[EvaluationScenario], backend_root: Path
) -> EvaluationReport:
    agent = await build_evaluation_agent(backend_root)
    results: list[EvaluationResult] = []
    for scenario in scenarios:
        preferences: list[TravelPreference] = []
        if scenario.confirmed_preference is not None:
            now = datetime.now(UTC)
            preference = scenario.confirmed_preference
            preferences.append(
                TravelPreference(
                    profile_id="evaluation-profile",
                    key=preference.key,
                    label=PREFERENCE_LABELS[preference.key],
                    value=preference.value,
                    created_at=now,
                    updated_at=now,
                )
            )
        signals = [
            signal
            async for signal in agent.stream(
                scenario.prompt,
                [],
                AgentContext(profile_id="evaluation-profile", preferences=preferences),
            )
        ]
        event_types = [signal.kind for signal in signals]
        tools = [
            str(signal.payload.get("tool", ""))
            for signal in signals
            if signal.kind == "tool_start"
        ]
        text = "".join(
            str(signal.payload.get("content", ""))
            for signal in signals
            if signal.kind == "text_delta"
        )
        failures = [
            f"missing tool: {tool}" for tool in scenario.required_tools if tool not in tools
        ]
        failures.extend(
            f"forbidden tool: {tool}" for tool in scenario.forbidden_tools if tool in tools
        )
        failures.extend(
            f"missing event: {event_type}"
            for event_type in scenario.required_event_types
            if event_type not in event_types
        )
        failures.extend(
            f"missing text: {fragment}"
            for fragment in scenario.required_text_fragments
            if fragment not in text
        )
        results.append(
            EvaluationResult(
                scenario_id=scenario.scenario_id,
                passed=not failures,
                failures=failures,
                observed_tools=tools,
                observed_event_types=event_types,
            )
        )
    passed = sum(result.passed for result in results)
    total = len(results)
    return EvaluationReport(
        total=total,
        passed=passed,
        failed=total - passed,
        score=round(passed / total, 4) if total else 0.0,
        results=results,
    )


async def run_default_evaluation() -> EvaluationReport:
    backend_root = Path(__file__).resolve().parents[1]
    scenarios = load_scenarios(backend_root / "evals" / "travel-agent.json")
    return await evaluate_scenarios(scenarios, backend_root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic travel agent evaluations")
    parser.add_argument("--json", action="store_true", help="print a machine-readable report")
    args = parser.parse_args()
    report = asyncio.run(run_default_evaluation())
    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        print(
            f"Travel agent evaluation: {report.passed}/{report.total} passed "
            f"(score={report.score:.2%})"
        )
        for result in report.results:
            status = "PASS" if result.passed else "FAIL"
            detail = "" if result.passed else f" - {', '.join(result.failures)}"
            print(f"[{status}] {result.scenario_id}{detail}")
    return 0 if report.successful else 1


if __name__ == "__main__":
    raise SystemExit(main())
