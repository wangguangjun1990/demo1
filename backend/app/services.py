from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openai import AsyncOpenAI

from app.agent import (
    DemoTravelAgent,
    LangGraphTravelAgent,
    LegacyOpenAITravelAgent,
    ToolExecutionPolicy,
    ToolRouter,
    TravelAgent,
)
from app.amap import AmapMcpClient, DemoAmapMcp
from app.approvals import ToolApprovalManager
from app.config import Settings
from app.conversations import SQLiteConversationRepository
from app.knowledge import KnowledgeBase, KnowledgeSearchTool
from app.memory import PreferenceProposalTool, PreferenceRepository
from app.skills import SkillLoader
from app.weather import (
    DemoWeatherProvider,
    OpenMeteoWeatherProvider,
    RandomWeatherProvider,
    WeatherProvider,
    WeatherTool,
)


@dataclass
class Readiness:
    checks: dict[str, str] = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return all(value == "ready" for value in self.checks.values())


@dataclass
class AppServices:
    settings: Settings
    conversations: SQLiteConversationRepository
    agent: TravelAgent
    router: ToolRouter
    preferences: PreferenceRepository
    knowledge: KnowledgeBase
    tool_approvals: ToolApprovalManager
    readiness: Readiness


async def build_services(settings: Settings, backend_root: Path) -> AppServices:
    readiness = Readiness()
    issues = settings.validate_runtime()
    readiness.checks["configuration"] = "ready" if not issues else "not_ready"
    if issues:
        raise RuntimeError("invalid runtime configuration: " + "; ".join(issues))

    try:
        skill = SkillLoader(backend_root / "skills" / "trip-planner" / "SKILL.md").load()
        readiness.checks["skill"] = "ready"
    except RuntimeError:
        readiness.checks["skill"] = "not_ready"
        raise

    preference_path = settings.preference_db_path
    if not preference_path.is_absolute():
        preference_path = backend_root / preference_path
    preferences = PreferenceRepository(preference_path)
    try:
        await preferences.initialize()
        readiness.checks["preference_memory"] = "ready"
    except (OSError, RuntimeError):
        readiness.checks["preference_memory"] = "not_ready"
        raise

    knowledge_path = settings.knowledge_dir
    if not knowledge_path.is_absolute():
        knowledge_path = backend_root / knowledge_path
    knowledge = KnowledgeBase(
        knowledge_path,
        top_k=settings.knowledge_top_k,
        max_document_bytes=settings.knowledge_max_document_bytes,
    )
    try:
        knowledge.initialize()
        readiness.checks["knowledge"] = "ready"
    except RuntimeError:
        readiness.checks["knowledge"] = "not_ready"
        raise

    weather_provider: WeatherProvider
    if settings.demo_mode:
        weather_provider = DemoWeatherProvider()
    elif settings.weather_provider == "random":
        weather_provider = RandomWeatherProvider()
    else:
        weather_provider = OpenMeteoWeatherProvider(settings.provider_timeout_seconds)
    weather = WeatherTool(weather_provider)
    amap = (
        DemoAmapMcp()
        if settings.demo_mode
        else AmapMcpClient(
            url=settings.amap_mcp_url or "",
            timeout_seconds=settings.provider_timeout_seconds,
        )
    )
    router = ToolRouter(
        weather,
        amap,
        knowledge=KnowledgeSearchTool(knowledge),
        preference_proposal=PreferenceProposalTool(),
        policy=ToolExecutionPolicy(
            timeout_seconds=settings.tool_timeout_seconds,
            max_attempts=settings.tool_max_attempts,
            concurrency_limit=settings.tool_concurrency_limit,
            retry_delay_seconds=settings.tool_retry_delay_seconds,
        ),
    )
    try:
        await router.initialize()
        readiness.checks["amap_mcp"] = "ready"
    except RuntimeError:
        readiness.checks["amap_mcp"] = "not_ready"
        if not settings.demo_mode:
            raise

    if settings.demo_mode:
        agent: TravelAgent = DemoTravelAgent(router)
        readiness.checks["model"] = "ready"
    else:
        assert settings.openai_api_key is not None
        client = AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            timeout=settings.provider_timeout_seconds,
        )
        agent_type = (
            LangGraphTravelAgent
            if settings.agent_orchestrator == "langgraph"
            else LegacyOpenAITravelAgent
        )
        openai_agent = agent_type(
            client=client,
            router=router,
            skill=skill,
            model=settings.openai_model,
            max_iterations=settings.max_agent_iterations,
        )
        try:
            await openai_agent.verify_access()
            readiness.checks["model"] = "ready"
        except Exception:
            readiness.checks["model"] = "not_ready"
            raise RuntimeError("configured OpenAI model is unavailable") from None
        agent = openai_agent

    readiness.checks["weather"] = "ready"
    runtime_path = settings.runtime_db_path
    if not runtime_path.is_absolute():
        runtime_path = backend_root / runtime_path
    conversations = SQLiteConversationRepository(
        runtime_path,
        ttl_seconds=settings.conversation_ttl_seconds,
        max_messages=settings.max_history_messages,
    )
    try:
        await conversations.initialize()
        readiness.checks["runtime_storage"] = "ready"
    except (OSError, RuntimeError):
        readiness.checks["runtime_storage"] = "not_ready"
        raise
    return AppServices(
        settings,
        conversations,
        agent,
        router,
        preferences,
        knowledge,
        ToolApprovalManager(),
        readiness,
    )
