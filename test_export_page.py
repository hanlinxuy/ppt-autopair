#!/usr/bin/env python3
"""
测试脚本：导出指定PPT文件的指定页面
用于调试和优化页面导出功能

Usage:
    python test_export_page.py --file "data/sources/Deloitte_Servicio MDR_v03_C.pptx" --page 17 --output test_output.pptx
    python test_export_page.py --file "data/sources/2028153 Deloitte Proposal_MS_v21_Riskrev (PL_4.2.25)_C.pptx" --page 17
"""

import argparse
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt
from loguru import logger


def setup_logger():
    logger.remove()
    log_format = (
        "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>"
    )
    logger.add(sys.stdout, level="INFO", format=log_format)


def export_page_as_new_pptx(src_pptx: str, page_number: int, output_path: str) -> bool:
    """
    将源PPT的指定页面导出为一个新的PPT文件
    尽可能保留原页面的格式和内容
    """
    try:
        logger.info(f"正在加载源PPT: {src_pptx}")
        source_prs = Presentation(src_pptx)

        if page_number < 1 or page_number > len(source_prs.slides):
            logger.error(f"页码 {page_number} 超出范围 (1-{len(source_prs.slides)})")
            return False

        source_slide = source_prs.slides[page_number - 1]
        logger.info(f"成功读取第 {page_number} 页")

        target_prs = Presentation()
        target_prs.slide_width = source_prs.slide_width
        target_prs.slide_height = source_prs.slide_height

        new_slide = target_prs.slides.add_slide(target_prs.slide_layouts[6])

        logger.info("正在复制页面元素...")

        element_count = 0
        for shape in source_slide.shapes:
            element_count += 1

            if hasattr(shape, "text_frame") and shape.text_frame and shape.text_frame.text.strip():
                text_frame = new_slide.shapes.add_textbox(
                    shape.left, shape.top, shape.width, shape.height
                ).text_frame
                text_frame.clear()
                p = text_frame.paragraphs[0]
                p.text = shape.text_frame.text

                if shape.text_frame.paragraphs:
                    src_para = shape.text_frame.paragraphs[0]
                    if src_para.font.bold is not None:
                        p.font.bold = src_para.font.bold
                    if src_para.font.size is not None:
                        p.font.size = src_para.font.size
                    if src_para.font.font_name is not None:
                        p.font.font_name = src_para.font.font_name

            elif shape.shape_type == 13:
                if hasattr(shape, "image"):
                    try:
                        image_stream = shape.image.blob
                        import io

                        image_io = io.BytesIO(image_stream)
                        new_slide.shapes.add_picture(
                            image_io, shape.left, shape.top, shape.width, shape.height
                        )
                        logger.info(f"  复制图片: {shape.name}")
                    except Exception as img_err:
                        logger.warning(f"  无法复制图片: {img_err}")

        logger.info(f"共处理 {element_count} 个元素")

        target_prs.save(output_path)
        logger.success(f"成功导出: {output_path}")
        return True

    except Exception as e:
        logger.error(f"导出失败: {e}")
        import traceback

        traceback.print_exc()
        return False


def export_page_as_image(src_pptx: str, page_number: int, output_path: str, dpi: int = 150) -> bool:
    """
    将PPT页面导出为图片（需要COM接口，仅Windows）
    """
    try:
        from PIL import Image
        from io import BytesIO
        import comtypes.client

        powerpoint = comtypes.client.Dispatch("PowerPoint.Application")
        powerpoint.Visible = 1

        ppt = powerpoint.Presentations.Open(os.path.abspath(src_pptx), WithWindow=False)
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
        logger.success(f"成功导出图片: {output_path}")
        return True

    except Exception as e:
        logger.error(f"图片导出失败: {e}")
        return False


def inspect_pptx_structure(src_pptx: str, page_number: int):
    """
    诊断PPT文件的结构，用于调试
    """
    try:
        prs = Presentation(src_pptx)
        slide = prs.slides[page_number - 1]

        logger.info(f"\n{'=' * 50}")
        logger.info(f"PPT文件: {src_pptx}")
        logger.info(f"页面尺寸: {prs.slide_width} x {prs.slide_height}")
        logger.info(f"页面元素数量: {len(slide.shapes)}")
        logger.info(f"{'=' * 50}\n")

        for i, shape in enumerate(slide.shapes):
            shape_type_names = {
                1: "ML_SHAPE",
                2: "AUTO_SHAPE",
                3: "FREE_FORM",
                4: "TEXT_BOX",
                5: "CALLOUT",
                6: "GROUP",
                7: "IGRAPHIC",
                8: "LINE",
                9: "LINKED_OLE_OBJECT",
                10: "EMBEDDED_OLE_OBJECT",
                11: "OLE_CONTROL",
                12: "PICTURE",
                13: "PLACEHOLDER",
                14: "SCRIPT_ANCHOR",
                15: "TABLE",
                16: "TITLE_ONLY",
                17: "VERTICAL_TEXT_BOX",
                18: "WEB_VIDEO",
            }

            shape_type = shape.shape_type
            type_name = shape_type_names.get(shape_type, f"UNKNOWN({shape_type})")

            info = f"  [{i + 1}] {type_name}"
            if hasattr(shape, "name"):
                info += f" - {shape.name}"

            if hasattr(shape, "text_frame") and shape.text_frame:
                text = shape.text_frame.text[:50] if shape.text_frame.text else "(空)"
                info += f" | 文本: {text}"

            logger.info(info)

    except Exception as e:
        logger.error(f"诊断失败: {e}")


def main():
    setup_logger()

    parser = argparse.ArgumentParser(description="测试PPT页面导出功能")
    parser.add_argument("--file", type=str, required=True, help="源PPT文件路径")
    parser.add_argument("--page", type=int, required=True, help="要导出的页码")
    parser.add_argument("--output", type=str, default=None, help="输出文件路径")
    parser.add_argument(
        "--format", type=str, choices=["pptx", "png", "inspect"], default="pptx", help="导出格式"
    )
    parser.add_argument("--dpi", type=int, default=150, help="图片dpi (仅png格式)")

    args = parser.parse_args()

    if not Path(args.file).exists():
        logger.error(f"文件不存在: {args.file}")
        sys.exit(1)

    if args.output is None:
        stem = Path(args.file).stem
        if args.format == "pptx":
            args.output = f"{stem}_page_{args.page}.pptx"
        else:
            args.output = f"{stem}_page_{args.page}.png"

    if args.format == "inspect":
        inspect_pptx_structure(args.file, args.page)
    elif args.format == "pptx":
        export_page_as_new_pptx(args.file, args.page, args.output)
    else:
        export_page_as_image(args.file, args.page, args.output, args.dpi)


if __name__ == "__main__":
    main()
