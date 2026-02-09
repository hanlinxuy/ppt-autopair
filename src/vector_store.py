import hashlib
import os
import pickle
from dataclasses import dataclass, field

import numpy as np
from loguru import logger


@dataclass
class PageMetadata:
    page_id: str
    source_file: str
    page_index: int
    page_number: int
    raw_text: str
    texts: list = field(default_factory=list)
    image_paths: list = field(default_factory=list)


class VectorStore:
    def __init__(
        self,
        dimension: int,
        index_path: str = "data/.cache/vector_store",
        metadata_path: str = "data/.cache/vector_store/metadata.pkl",
        index_file: str = "data/.cache/vector_store/index.faiss",
    ):
        self.dimension = dimension
        self.index_path = index_path
        self.metadata_path = metadata_path
        self.index_file = index_file
        self.metadata: dict[str, dict] = {}
        self.index = None
        self._init_faiss()
        self._load()

    def _init_faiss(self):
        self.faiss_available = False
        try:
            global faiss
            import faiss

            self.faiss_available = True
            logger.info("FAISS 向量索引已启用")
        except ImportError:
            logger.warning("FAISS未安装，向量搜索将使用暴力搜索")

    def _load(self):
        if os.path.exists(self.metadata_path):
            try:
                with open(self.metadata_path, "rb") as f:
                    self.metadata = pickle.load(f)
                logger.info(f"加载元数据: {len(self.metadata)} 条")
            except Exception as e:
                logger.warning(f"加载元数据失败: {e}")
                self.metadata = {}

        if self.faiss_available and os.path.exists(self.index_file):
            try:
                self.index = faiss.read_index(self.index_file)
                logger.info(f"加载向量索引: {self.index.ntotal} 条")
            except Exception as e:
                logger.warning(f"加载向量索引失败: {e}")
                self.index = None

    def save(self):
        os.makedirs(self.index_path, exist_ok=True)
        with open(self.metadata_path, "wb") as f:
            pickle.dump(self.metadata, f)
        if self.faiss_available and self.index is not None:
            faiss.write_index(self.index, self.index_file)
        logger.info("向量数据库已保存")

    def _compute_page_id(self, source_file: str, page_index: int) -> str:
        key = f"{source_file}_{page_index}"
        return hashlib.md5(key.encode()).hexdigest()[:16]

    def needs_update(self, source_file: str, page_index: int, file_mtime: float) -> bool:
        page_id = self._compute_page_id(source_file, page_index)
        if page_id not in self.metadata:
            return True
        return self.metadata[page_id].get("_file_mtime", 0) < file_mtime

    def add_text_embedding(
        self,
        source_file: str,
        page_index: int,
        page_number: int,
        raw_text: str,
        texts: list,
        embedding: list,
        file_mtime: float,
    ):
        page_id = self._compute_page_id(source_file, page_index)

        self.metadata[page_id] = {
            "page_id": page_id,
            "source_file": source_file,
            "page_index": page_index,
            "page_number": page_number,
            "raw_text": raw_text,
            "texts": texts,
            "image_paths": [],
            "_file_mtime": file_mtime,
            "_embedding": np.array(embedding, dtype="float32"),
        }

        self._rebuild_index()

    def add_image_embedding(
        self,
        source_file: str,
        page_index: int,
        image_path: str,
        description: str,
        embedding: list,
    ):
        page_id = self._compute_page_id(source_file, page_index)

        if page_id not in self.metadata:
            return

        if "_image_embeddings" not in self.metadata[page_id]:
            self.metadata[page_id]["_image_embeddings"] = []

        self.metadata[page_id]["_image_embeddings"].append(
            {
                "image_path": image_path,
                "description": description,
                "embedding": np.array(embedding, dtype="float32"),
            }
        )

        if (
            "image_paths" not in self.metadata[page_id]
            or image_path not in self.metadata[page_id]["image_paths"]
        ):
            self.metadata[page_id]["image_paths"].append(image_path)

        self._rebuild_index()

    def _rebuild_index(self):
        if not self.faiss_available:
            return

        if not self.metadata:
            self.index = None
            return

        embeddings = []
        valid_ids = []

        for page_id, meta in self.metadata.items():
            if "_embedding" in meta:
                embeddings.append(meta["_embedding"])
                valid_ids.append(page_id)

        if embeddings:
            embeddings_matrix = np.vstack(embeddings).astype("float32")
            self.index = faiss.IndexFlatIP(self.dimension)
            self.index.add(embeddings_matrix)
            logger.debug(f"重建向量索引: {len(valid_ids)} 条")

    def search(self, query_embedding: list, top_k: int = 10) -> list[tuple[str, float]]:
        if self.index is None or self.index.ntotal == 0:
            return []

        query_vec = np.array([query_embedding], dtype="float32")
        distances, indices = self.index.search(query_vec, min(top_k, self.index.ntotal))

        results = []
        all_ids = list(self.metadata.keys())

        for i, dist in enumerate(distances[0]):
            if i < len(indices[0]) and indices[0][i] < len(all_ids):
                page_id = all_ids[indices[0][i]]
                results.append((page_id, float(dist)))

        return results

    def get_metadata(self, page_id: str) -> dict | None:
        return self.metadata.get(page_id)

    def get_all_metadata(self) -> dict[str, dict]:
        return self.metadata

    def get_count(self) -> int:
        return len(self.metadata)

    def clear(self):
        self.metadata = {}
        self.index = None
        if os.path.exists(self.metadata_path):
            os.remove(self.metadata_path)
        if self.faiss_available and os.path.exists(self.index_file):
            os.remove(self.index_file)
        logger.info("向量数据库已清空")
