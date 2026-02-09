import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

from loguru import logger

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


class ImageAnalyzer:
    def __init__(self, api_base: str, api_key: str, model: str, max_workers: int = 4):
        self.api_base = api_base
        self.api_key = api_key
        self.model = model
        self.max_workers = max_workers
        self.client = None
        self._init_client()

    def _init_client(self):
        if OpenAI:
            try:
                self.client = OpenAI(base_url=self.api_base, api_key=self.api_key)
                logger.info(f"ImageAnalyzer 初始化成功: {self.api_base}")
            except Exception as e:
                logger.warning(f"ImageAnalyzer 初始化失败: {e}")
        else:
            logger.warning("openai库未安装，ImageAnalyzer将使用占位符")

    def describe_image(self, image_path: str) -> str:
        if not os.path.exists(image_path):
            return ""

        if not self.client:
            return f"[图片: {os.path.basename(image_path)}]"

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": "请用简洁的中文描述这张图片的内容，包括图表、流程图、示意"
                                "图、数据可视化等所有视觉信息。描述要包含关键数据和概念。",
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": f"file://{os.path.abspath(image_path)}"},
                            },
                        ],
                    }
                ],
                max_tokens=300,
                temperature=0.1,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"分析图片失败 {image_path}: {e}")
            return f"[图片分析失败: {e}]"

    def batch_analyze(
        self, pages: list, cache_file: str = "data/.cache/image_cache.json"
    ) -> dict[str, str]:
        cache = {}
        if os.path.exists(cache_file):
            with open(cache_file, encoding="utf-8") as f:
                cache = json.load(f)

        image_to_analyze = []
        for page in pages:
            for img_path in page.image_paths:
                if img_path not in cache:
                    image_to_analyze.append(img_path)

        logger.info(f"需要分析 {len(image_to_analyze)} 张新图片")

        if not image_to_analyze:
            return cache

        analyzed = 0
        total = len(image_to_analyze)
        analyzed_count = [0]

        def analyze_single(img_path):
            description = self.describe_image(img_path)
            return img_path, description

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(analyze_single, img): img for img in image_to_analyze}
            for future in as_completed(futures):
                try:
                    img_path, description = future.result()
                    cache[img_path] = description
                    analyzed_count[0] += 1
                    if analyzed_count[0] % 10 == 0:
                        logger.info(f"已分析 {analyzed_count[0]}/{total} 张图片")
                        with open(cache_file, "w", encoding="utf-8") as f:
                            json.dump(cache, f, ensure_ascii=False, indent=2)
                except Exception as e:
                    logger.error(f"分析图片失败: {e}")

        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)

        logger.info(f"图片分析完成: {analyzed}/{total}")
        return cache

    def get_description(self, image_path: str, cache: dict) -> str:
        return cache.get(image_path, "")
