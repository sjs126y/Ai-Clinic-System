"""处方审核策略注册"""

from app.agents.review.adapter import ReviewAdapter

# 当前使用的审核策略（单例）
review_adapter = ReviewAdapter(mode="review")


async def current_review_strategy(prescription_items, patient_info, rag_context):
    """兼容旧接口，实际调 ReviewAdapter"""
    return await review_adapter.run(prescription_items, patient_info, rag_context)
