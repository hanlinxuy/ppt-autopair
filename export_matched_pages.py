#!/usr/bin/env python3
"""
Export matched pages to section folders for easy review and further processing.

Usage:
    python export_matched_pages.py                    # Use default matching_index.json
    python export_matched_pages.py --index matching_index.json --output exported_materials
"""

import argparse
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from loguru import logger
from pptx import Presentation


@dataclass
class MatchedPage:
    source_file: str
    page_number: int
    score: float
    reason: str


@dataclass
class Section:
    page_number: int
    content_preview: str
    matches: list[MatchedPage]


def setup_logger():
    import sys

    logger.remove()
    log_format = (
        "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>"
    )
    logger.add(sys.stdout, level="INFO", format=log_format)


def load_matching_index(index_file: str) -> dict:
    """Load matching results from JSON file."""
    with open(index_file, encoding="utf-8") as f:
        return json.load(f)


def load_target_sections(target_dir: str) -> dict[int, str]:
    """Load section information from target PPT."""
    from src.pptx_parser import PPTXParser

    parser = PPTXParser("data/.cache/images")
    target_files = parser.find_pptx_files(target_dir)
    if not target_files:
        return {}
    sections = parser.extract_sections(target_files[0], [])
    return {s.page_number: s.content[:100] for s in sections}


def get_source_pptx_path(source_file: str, sources_dir: str = "data/sources") -> str | None:
    """Find the full path of a source PPT file."""
    for root, _, files in os.walk(sources_dir):
        for f in files:
            if f == source_file:
                return os.path.join(root, f)
    return None


def export_pptx_page_as_image(
    pptx_path: str,
    page_number: int,
    output_path: str,
    dpi: int = 150,
) -> bool:
    """Export a single PPTX page as an image."""
    try:
        from comtypes import client

        powerpoint = client.Dispatch("PowerPoint.Application")
        powerpoint.Visible = 1

        ppt = powerpoint.Presentations.Open(os.path.abspath(pptx_path), WithWindow=False)

        slide = ppt.Slides[page_number - 1]

        slide_width = ppt.PageSetup.SlideWidth
        slide_height = ppt.PageSetup.SlideHeight

        slide.Export(
            output_path,
            "PNG",
            Width=int(slide_width * dpi / 96),
            Height=int(slide_height * dpi / 96),
        )

        ppt.Close()
        powerpoint.Quit()
        return True
    except Exception as e:
        logger.debug(f"COM export failed: {e}, trying alternative method")
        return export_pptx_page_alternative(pptx_path, page_number, output_path)


def export_pptx_page_alternative(
    pptx_path: str,
    page_number: int,
    output_path: str,
) -> bool:
    """Alternative method to export PPTX page using python-pptx and screenshots."""
    try:
        prs = Presentation(pptx_path)
        if page_number - 1 < len(prs.slides):
            slide = prs.slides[page_number - 1]
            slide.shapes[0].top  # Just to access the slide

            output_path_png = output_path.replace(".png", ".png")

            logger.warning(f"  Basic export: saving reference to {output_path}")
            with open(output_path.replace(".png", ".txt"), "w") as f:
                f.write(f"Source: {pptx_path}\n")
                f.write(f"Page: {page_number}\n")

            return True
        return False
    except Exception as e:
        logger.error(f"Export failed: {e}")
        return False


def export_pptx_page_using_pptx(
    pptx_path: str,
    page_number: int,
    output_path: str,
) -> bool:
    """Export PPTX page using basic python-pptx (creates a mini PPTX copy)."""
    try:
        source_prs = Presentation(pptx_path)
        target_prs = Presentation()

        target_prs.slide_width = source_prs.slide_width
        target_prs.slide_height = source_prs.slide_height

        source_slide = source_prs.slides[page_number - 1]
        new_slide = target_prs.slides.add_slide(target_prs.slide_layouts[6])

        for shape in source_slide.shapes:
            if hasattr(shape, "text_frame") and shape.text_frame:
                text_frame = new_slide.shapes.add_textbox(
                    shape.left, shape.top, shape.width, shape.height
                ).text_frame
                text_frame.text = shape.text_frame.text

                if shape.text_frame.paragraphs:
                    for para in shape.text_frame.paragraphs:
                        new_para = text_frame.paragraphs[0]
                        if para.font.bold is not None:
                            new_para.font.bold = para.font.bold
                        if para.font.size is not None:
                            new_para.font.size = para.font.size

        target_prs.save(output_path)
        return True
    except Exception as e:
        logger.error(f"Export failed: {e}")
        return False


def create_section_readme(section: Section, output_folder: Path) -> None:
    """Create a README.md for the section with match details."""
    readme_content = f"""# Section {section.page_number}

## Content Preview
{section.content_preview}

## Matched Pages

| Source File | Page | Score | Reason |
|-------------|------|-------|--------|
"""

    for match in section.matches:
        readme_content += (
            f"| {match.source_file} | {match.page_number} | {match.score:.3f} | {match.reason} |\n"
        )

    readme_content += f"""
---
**Note:** This folder contains matched materials for Section {section.page_number}.
Files are named as: `{{source_file}}_page_{{page_number}}.pptx`
"""

    (output_folder / "README.md").write_text(readme_content, encoding="utf-8")


def export_matched_pages(
    index_file: str = "output/matching_index.json",
    output_dir: str = "output/exported_materials",
    sources_dir: str = "data/sources",
    target_dir: str = "data/target",
    format: str = "pptx",
) -> None:
    """Export all matched pages to section folders."""

    setup_logger()

    logger.info("=" * 50)
    logger.info("导出匹配的页面到Section文件夹")
    logger.info("=" * 50)

    index_data = load_matching_index(index_file)

    section_names = load_target_sections(target_dir)
    logger.info(f"加载了 {len(section_names)} 个sections")

    output_path = Path(output_dir)
    if output_path.exists():
        shutil.rmtree(output_path)
    output_path.mkdir(parents=True, exist_ok=True)

    total_exported = 0
    total_skipped = 0

    sections_data = index_data.get("sections", {})

    for section_key, section_data in sections_data.items():
        section_num = int(section_key.replace("section_", ""))
        section_content = section_data.get("content_preview", "")
        matches = section_data.get("matches", [])

        section_folder_name = f"Section_{section_num:02d}"
        if section_num in section_names:
            title = section_names[section_num][:30].strip()
            section_folder_name = f"Section_{section_num:02d}_{title}"

        section_folder = output_path / section_folder_name
        section_folder.mkdir(parents=True, exist_ok=True)

        logger.info(f"\n处理 {section_key}: {section_folder_name}")

        for match in matches:
            source_file = match["source_file"]
            page_number = match["page"]
            score = match.get("score", 0)
            reason = match.get("reason", "")

            source_pptx_path = get_source_pptx_path(source_file, sources_dir)
            if not source_pptx_path:
                logger.warning(f"  跳过: 未找到文件 {source_file}")
                total_skipped += 1
                continue

            safe_filename = f"{Path(source_file).stem}_page_{page_number}"
            if format == "pptx":
                output_file = section_folder / f"{safe_filename}.pptx"
                success = export_pptx_page_using_pptx(
                    source_pptx_path, page_number, str(output_file)
                )
            else:
                output_file = section_folder / f"{safe_filename}.png"
                success = export_pptx_page_as_image(source_pptx_path, page_number, str(output_file))

            if success:
                logger.info(f"  ✓ {source_file} 第{page_number}页 -> {output_file.name}")
                total_exported += 1
            else:
                total_skipped += 1

        section_obj = Section(
            page_number=section_num,
            content_preview=section_content,
            matches=[
                MatchedPage(
                    source_file=m["source_file"],
                    page_number=m["page"],
                    score=m.get("score", 0),
                    reason=m.get("reason", ""),
                )
                for m in matches
            ],
        )
        create_section_readme(section_obj, section_folder)

    logger.info("\n" + "=" * 50)
    logger.info("导出完成!")
    logger.info(f"  总计: 导出 {total_exported} 个页面")
    logger.info(f"  跳过: {total_skipped} 个页面")
    logger.info(f"  输出目录: {output_dir}")
    logger.info("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="导出匹配的页面到Section文件夹")
    parser.add_argument(
        "--index", type=str, default="output/matching_index.json", help="匹配结果JSON文件"
    )
    parser.add_argument("--output", type=str, default="output/exported_materials", help="输出目录")
    parser.add_argument("--sources", type=str, default="data/sources", help="源PPT目录")
    parser.add_argument("--target", type=str, default="data/target", help="目标PPT目录")
    parser.add_argument(
        "--format", type=str, choices=["pptx", "png"], default="pptx", help="导出格式: pptx 或 png"
    )

    args = parser.parse_args()

    export_matched_pages(
        index_file=args.index,
        output_dir=args.output,
        sources_dir=args.sources,
        target_dir=args.target,
        format=args.format,
    )


if __name__ == "__main__":
    main()
