import os
from dataclasses import dataclass, field
from typing import Literal

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def get_env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


@dataclass
class SiliconCloudConfig:
    enabled: bool = False
    api_base: str = "https://api.siliconflow.cn/v1"
    api_key: str = field(default_factory=lambda: get_env("SILICON_CLOUD_API_KEY", ""))

    vlm_model: str = "Qwen/Qwen3-VL-32B-Instruct"
    llm_model: str = "Qwen/Qwen2.5-7B-Instruct"

    use_vlm_for_ocr: bool = False


@dataclass
class LocalAPIConfig:
    enabled: bool = True
    api_base: str = "http://localhost:8000/v1"
    api_key: str = "not-needed"


@dataclass
class EmbeddingConfig:
    provider: Literal["local", "silicon"] = "silicon"
    model: str = "Qwen/Qwen3-Embedding-4B"
    use_api: bool = False


@dataclass
class MatchingConfig:
    text_weight: float = 0.35
    image_weight: float = 0.35
    llm_weight: float = 0.30
    similarity_threshold: float = 0.3
    max_matches_per_section: int = 5
    keyword_limit: int = 200


@dataclass
class PathConfig:
    sources_dir: str = "data/sources"
    target_dir: str = "data/target"
    output_dir: str = "output"
    image_cache_dir: str = "data/.cache/images"
    log_file: str = "logs/app.log"


@dataclass
class AppConfig:
    paths: PathConfig = field(default_factory=PathConfig)
    silicon: SiliconCloudConfig = field(default_factory=SiliconCloudConfig)
    local: LocalAPIConfig = field(default_factory=LocalAPIConfig)
    embedding: EmbeddingConfig = field(default_factory=EmbeddingConfig)
    matching: MatchingConfig = field(default_factory=MatchingConfig)


def load_config() -> AppConfig:
    return AppConfig()


config = load_config()
