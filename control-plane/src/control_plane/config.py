"""控制面配置：连接参数从 .env 读取，默认走本机常驻 PG / Redis。"""
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "agent-arena control-plane"
    host: str = "0.0.0.0"
    port: int = 8000

    # 本机 PostgreSQL（无密码）
    pg_dsn: str = "postgresql://postgres@127.0.0.1:5432/postgres"
    # 本机 Redis（常开，无认证）
    redis_url: str = "redis://127.0.0.1:6379/0"

    # 对外地址（下发挑战者提示词用）。默认留空 = 按请求 Host 自动拼；
    # 反代丢掉端口/协议时用 ARENA_PUBLIC_BASE_URL 显式指定，如 http://192.168.1.10:8080
    public_base_url: str = Field(default="", validation_alias="ARENA_PUBLIC_BASE_URL")


settings = Settings()
