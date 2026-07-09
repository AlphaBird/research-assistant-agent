import logging
import uuid
from collections.abc import Callable

from agents.lead import LeadAgent
from llm_client import llm_session
from orchestrator.router import classify
from schemas.models import ResearchSessionState, TraceEvent, WorkflowPhase

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[TraceEvent], None]


class Orchestrator:
    def __init__(self):
        self.lead_agent = LeadAgent()

    def run(
        self,
        session_id: str,
        message: str,
        conversation: list[dict],
        on_progress: ProgressCallback | None = None,
    ) -> ResearchSessionState:
        state = ResearchSessionState(
            session_id=session_id,
            user_query=message,
            conversation=conversation,
        )

        with llm_session():
            route = classify(message, conversation)
            state.route = route
            state.phase = WorkflowPhase.ROUTE

            route_event = TraceEvent(
                step_index=0,
                agent_name="Router",
                phase=WorkflowPhase.ROUTE,
                summary=f"{route.mode.value}: {route.summary or message[:40]}",
                detail={"mode": route.mode.value, "queries": route.search_queries},
            )
            state.trace.append(route_event)
            if on_progress:
                on_progress(route_event)

            state = self.lead_agent.run(state, on_progress)

        return state

    @staticmethod
    def new_session_id() -> str:
        return str(uuid.uuid4())
