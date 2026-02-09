from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from loguru import logger

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None


class TextEmbedder:
    def __init__(
        self,
        model_name: str = "Qwen/Qwen3-Embedding-4B",
        api_base: str = "https://api.siliconflow.cn/v1",
        api_key: str = "",
        use_api: bool = False,
        max_workers: int = 8,
    ):
        self.model_name = model_name
        self.api_base = api_base
        self.api_key = api_key
        self.use_api = use_api
        self.max_workers = max_workers
        self.model = None
        self.client = None
        self._init_model()

    def _init_model(self):
        if self.use_api and OpenAI:
            try:
                self.client = OpenAI(base_url=self.api_base, api_key=self.api_key)
                logger.info(f"TextEmbedder 使用API: {self.api_base}, 模型: {self.model_name}")
                self._get_embedding_dim()
            except Exception as e:
                logger.warning(f"TextEmbedder API初始化失败: {e}")
                self.use_api = False
        elif SentenceTransformer:
            try:
                self.model = SentenceTransformer(self.model_name)
                logger.info(f"TextEmbedder 本地模型: {self.model_name}")
            except Exception as e:
                logger.warning(f"TextEmbedder 本地模型加载失败: {e}")

    def _get_embedding_dim(self) -> int:
        if not self.client:
            return 1024
        try:
            response = self.client.embeddings.create(
                model=self.model_name,
                input=["test"],
            )
            if hasattr(response, "data") and response.data and len(response.data) > 0:
                dim = len(response.data[0].embedding)
                logger.info(f"Embedding维度: {dim}")
                return dim
            return 1024
        except Exception:
            return 1024

    def _api_encode(self, texts: list[str]) -> np.ndarray:
        if not self.client:
            return np.zeros((len(texts), 1024))

        try:
            response = self.client.embeddings.create(
                model=self.model_name,
                input=texts,
            )
            embeddings = [item.embedding for item in response.data]
            return np.array(embeddings)
        except Exception as e:
            logger.error(f"API embedding失败: {e}")
            return np.zeros((len(texts), 1024))

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.use_api and self.client:
            return self._api_encode(texts)
        if self.model is None:
            dim = 1024 if self.use_api else 384
            return np.zeros((len(texts), dim))
        return self.model.encode(texts, normalize_embeddings=True)

    def encode_single(self, text: str) -> np.ndarray:
        if self.use_api and self.client:
            return self._api_encode([text])[0]
        if self.model is None:
            dim = 1024 if self.use_api else 384
            return np.zeros(dim)
        return self.model.encode([text], normalize_embeddings=True)[0]

    def cosine_similarity(self, vec1: np.ndarray, vec2: np.ndarray) -> float:
        if np.linalg.norm(vec1) == 0 or np.linalg.norm(vec2) == 0:
            return 0.0
        return float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))

    def compute_similarity(self, text1: str, text2: str) -> float:
        vec1 = self.encode_single(text1)
        vec2 = self.encode_single(text2)
        return self.cosine_similarity(vec1, vec2)

    def batch_compute_similarity(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        query_vec = self.encode_single(query)
        text_vecs = self.encode(texts)
        similarities = []
        for vec in text_vecs:
            similarities.append(self.cosine_similarity(query_vec, vec))
        return similarities

    def batch_encode_concurrent(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        if not texts:
            return np.array([])

        if self.use_api and self.client:
            return self._api_encode_concurrent(texts, batch_size)
        if self.model is not None:
            return self.model.encode(texts, normalize_embeddings=True, batch_size=batch_size)

        dim = 1024 if self.use_api else 384
        return np.zeros((len(texts), dim))

    def _api_encode_concurrent(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        if not self.client:
            dim = 1024
            return np.zeros((len(texts), dim))

        batches = [texts[i : i + batch_size] for i in range(0, len(texts), batch_size)]
        all_embeddings: list[list[float]] = []

        def encode_batch(batch: list[str]) -> list[list[float]]:
            try:
                response = self.client.embeddings.create(  # type: ignore[union-attr]
                    model=self.model_name,
                    input=batch,
                )
                if hasattr(response, "data") and response.data:
                    return [item.embedding for item in response.data]
                return [[0.0] * 1024 for _ in batch]
            except Exception as e:
                logger.error(f"API batch encoding failed: {e}")
                return [[0.0] * 1024 for _ in batch]

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(encode_batch, batch): batch for batch in batches}
            for future in as_completed(futures):
                embeddings = future.result()
                all_embeddings.extend(embeddings)

        return np.array(all_embeddings, dtype="float32")

    def search_similar(
        self, query: str, texts: list[str], top_k: int = 5, threshold: float = 0.3
    ) -> list[tuple[int, float]]:
        if not texts:
            return []

        query_vec = self.encode_single(query)
        text_vecs = self.batch_encode_concurrent(texts)

        results = []
        for i, vec in enumerate(text_vecs):
            sim = self.cosine_similarity(query_vec, vec)
            if sim >= threshold:
                results.append((i, sim))

        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]
