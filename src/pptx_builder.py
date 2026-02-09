import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Optional, List, Tuple, Dict, Set

from loguru import logger


class OpenXMLSlideCopier:
    """通过直接操作 PPTX 的 ZIP 结构来复制幻灯片（批处理模式）"""

    def __init__(self):
        self.work_dir = Path(tempfile.mkdtemp(prefix="pptx_copy_"))
        self.target_dir = self.work_dir / "target_extracted"
        # 元组格式: (source_pptx, slide_idx, target_position或None)
        self._slides_to_add: List[Tuple[str, int, Optional[int]]] = []

    def __del__(self):
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir)

    def add_slides(
        self,
        source_pptx: str,
        slide_indices: List[int],
        target_positions: Optional[List[int]] = None,
    ):
        """
        收集要复制的幻灯片
        source_pptx: 源文件路径
        slide_indices: 要复制的幻灯片索引列表（0-based）
        target_positions: 可选，指定每个slide的插入位置（0-based），如果不指定则追加到最后
        """
        if target_positions:
            for idx, pos in zip(slide_indices, target_positions):
                self._slides_to_add.append((source_pptx, idx, pos))
        else:
            for idx in slide_indices:
                self._slides_to_add.append((source_pptx, idx, None))

    def execute(self, target_pptx: str, output_pptx: str) -> bool:
        """执行所有幻灯片的复制（批处理）"""
        try:
            # 1. 解压目标PPTX（只做一次）
            self.target_dir.mkdir(exist_ok=True)

            # 清理之前的内容（如果有）
            for f in self.target_dir.iterdir():
                if f.is_file():
                    f.unlink()
                else:
                    shutil.rmtree(f)

            self._extract_target(target_pptx)

            # 2. 收集所有要添加的slides
            all_slides = list(self._slides_to_add)
            self._slides_to_add.clear()  # 清空，避免累积

            if not all_slides:
                logger.warning("没有要添加的幻灯片")
                shutil.copy(target_pptx, output_pptx)
                return True

            # 3. 批量复制所有内容
            self._copy_all_slides(all_slides)

            # 4. 重新打包（只做一次）
            self._repack_pptx(output_pptx)

            logger.info(f"成功添加 {len(all_slides)} 张幻灯片")
            return True

            # 3. 批量复制所有内容
            self._copy_all_slides(all_slides)

            # 4. 重新打包（只做一次）
            self._repack_pptx(output_pptx)

            logger.info(f"成功添加 {len(all_slides)} 张幻灯片")
            return True

        except Exception as e:
            logger.error(f"批处理失败: {e}")
            import traceback

            traceback.print_exc()
            return False

    def _extract_target(self, target_pptx: str):
        """解压目标PPTX"""
        logger.debug(f"解压目标PPTX: {target_pptx}")
        with zipfile.ZipFile(target_pptx, "r") as z:
            z.extractall(self.target_dir)

    def _get_slide_count(self) -> int:
        """获取当前slide数量"""
        count = 0
        slides_dir = self.target_dir / "ppt" / "slides"
        if slides_dir.exists():
            for f in slides_dir.glob("slide*.xml"):
                count += 1
        return count

    def _copy_all_slides(self, slides: List[Tuple[str, int, Optional[int]]]):
        """
        批量复制所有slides
        slides: [(source_pptx, slide_idx, target_position), ...]
        target_position是0-based的原始PPT位置，None表示追加到最后
        """
        # 跟踪已使用的媒体文件
        used_media: Set[str] = set()
        media_dir = self.target_dir / "ppt" / "media"
        if media_dir.exists():
            for f in media_dir.iterdir():
                used_media.add(f.name)

        # 跟踪rId
        current_rid = self._get_max_rid()

        # 获取当前slide数量和顺序
        current_slide_count = self._get_slide_count()

        # 解析presentation.xml中的现有sldIdLst
        existing_sld_ids = self._get_existing_sld_ids()

        # 分离有位置和无位置的slides
        positioned = [(s, i, p) for s, i, p in slides if p is not None]
        appending = [(s, i) for s, i, p in slides if p is None]

        # 按目标位置排序
        positioned.sort(key=lambda x: x[2])

        # 准备新的slides（先处理有位置的）
        new_slides: List[Tuple[str, int, int]] = []  # (source_pptx, slide_idx, final_position)

        for source_pptx, slide_idx, target_pos in positioned:
            # final_position是基于原始位置的，但会被已插入的slides偏移
            final_pos = target_pos + len([s for s in new_slides if s[2] <= target_pos])
            new_slides.append((source_pptx, slide_idx, final_pos))

        # 无位置的追加到最后
        for source_pptx, slide_idx in appending:
            new_slides.append((source_pptx, slide_idx, current_slide_count + len(new_slides)))

        if not new_slides:
            return

        # 记录新的slide relationships
        new_slide_rels: List[Tuple[int, int]] = []  # (slide_num, rid)

        for i, (source_pptx, slide_idx, final_pos) in enumerate(new_slides):
            # slide编号 = 现有数量 + i + 1（总是追加）
            new_slide_num = current_slide_count + i + 1

            # 提取源slide内容
            slide_xml, media_infos = self._extract_source_slide(source_pptx, slide_idx)

            if not slide_xml:
                logger.warning(f"无法提取幻灯片: {source_pptx} 第{slide_idx + 1}页")
                continue

            # 处理字体映射
            slide_xml = self._fix_font_references(slide_xml)

            # 处理媒体文件
            for src_path, original_name in media_infos:
                ext = original_name.split(".")[-1] if "." in original_name else "png"
                new_name = f"image{current_rid + 1}.{ext}"

                if new_name not in used_media:
                    try:
                        with zipfile.ZipFile(source_pptx, "r") as z:
                            with z.open(src_path) as src, open(media_dir / new_name, "wb") as dst:
                                dst.write(src.read())
                        used_media.add(new_name)
                    except Exception as e:
                        logger.warning(f"复制媒体文件失败: {e}")
                        continue

                slide_xml = slide_xml.replace(original_name, new_name)
                current_rid += 1

            # 写入新的slide XML
            slide_path = self.target_dir / "ppt" / "slides" / f"slide{new_slide_num}.xml"
            slide_path.parent.mkdir(parents=True, exist_ok=True)
            with open(slide_path, "w", encoding="utf-8") as f:
                f.write(slide_xml)

            # 记录relationship
            new_slide_rels.append((new_slide_num, current_rid + 1))
            current_rid += 1

            logger.debug(f"准备插入slide {new_slide_num} (位置 {final_pos})")

        # 更新relationships和presentation.xml
        self._update_relationships(new_slide_rels)
        self._update_presentation_xml_with_positions(new_slide_rels)

    def _get_existing_sld_ids(self) -> List[int]:
        """获取现有的sldId列表"""
        ppt_path = self.target_dir / "ppt" / "presentation.xml"
        if not ppt_path.exists():
            return []

        content = ppt_path.read_text(encoding="utf-8")
        ids = re.findall(r'<p:sldId id="(\d+)"', content)
        return [int(i) for i in ids]

    def _update_presentation_xml_with_positions(self, new_rels: List[Tuple[int, int]]):
        """更新presentation.xml，追加新的sldId"""
        ppt_path = self.target_dir / "ppt" / "presentation.xml"
        if not ppt_path.exists():
            logger.warning(f"找不到 presentation.xml: {ppt_path}")
            return

        content = ppt_path.read_text(encoding="utf-8")

        try:
            # 构建新的sldId条目
            new_entries = []
            for slide_num, rid in new_rels:
                entry = f'<p:sldId id="{2147482914 + len(new_entries)}" r:id="rId{rid}"/>'
                new_entries.append(entry)
                logger.debug(f"添加 sldId -> slide{slide_num}")

            # 直接追加到sldIdLst末尾
            new_content = content.replace("</p:sldIdLst>", "".join(new_entries) + "</p:sldIdLst>")

            ppt_path.write_text(new_content, encoding="utf-8")
            logger.debug(f"更新了 presentation.xml")

        except Exception as e:
            logger.warning(f"更新presentation.xml失败: {e}")

    def _fix_font_references(self, slide_xml: str) -> str:
        """修复字体引用，避免乱码"""
        # 常见的Office字体映射问题：
        # "+mn-lt" 等引用需要对应到theme中定义的字体
        # 如果theme中没有定义，会显示为乱码或默认字体

        # 方案：将自定义字体引用替换为通用字体名称
        font_fixes = [
            # 替换Office内置字体引用为通用字体
            (' typeface="+mn-lt"', ' typeface="Arial"'),
            (' typeface="+mn-ea"', ' typeface="Arial"'),
            (' typeface="+mn-cs"', ' typeface="Arial"'),
            # 替换常见的问题字体
            (' typeface="Calibri"', ' typeface="Arial"'),
            (' typeface="Cambria"', ' typeface="Arial"'),
            (' typeface="Segoe UI"', ' typeface="Arial"'),
            (' typeface="Constantia"', ' typeface="Arial"'),
            (' typeface="Corbel"', ' typeface="Arial"'),
            (' typeface="Open Sans Light"', ' typeface="Arial"'),
            (' typeface="Open Sans"', ' typeface="Arial"'),
            (' typeface="Verdana"', ' typeface="Arial"'),
            (' typeface="Helvetica"', ' typeface="Arial"'),
            (' typeface="Tahoma"', ' typeface="Arial"'),
            (' typeface="Trebuchet MS"', ' typeface="Arial"'),
            (' typeface="Gill Sans"', ' typeface="Arial"'),
            (' typeface="Franklin Gothic"', ' typeface="Arial"'),
        ]

        for old_font, new_font in font_fixes:
            slide_xml = slide_xml.replace(old_font, new_font)

        return slide_xml

    def _extract_source_slide(self, source_pptx: str, slide_idx: int) -> Tuple[str, List]:
        """从源PPTX提取slide XML和媒体文件列表"""
        slide_name = f"ppt/slides/slide{slide_idx + 1}.xml"
        rels_name = f"ppt/slides/_rels/slide{slide_idx + 1}.xml.rels"

        slide_content = ""
        media_infos: List[Tuple[str, str]] = []

        try:
            with zipfile.ZipFile(source_pptx, "r") as z:
                if slide_name in z.namelist():
                    slide_content = z.read(slide_name).decode("utf-8")

                # 读取relationships
                if rels_name in z.namelist():
                    rels_content = z.read(rels_name).decode("utf-8")

                    # 提取所有媒体文件
                    for line in rels_content.split("</Relationship>"):
                        if "image" in line:
                            target_match = re.search(r'Target="../media/([^"]+)"', line)
                            if target_match:
                                target = target_match.group(1)
                                media_infos.append((f"ppt/media/{target}", target))

        except Exception as e:
            logger.error(f"读取源文件失败: {e}")

        return slide_content, media_infos

    def _get_max_rid(self) -> int:
        """获取最大rId"""
        max_rid = 0
        for rels_file in self.target_dir.rglob("*.rels"):
            try:
                content = rels_file.read_text(encoding="utf-8")
                rids = re.findall(r'Id="rId(\d+)"', content)
                for r in rids:
                    max_rid = max(max_rid, int(r))
            except Exception:
                continue
        return max_rid

    def _update_relationships(self, new_rels: List[Tuple[int, int]]):
        """更新presentation.xml.rels"""
        rels_path = self.target_dir / "ppt" / "_rels" / "presentation.xml.rels"
        if not rels_path.exists():
            logger.warning(f"找不到关系文件: {rels_path}")
            return

        content = rels_path.read_text(encoding="utf-8")

        # 添加新的slide relationships
        new_rel_lines = []
        for slide_num, rid in new_rels:
            line = f'  <Relationship Id="rId{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{slide_num}.xml"/>'
            new_rel_lines.append(line)

        content = content.replace(
            "</Relationships>", "\n".join(new_rel_lines) + "\n</Relationships>"
        )
        rels_path.write_text(content, encoding="utf-8")
        logger.debug(f"更新了 {len(new_rels)} 个slide relationships")

    def _repack_pptx(self, output_path: str):
        """重新打包PPTX"""
        logger.debug(f"重新打包PPTX: {output_path}")
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _dirs, files in os.walk(self.target_dir):
                for file in files:
                    file_path = Path(root) / file
                    arc_name = str(file_path.relative_to(self.target_dir))
                    z.write(file_path, arc_name)


class PPTXBuilder:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def create_enhanced_ppt(
        self,
        target_pptx_path: str,
        matched_pages: dict,
        output_filename: str = "target_with_sources.pptx",
        use_xml_method: bool = True,
    ) -> str:
        logger.info("创建增强版PPT（包含匹配的源页面）...")

        if use_xml_method:
            return self._create_enhanced_ppt_xml(target_pptx_path, matched_pages, output_filename)
        else:
            return self._create_enhanced_ppt_python_pptx(
                target_pptx_path, matched_pages, output_filename
            )

    def _create_enhanced_ppt_xml(
        self,
        target_pptx_path: str,
        matched_pages: dict,
        output_filename: str,
    ) -> str:
        output_path = os.path.join(self.output_dir, output_filename)

        # 收集所有要插入的slides，同时记录位置
        # 格式: (source_pptx, slide_idx, target_position)
        slides_to_add: List[Tuple[str, int, int]] = []

        for section_key, section_data in matched_pages.items():
            matches = section_data.get("matches", [])
            if not matches:
                continue

            section_idx = int(section_key.replace("section_", "")) - 1

            for match in matches:
                source_file = match["source_file"]
                source_page_num = (match.get("page") or match.get("page_number", 1)) - 1

                source_path = self._find_source_pptx(source_file)
                if not source_path:
                    logger.warning(f"  跳过: 未找到文件 {source_file}")
                    continue

                # 在section页后面插入
                slides_to_add.append((source_path, source_page_num, section_idx))

        # 按位置排序（在同位置的按顺序）
        slides_to_add.sort(key=lambda x: (x[2], slides_to_add.index(x) if False else x[2]))

        # 使用批处理copier
        copier = OpenXMLSlideCopier()

        # 按源文件分组传递
        slides_by_source: Dict[str, Tuple[List[int], List[int]]] = {}
        for source_path, slide_idx, target_pos in slides_to_add:
            if source_path not in slides_by_source:
                slides_by_source[source_path] = ([], [])
            slides_by_source[source_path][0].append(slide_idx)
            slides_by_source[source_path][1].append(target_pos)

        for source_path, (indices, positions) in slides_by_source.items():
            copier.add_slides(source_path, indices, positions)

        success = copier.execute(target_pptx_path, output_path)

        if success:
            logger.info(f"增强版PPT已保存: {output_path}")
        else:
            logger.error("创建PPT失败")

        return output_path

    def _find_source_pptx(self, source_file: str) -> Optional[str]:
        for pptx_path in self._find_all_pptx("data/sources"):
            if os.path.basename(pptx_path) == source_file:
                return pptx_path
        return None

    def _find_all_pptx(self, directory: str) -> list[str]:
        pptx_files = []
        for root, _dirs, files in os.walk(directory):
            for file in files:
                if file.endswith(".pptx"):
                    pptx_files.append(os.path.join(root, file))
        return sorted(pptx_files)

    def _create_enhanced_ppt_python_pptx(
        self,
        target_pptx_path: str,
        matched_pages: dict,
        output_filename: str,
    ) -> str:
        from pptx import Presentation

        prs = Presentation(target_pptx_path)
        source_ppt_cache: Dict[str, Presentation] = {}

        for pptx_path in self._find_all_pptx("data/sources"):
            source_ppt_cache[pptx_path] = Presentation(pptx_path)

        for section_key, section_data in matched_pages.items():
            matches = section_data.get("matches", [])
            if not matches:
                continue

            for match in matches:
                source_file = match["source_file"]
                source_page_num = (match.get("page") or match.get("page_number", 1)) - 1

                source_path = self._find_source_pptx(source_file, source_ppt_cache)
                if not source_path:
                    continue

                source_prs = source_ppt_cache[source_path]
                if source_page_num >= len(source_prs.slides):
                    continue

                source_slide = source_prs.slides[source_page_num]
                new_slide = prs.slides.add_slide(prs.slide_layouts[6])

                self._copy_slide_content(source_slide, new_slide)
                logger.info(f"  插入: {source_file} 第{source_page_num + 1}页")

        output_path = os.path.join(self.output_dir, output_filename)
        prs.save(output_path)
        logger.info(f"增强版PPT已保存: {output_path}")
        return output_path

    def _find_source_pptx(
        self,
        source_file: str,
        cache: Optional[dict] = None,
    ) -> Optional[str]:
        if cache:
            for pptx_path in cache:
                if os.path.basename(pptx_path) == source_file:
                    return pptx_path

        for pptx_path in self._find_all_pptx("data/sources"):
            if os.path.basename(pptx_path) == source_file:
                return pptx_path
        return None

    def _copy_slide_content(self, source_slide, target_slide):
        from pptx.enum.shapes import MSO_SHAPE

        for shape in source_slide.shapes:
            self._copy_shape(shape, target_slide)

    def _copy_shape(self, shape, target_slide):
        from pptx.enum.shapes import MSO_SHAPE

        try:
            if hasattr(shape, "text_frame") and shape.text_frame:
                self._copy_textbox(shape, target_slide)
            elif shape.shape_type == MSO_SHAPE.PICTURE:
                self._copy_picture(shape, target_slide)
            elif shape.shape_type == MSO_SHAPE.TABLE:
                self._copy_table(shape, target_slide)
        except Exception as e:
            logger.warning(f"复制shape失败: {e}")

    def _copy_textbox(self, shape, target_slide):
        try:
            left = shape.left
            top = shape.top
            width = shape.width
            height = shape.height

            tf = shape.text_frame
            new_shape = target_slide.shapes.add_textbox(left, top, width, height)
            new_tf = new_shape.text_frame
            new_tf.text = tf.text

            self._copy_shape_format(shape, new_shape)
        except Exception as e:
            logger.warning(f"复制文本框失败: {e}")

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
        except Exception as e:
            logger.warning(f"复制表格失败: {e}")

    def _copy_shape_format(self, src_shape, dst_shape):
        from pptx.dml.color import RGBColor

        try:
            if src_shape.fill.type == 1:
                dst_shape.fill.solid()
                if src_shape.fill.fore_color.rgb:
                    dst_shape.fill.fore_color.rgb = src_shape.fill.fore_color.rgb

            dst_shape.line.color.rgb = (
                src_shape.line.color.rgb if src_shape.line.color.rgb else RGBColor(0, 0, 0)
            )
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
