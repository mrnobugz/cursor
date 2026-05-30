from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Logistics Management System"
    debug: bool = False
    seed_data: bool = False
    database_url: str = "sqlite:///./logistics.db"

    at_username: str = "sandbox"
    at_api_key: str = ""
    at_sender_id: str = "LOGISTICS"
    at_sender_phone: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql://", 1)
        return url


settings = Settings()
