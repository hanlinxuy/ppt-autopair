import os
import re
import zipfile
from dataclasses import dataclass, field

from loguru import logger
from pptx import Presentation


@dataclass
class PageContent:
    source_file: str
    source_file_full: str = ""
    page_index: int = 0
    page_number: int = 0
    texts: list[str] = field(default_factory=list)
    image_paths: list[str] = field(default_factory=list)
    raw_text: str = ""


@dataclass
class Section:
    page_index: int
    page_number: int
    content: str
    is_manual: bool = False


class PPTXParser:
    def __init__(self, image_cache_dir: str):
        self.image_cache_dir = image_cache_dir
        os.makedirs(image_cache_dir, exist_ok=True)

    def extract_all_pages(self, pptx_path: str) -> list[PageContent]:
        logger.info(f"正在解析: {pptx_path}")
        prs = Presentation(pptx_path)
        pages = []

        for page_idx, slide in enumerate(prs.slides):
            content = self._extract_single_page(slide, pptx_path, page_idx)
            pages.append(content)

        logger.info(f"解析完成: {len(pages)} 页")
        return pages

    def _extract_single_page(self, slide, pptx_path: str, page_idx: int) -> PageContent:
        texts = []
        image_paths = []
        text_content = []

        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                text = shape.text.strip()
                texts.append(text)
                text_content.append(text)

        return PageContent(
            source_file=os.path.basename(pptx_path),
            source_file_full=pptx_path,
            page_index=page_idx,
            page_number=page_idx + 1,
            texts=texts,
            image_paths=image_paths,
            raw_text="\n".join(text_content),
        )

    def extract_all_pages_with_images(self, pptx_path: str) -> list[PageContent]:
        logger.info(f"正在解析（含图片）: {pptx_path}")
        prs = Presentation(pptx_path)

        self._extract_image_map_from_pptx(pptx_path)
        rid_to_image = self._extract_rid_mapping(pptx_path)

        pages = []

        for page_idx, slide in enumerate(prs.slides):
            texts = []
            image_paths = []
            text_content = []

            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():  # type: ignore[union-attr]
                    text = shape.text.strip()  # type: ignore[union-attr]
                    texts.append(text)
                    text_content.append(text)

            page_rids = self._extract_page_image_rids(slide, pptx_path, page_idx)
            for rid in page_rids:
                if rid in rid_to_image:
                    image_paths.append(rid_to_image[rid])

            pages.append(
                PageContent(
                    source_file=os.path.basename(pptx_path),
                    source_file_full=pptx_path,
                    page_index=page_idx,
                    page_number=page_idx + 1,
                    texts=texts,
                    image_paths=image_paths,
                    raw_text="\n".join(text_content),
                )
            )

        logger.info(f"解析完成: {len(pages)} 页")
        return pages

    def _extract_page_image_rids(self, slide, pptx_path: str, page_idx: int) -> list[str]:
        rids = []

        try:
            slide_xml_path = f"ppt/slides/slide{page_idx + 1}.xml"

            with zipfile.ZipFile(pptx_path, "r") as z:
                if slide_xml_path in z.namelist():
                    content = z.read(slide_xml_path).decode("utf-8")
                    rids = re.findall(r'r:embed="(rId\d+)"', content)

        except Exception as e:
            logger.debug(f"提取页面rId失败: {e}")

        return rids

    def _extract_rid_mapping(self, pptx_path: str) -> dict[str, str]:
        rid_to_image: dict[str, str] = {}

        try:
            with zipfile.ZipFile(pptx_path, "r") as z:
                rels_files = [
                    n
                    for n in z.namelist()
                    if n.startswith("ppt/slides/_rels/slide") and n.endswith(".xml.rels")
                ]

                for rels_file in rels_files:
                    content = z.read(rels_file).decode("utf-8")

                    slide_num = re.search(r"slide(\d+)\.xml\.rels", rels_file)
                    if not slide_num:
                        continue

                    for line in content.split("</Relationship>"):
                        if (
                            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"'
                            in line
                        ):
                            match = re.search(r'Id="(rId\d+)"', line)
                            target_match = re.search(r'Target="../media/([^"]+)"', line)
                            if match and target_match:
                                rid = match.group(1)
                                image_file = target_match.group(1)
                                rid_to_image[rid] = image_file

        except Exception as e:
            logger.debug(f"提取rId映射失败: {e}")

        return rid_to_image

    def _extract_image_map_from_pptx(self, pptx_path: str) -> dict[str, str]:
        image_map: dict[str, str] = {}

        try:
            with zipfile.ZipFile(pptx_path, "r") as z:
                image_files = [
                    n for n in z.namelist() if n.startswith("ppt/media/") and self._is_image_file(n)
                ]

                for img_path in image_files:
                    image_data = z.read(img_path)
                    filename = os.path.basename(img_path)
                    cache_path = os.path.join(self.image_cache_dir, filename)

                    with open(cache_path, "wb") as f:
                        f.write(image_data)

                    image_map[filename] = cache_path

        except Exception as e:
            logger.debug(f"从pptx提取图片失败: {e}")

        return image_map

    def _is_image_file(self, filename: str) -> bool:
        return filename.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"))

    def extract_sections(
        self, pptx_path: str, manual_pages: list[int] | None = None
    ) -> list[Section]:
        logger.info(f"正在识别sections: {pptx_path}")
        prs = Presentation(pptx_path)
        sections = []
        manual_pages = manual_pages or []

        manual_page_set = set(manual_pages)

        for page_idx, slide in enumerate(prs.slides):
            text_content = []

            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():  # type: ignore[union-attr]
                    text_content.append(shape.text.strip())  # type: ignore[union-attr]

            full_text = "\n".join(text_content)
            text_len = len(full_text.strip())

            is_manual = page_idx in manual_page_set
            is_likely_section = self._is_section_page(text_content, text_len)

            if is_manual or (is_likely_section and text_len > 0):
                sections.append(
                    Section(
                        page_index=page_idx,
                        page_number=page_idx + 1,
                        content=full_text.strip(),
                        is_manual=is_manual,
                    )
                )
                logger.info(f"识别到Section: 页码 {page_idx + 1}, 字数 {text_len}")

        logger.info(f"共识别 {len(sections)} 个sections")
        return sections

    def _is_section_page(self, texts: list[str], text_len: int) -> bool:
        if text_len < 10 or text_len > 500:
            return False

        if len(texts) == 0:
            return False

        first_line = texts[0] if texts else ""
        return not any(
            indicator in first_line.lower() for indicator in ["目录", " agenda", "议程", "contents"]
        )

    def find_pptx_files(self, directory: str) -> list[str]:
        pptx_files = []
        for root, _dirs, files in os.walk(directory):
            for file in files:
                if file.endswith(".pptx"):
                    pptx_files.append(os.path.join(root, file))
        return sorted(pptx_files)
