from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.deps import TenantContext, get_tenant_context

router = APIRouter(prefix="/copilot", tags=["copilot"])


class CopilotQuery(BaseModel):
    query: str = Field(min_length=1, max_length=2000)


class CopilotAnswer(BaseModel):
    answer: str


@router.post("/query", response_model=CopilotAnswer)
def copilot_query(
    payload: CopilotQuery,
    ctx: TenantContext = Depends(get_tenant_context),
):
    # Day 23 stub: echo the query so the frontend chat can be wired end to end.
    # The real planner/graph logic arrives in Phase 6.
    return CopilotAnswer(answer=f"You said: {payload.query}")
