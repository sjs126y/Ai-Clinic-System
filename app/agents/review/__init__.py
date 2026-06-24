"""处方审核策略注册"""

from app.agents.review.three_agent_debate import run_prescription_review

# 当前使用的审核策略
# 后续可替换为 parallel_review / single_agent_self_critique 等
current_review_strategy = run_prescription_review
