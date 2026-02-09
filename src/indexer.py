import json
import os
from datetime import datetime
from typing import Any

import pandas as pd
from loguru import logger

from .pptx_builder import PPTXBuilder


class Indexer:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        self.builder = PPTXBuilder(output_dir)
        os.makedirs(output_dir, exist_ok=True)

    def export_json(
        self,
        results: dict[str, Any],
        sections: list,
        filename: str = "matching_index.json",
    ) -> str:
        output = {
            "generated_at": datetime.now().isoformat(),
            "total_sections": len(results),
            "sections": {},
        }

        for section in sections:
            section_key = f"section_{section.page_index + 1}"
            if section_key in results:
                matches = results[section_key]
                output["sections"][section_key] = {
                    "page_number": section.page_number,
                    "content_preview": section.content[:100] + "..."
                    if len(section.content) > 100
                    else section.content,
                    "match_count": len(matches),
                    "matches": [
                        {
                            "source_file": m["source_file"]
                            if isinstance(m, dict)
                            else m.source_file,
                            "page": m["page_number"] if isinstance(m, dict) else m.page_number,
                            "score": round(m["score"] if isinstance(m, dict) else m.score, 3),
                            "text_similarity": round(
                                m["text_similarity"] if isinstance(m, dict) else m.text_similarity,
                                3,
                            ),
                            "image_similarity": round(
                                m["image_similarity"]
                                if isinstance(m, dict)
                                else m.image_similarity,
                                3,
                            ),
                            "llm_confidence": round(
                                m["llm_confidence"] if isinstance(m, dict) else m.llm_confidence, 3
                            ),
                            "reason": m["reason"] if isinstance(m, dict) else m.reason,
                        }
                        for m in matches
                    ],
                }

        output_path = os.path.join(self.output_dir, filename)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)

        logger.info(f"JSON索引已保存: {output_path}")
        return output_path

    def export_excel(
        self,
        results: dict[str, Any],
        sections: list,
        filename: str = "matching_report.xlsx",
    ) -> str:
        rows = []

        for section in sections:
            section_key = f"section_{section.page_index + 1}"
            if section_key in results:
                matches = results[section_key]
                for m in matches:
                    rows.append(
                        {
                            "Section页码": section.page_number,
                            "Section内容": section.content[:50] + "..."
                            if len(section.content) > 50
                            else section.content,
                            "源文件": m["source_file"] if isinstance(m, dict) else m.source_file,
                            "匹配页码": m["page_number"] if isinstance(m, dict) else m.page_number,
                            "综合得分": round(m["score"] if isinstance(m, dict) else m.score, 3),
                            "文本相似度": round(
                                m["text_similarity"] if isinstance(m, dict) else m.text_similarity,
                                3,
                            ),
                            "图片相似度": round(
                                m["image_similarity"]
                                if isinstance(m, dict)
                                else m.image_similarity,
                                3,
                            ),
                            "LLM置信度": round(
                                m["llm_confidence"] if isinstance(m, dict) else m.llm_confidence, 3
                            ),
                            "匹配原因": m["reason"] if isinstance(m, dict) else m.reason,
                        }
                    )

        if not rows:
            logger.warning("没有匹配结果可导出")
            return ""

        df = pd.DataFrame(rows)

        output_path = os.path.join(self.output_dir, filename)
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="匹配结果", index=False)

            worksheet = writer.sheets["匹配结果"]
            for column in worksheet.columns:
                max_length = max(len(str(cell.value or "")) for cell in column)
                worksheet.column_dimensions[column[0].column_letter].width = min(max_length + 2, 50)

        logger.info(f"Excel报告已保存: {output_path}")
        return output_path

    def export_summary(self, results: dict[str, Any], sections: list) -> str:
        total_matches = sum(len(matches) for matches in results.values())
        source_stats = {}

        for matches in results.values():
            for m in matches:
                src = m["source_file"] if isinstance(m, dict) else m.source_file
                page_num = m["page_number"] if isinstance(m, dict) else m.page_number
                score = m["score"] if isinstance(m, dict) else m.score
                if src not in source_stats:
                    source_stats[src] = {"pages": set(), "total_score": 0}
                source_stats[src]["pages"].add(page_num)
                source_stats[src]["total_score"] += score

        summary = {
            "generated_at": datetime.now().isoformat(),
            "total_sections": len(sections),
            "total_matches": total_matches,
            "source_stats": {
                src: {
                    "match_count": len(data["pages"]),
                    "avg_score": round(data["total_score"] / len(data["pages"]), 3)
                    if data["pages"]
                    else 0,
                }
                for src, data in source_stats.items()
            },
        }

        output_path = os.path.join(self.output_dir, "summary.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        logger.info(f"摘要已保存: {output_path}")
        return output_path

    def export_enhanced_ppt(
        self,
        target_pptx_path: str,
        results: dict[str, Any],
        sections: list,
        filename: str = "target_with_sources.pptx",
    ) -> str:
        matched_pages = {}
        for section in sections:
            section_key = f"section_{section.page_index + 1}"
            if results.get(section_key):
                matched_pages[section_key] = results[section_key]

        if not matched_pages:
            logger.warning("没有匹配的页面，跳过增强版PPT生成")
            return ""

        return self.builder.create_enhanced_ppt(target_pptx_path, matched_pages, filename)
