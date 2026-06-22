"""评价数据模型"""
from pydantic import BaseModel


class QuestionEvaluation(BaseModel):
    """单个题目的评价结果"""
    question: str = ""
    score: int = 0       # 1-5分
    highlights: str = ""
    missing_points: str = ""
    improvement: str = ""


class DimensionScore(BaseModel):
    """能力维度评分"""
    name: str
    score: float         # 0-100分
    summary: str = ""


class InterviewEvaluation(BaseModel):
    """整体面试评价报告"""
    overall_score: float = 0
    dimensions: list[DimensionScore]
    qa_evaluations: list[QuestionEvaluation]
    final_verdict: str = ""
    salary_fit: str = ""
    improvement_tips: list[str]
