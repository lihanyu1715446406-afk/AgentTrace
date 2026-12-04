"""应用配置：基于 pydantic-settings 从环境变量 / .env 读取。"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """AgentTrace 全局配置。

    读取优先级（pydantic-settings 默认）：环境变量 > .env 文件 > 字段默认值。
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 服务
    app_name: str = "AgentTrace"
    env: str = "dev"
    log_level: str = "INFO"

    # LLM（DeepSeek，OpenAI 兼容）
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # Embedding（SiliconFlow，OpenAI 兼容；DeepSeek 无 embeddings 接口）
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024

    # Qdrant（M4 RAG + M5 语义记忆）
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "agenttrace_knowledge"
    qdrant_memory_collection: str = "agenttrace_memory"

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "agenttrace"
    postgres_password: str = "agenttrace"
    postgres_db: str = "agenttrace"

    # 诊断任务约束
    max_plan_steps: int = Field(default=10, ge=1, le=100)
    max_execution_seconds: int = Field(default=300, ge=1)
    max_reflection_rounds: int = Field(default=3, ge=0, le=3)
    analyzer_timeout_seconds: float = Field(default=60, gt=0)
    max_model_calls: int = Field(default=40, ge=1)
    max_diagnosis_tokens: int = Field(default=60000, ge=1)
    model_max_output_tokens: int = Field(default=2048, ge=1)
    model_timeout_seconds: float = Field(default=45, gt=0)
    model_max_retries: int = Field(default=1, ge=0, le=3)
    rag_min_vector_score: float = Field(default=0.35, ge=0, le=1)
    rag_min_lexical_score: float = Field(default=0.15, ge=0, le=1)

    # Evaluation Center：独立评审模型（与被测 Agent 解耦）
    evaluation_judge_model: str = "deepseek-chat"
    evaluation_judge_api_key: str = ""
    evaluation_judge_base_url: str = ""
    evaluation_judge_timeout_seconds: int = 60

    # 评测成本估算（USD / 1M tokens）；未知模型沿用该价格并标注为估算值
    evaluation_input_price_per_mtok: float = 0.27
    evaluation_output_price_per_mtok: float = 1.10

    # 性能与成本维度的默认归一化目标
    evaluation_latency_target_ms: int = 5000
    evaluation_latency_max_ms: int = 30000
    evaluation_p95_target_ms: int = 8000
    evaluation_p95_max_ms: int = 45000
    evaluation_tokens_target: int = 3000
    evaluation_tokens_max: int = 20000
    evaluation_cost_target: float = 0.001
    evaluation_cost_max: float = 0.02

    @property
    def database_url(self) -> str:
        """SQLAlchemy 异步连接串（asyncpg 驱动）。"""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """返回缓存后的全局配置单例。"""
    return Settings()
