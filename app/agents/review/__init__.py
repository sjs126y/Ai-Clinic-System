"""处方审核策略注册"""

from app.agents.review.adapter import ReviewAdapter
from app.config import settings

# 当前使用的审核策略（单例，模式由 AGENT_MODE 环境变量控制）
review_adapter = ReviewAdapter(mode=settings.agent_mode)


async def current_review_strategy(
    prescription_items, patient_info, rag_context, prescription_context=None
):
    """兼容旧接口，实际调 ReviewAdapter"""
    return await review_adapter.run(
        prescription_items, patient_info, rag_context, prescription_context
    )
