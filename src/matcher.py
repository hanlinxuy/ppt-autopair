import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any

from loguru import logger

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


@dataclass
class MatchResult:
    source_file: str
    page_index: int
    page_number: int
    score: float
    reason: str
    text_similarity: float = 0.0
    image_similarity: float = 0.0
    llm_confidence: float = 0.0


class Matcher:
    def __init__(
        self,
        text_embedder,
        image_analyzer,
        api_base: str,
        api_key: str,
        llm_model: str,
        text_weight: float = 0.4,
        image_weight: float = 0.4,
        llm_weight: float = 0.2,
        threshold: float = 0.3,
        max_matches: int = 5,
        max_workers: int = 4,
    ):
        self.text_embedder = text_embedder
        self.image_analyzer = image_analyzer
        self.api_base = api_base
        self.api_key = api_key
        self.llm_model = llm_model
        self.text_weight = text_weight
        self.image_weight = image_weight
        self.llm_weight = llm_weight
        self.threshold = threshold
        self.max_matches = max_matches
        self.max_workers = max_workers
        self.client = None
        self._init_client()

    def _init_client(self):
        if OpenAI:
            try:
                self.client = OpenAI(base_url=self.api_base, api_key=self.api_key)
                logger.info(f"Matcher LLM 初始化成功: {self.api_base}")
            except Exception as e:
                logger.warning(f"Matcher LLM 初始化失败: {e}")

    def _keyword_filter(self, section_content: str, all_pages: list) -> list:
        keywords = self._extract_keywords(section_content)
        if not keywords:
            return self._diverse_sample(all_pages, 200)

        matches = []
        for page in all_pages:
            page_text = page.raw_text.lower()
            for kw in keywords:
                if kw.lower() in page_text:
                    matches.append(page)
                    break

        if len(matches) < 50:
            return self._diverse_sample(all_pages, 400)

        return self._diverse_sample(matches, 200)

    def _diverse_sample(self, pages: list, max_count: int) -> list:
        if len(pages) <= max_count:
            return pages

        seen_files = {}
        result = []

        for page in pages:
            file_name = page.source_file.split("/")[-1]
            if file_name not in seen_files:
                seen_files[file_name] = []
            seen_files[file_name].append(page)

        file_names = list(seen_files.keys())
        round_robin_index = 0

        while len(result) < max_count and len(result) < len(pages):
            file_name = file_names[round_robin_index % len(file_names)]
            if seen_files[file_name]:
                result.append(seen_files[file_name].pop(0))
            round_robin_index += 1

        return result

    def _extract_keywords(self, text: str) -> list[str]:
        import re

        words = re.findall(r"\b[a-zA-Z]{4,}\b", text.lower())
        unique_words = list(set(words))
        return unique_words[:20]

    def match_section(
        self, section_content: str, all_pages: list, image_cache: dict[str, str]
    ) -> list[MatchResult]:
        keyword_matches = self._keyword_filter(section_content, all_pages)
        logger.info(f"关键词初筛: {len(keyword_matches)}/{len(all_pages)} 页通过")

        if not keyword_matches:
            return []

        def evaluate_page(page) -> tuple[MatchResult | None, float]:
            text_sim = self._compute_text_similarity(section_content, page)
            image_sim = self._compute_image_similarity(section_content, page, image_cache)
            llm_result = self._llm_judge(section_content, page, image_cache)

            final_score = (
                text_sim * self.text_weight
                + image_sim * self.image_weight
                + llm_result["confidence"] * self.llm_weight
            )

            if final_score >= self.threshold or llm_result["relevant"]:
                return MatchResult(
                    source_file=page.source_file,
                    page_index=page.page_index,
                    page_number=page.page_number,
                    score=final_score,
                    reason=llm_result["reason"],
                    text_similarity=text_sim,
                    image_similarity=image_sim,
                    llm_confidence=llm_result["confidence"],
                ), final_score
            return None, final_score

        results = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(evaluate_page, page): page for page in keyword_matches}
            for future in as_completed(futures):
                try:
                    result, score = future.result()
                    if result:
                        results.append(result)
                except Exception as e:
                    logger.error(f"评估页面失败: {e}")

        results.sort(key=lambda x: x.score, reverse=True)
        return results[: self.max_matches]

    def _compute_text_similarity(self, section_content: str, page) -> float:
        if not page.texts or self.text_embedder is None:
            return 0.0
        similarities = self.text_embedder.batch_compute_similarity(section_content, page.texts)
        return max(similarities) if similarities else 0.0

    def _compute_image_similarity(
        self, section_content: str, page, image_cache: dict[str, str]
    ) -> float:
        if not page.image_paths or self.text_embedder is None:
            return 0.0

        descriptions = []
        for img_path in page.image_paths:
            desc = image_cache.get(img_path, "")
            if desc and not desc.startswith("[图片分析失败"):
                descriptions.append(desc)

        if not descriptions:
            return 0.0

        similarities = self.text_embedder.batch_compute_similarity(section_content, descriptions)
        return max(similarities) if similarities else 0.0

    def _llm_judge(self, section_content: str, page, image_cache: dict[str, str]) -> dict[str, Any]:
        image_descriptions = []
        for img_path in page.image_paths:
            desc = image_cache.get(img_path, "")
            if desc:
                image_descriptions.append(desc)

        prompt = f"""你是一个PPT内容匹配专家。

目标Section描述：
{section_content}

源PPT页面内容：
- 文本内容：{"; ".join(page.texts) if page.texts else "无"}
- 图片内容：{"; ".join(image_descriptions) if image_descriptions else "无"}

请判断这个源页面是否支持讲述该Section的内容。

请以JSON格式返回：
{{
    "relevant": true/false,
    "confidence": 0.0-1.0,
    "reason": "简短解释为什么相关/不相关，最多50字"
}}

注意：如果页面包含与section相关的概念、定义、图表、示例等内容，就是相关的。"""

        if not self.client:
            return {"relevant": False, "confidence": 0.0, "reason": "LLM未初始化"}

        try:
            response = self.client.chat.completions.create(
                model=self.llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=200,
            )
            content = response.choices[0].message.content or ""
            content = content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.endswith("```"):
                content = content[:-3]
            result = json.loads(content)
            return result
        except Exception as e:
            logger.error(f"LLM判断失败: {e}")
            return {"relevant": False, "confidence": 0.0, "reason": f"LLM调用失败: {e}"}
