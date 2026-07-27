import os

from dotenv import load_dotenv


load_dotenv()


def get_env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


DB_HOST = get_env("DB_HOST", "localhost")
DB_PORT = int(get_env("DB_PORT", "5432"))
DB_NAME = get_env("DB_NAME", "ai_chatbot")
DB_USER = get_env("DB_USER", "postgres")
DB_PASSWORD = get_env("DB_PASSWORD", "postgres")

OLLAMA_MODEL = get_env("OLLAMA_MODEL", "llama3")
OLLAMA_TEMPERATURE = float(get_env("OLLAMA_TEMPERATURE", "0"))
