import os

from loguru import logger
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Pt


class PPTXBuilder:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def create_enhanced_ppt(
        self,
        target_pptx_path: str,
        matched_pages: dict,
        output_filename: str = "target_with_sources.pptx",
    ) -> str:
        logger.info("创建增强版PPT（包含匹配的源页面）...")
        prs = Presentation(target_pptx_path)

        source_ppt_cache = {}
        page_to_source_file = {}

        for pptx_path in self._find_all_pptx("data/sources"):
            source_prs = Presentation(pptx_path)
            source_name = os.path.basename(pptx_path)
            source_ppt_cache[pptx_path] = source_prs
            for page_idx, _slide in enumerate(source_prs.slides):
                page_to_source_file[f"{source_name}_page_{page_idx}"] = pptx_path

        new_slides_count = 0
        for section_key, matches in matched_pages.items():
            if not matches:
                continue

            section_page_idx = int(section_key.replace("section_", "")) - 1
            if section_page_idx >= len(prs.slides):
                logger.warning(f"Section {section_key} 页码超出范围，跳过")
                continue

            insert_position = section_page_idx + 1 + new_slides_count

            for match in matches:
                source_file = match["source_file"] if isinstance(match, dict) else match.source_file
                source_page_num = (
                    match["page_number"] if isinstance(match, dict) else match.page_number
                ) - 1

                source_path = None
                for pptx_path in source_ppt_cache:
                    if os.path.basename(pptx_path) == source_file:
                        source_path = pptx_path
                        break

                if not source_path:
                    continue

                source_prs = source_ppt_cache[source_path]
                if source_page_num >= len(source_prs.slides):
                    continue

                source_slide = source_prs.slides[source_page_num]
                new_slide = prs.slides.add_slide(prs.slide_layouts[6])

                self._copy_slide_content(source_slide, new_slide)

                logger.info(
                    f"  插入: {source_file} 第{source_page_num + 1}页 -> 位置 {insert_position}"
                )
                new_slides_count += 1

        output_path = os.path.join(self.output_dir, output_filename)
        prs.save(output_path)
        logger.info(f"增强版PPT已保存: {output_path}")
        logger.info(f"新增 {new_slides_count} 页素材")
        return output_path

    def _find_all_pptx(self, directory: str) -> list[str]:
        pptx_files = []
        for root, _dirs, files in os.walk(directory):
            for file in files:
                if file.endswith(".pptx"):
                    pptx_files.append(os.path.join(root, file))
        return sorted(pptx_files)

    def _copy_slide_content(self, source_slide, target_slide):
        for shape in source_slide.shapes:
            self._copy_shape(shape, target_slide)

    def _copy_shape(self, shape, target_slide):
        try:
            shape_type = shape.shape_type

            if hasattr(shape, "text_frame") and shape.text_frame:
                self._copy_textbox(shape, target_slide)
            elif shape_type == MSO_SHAPE.PICTURE:
                self._copy_picture(shape, target_slide)
            elif shape_type == MSO_SHAPE.TABLE:
                self._copy_table(shape, target_slide)
            elif shape_type == MSO_SHAPE.GROUP:
                for sub_shape in shape.shapes:
                    self._copy_shape(sub_shape, target_slide)
            elif hasattr(shape, "auto_shape_type"):
                self._copy_autoshape(shape, target_slide)

        except Exception as e:
            logger.warning(f"复制shape失败: {e}")

    def _copy_textbox(self, shape, target_slide):
        try:
            left = shape.left
            top = shape.top
            width = shape.width
            height = shape.height

            tf = shape.text_frame
            text = tf.text

            new_shape = target_slide.shapes.add_textbox(left, top, width, height)
            new_tf = new_shape.text_frame
            new_tf.text = text

            if tf.paragraphs:
                for i, para in enumerate(tf.paragraphs):
                    if i == 0:
                        new_para = new_tf.paragraphs[0]
                    else:
                        new_para = new_tf.add_paragraph()
                    self._copy_paragraph_format(para, new_para)

            self._copy_shape_format(shape, new_shape)

        except Exception as e:
            logger.warning(f"复制文本框失败: {e}")

    def _copy_paragraph_format(self, src_para, dst_para):
        try:
            dst_para.font.name = src_para.font.name
            dst_para.font.size = src_para.font.size
            if src_para.font.color.rgb:
                dst_para.font.color.rgb = src_para.font.color.rgb
            dst_para.alignment = src_para.alignment
            dst_para.level = src_para.level
        except Exception:
            pass

    def _copy_autoshape(self, shape, target_slide):
        try:
            left = shape.left
            top = shape.top
            width = shape.width
            height = shape.height

            auto_shape_type = shape.auto_shape_type

            new_shape = target_slide.shapes.add_shape(auto_shape_type, left, top, width, height)

            self._copy_shape_format(shape, new_shape)

            if shape.has_text_frame:
                new_shape.text = shape.text_frame.text

        except Exception as e:
            logger.warning(f"复制自选图形失败: {e}")

    def _copy_picture(self, shape, target_slide):
        try:
            left = shape.left
            top = shape.top
            width = shape.width
            height = shape.height

            image = shape.image
            image_bytes = image.blob
            image_ext = self._get_image_ext(image.format)

            if image_ext:
                import tempfile

                with tempfile.NamedTemporaryFile(suffix=f".{image_ext}", delete=False) as tmp:
                    tmp.write(image_bytes)
                    tmp_path = tmp.name

                try:
                    target_slide.shapes.add_picture(tmp_path, left, top, width, height)
                finally:
                    os.unlink(tmp_path)

        except Exception as e:
            logger.warning(f"复制图片失败: {e}")

    def _copy_table(self, shape, target_slide):
        try:
            left = shape.left
            top = shape.top
            width = shape.width
            height = shape.height

            table = shape.table
            rows = len(table.rows)
            cols = len(table.columns)

            new_shape = target_slide.shapes.add_table(rows, cols, left, top, width, height)
            new_table = new_shape.table

            for r, row in enumerate(table.rows):
                for c, cell in enumerate(row.cells):
                    new_cell = new_table.cell(r, c)
                    new_cell.text = cell.text_frame.text if cell.text_frame else ""

                    try:
                        if cell.fill.solid():
                            new_cell.fill.solid()
                            new_cell.fill.fore_color.rgb = cell.fill.fore_color.rgb
                    except Exception:
                        pass

        except Exception as e:
            logger.warning(f"复制表格失败: {e}")

    def _copy_shape_format(self, src_shape, dst_shape):
        try:
            if src_shape.fill.type == 1:
                dst_shape.fill.solid()
                if src_shape.fill.fore_color.rgb:
                    dst_shape.fill.fore_color.rgb = src_shape.fill.fore_color.rgb

            dst_shape.line.color.rgb = (
                src_shape.line.color.rgb if src_shape.line.color.rgb else RGBColor(0, 0, 0)
            )
            dst_shape.line.width = src_shape.line.width if src_shape.line.width else Pt(0.75)
        except Exception:
            pass

    def _get_image_ext(self, format_str: str) -> str | None:
        format_map = {
            "image/png": "png",
            "image/jpeg": "jpg",
            "image/gif": "gif",
            "image/bmp": "bmp",
            "image/webp": "webp",
        }
        return format_map.get(format_str.lower() if format_str else "")
