import argparse
import os
import sys

from loguru import logger
from tqdm import tqdm

from config.config import config
from src.image_analyzer import ImageAnalyzer
from src.indexer import Indexer
from src.matcher import Matcher
from src.pptx_parser import PPTXParser
from src.text_embedder import TextEmbedder
from src.vector_store import VectorStore


def setup_logger(log_file: str):
    logger.remove()
    log_format = (
        "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{message}</cyan>"
    )
    logger.add(sys.stdout, level="INFO", format=log_format)
    logger.add(
        log_file,
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
        rotation="10 MB",
    )
    logger.info("日志系统已启动")


def load_manual_sections(target_dir: str) -> list:
    manual_file = os.path.join(target_dir, ".section_pages")
    if os.path.exists(manual_file):
        with open(manual_file) as f:
            lines = f.readlines()
            pages = []
            for line in lines:
                line = line.strip()
                if line and line.isdigit():
                    pages.append(int(line) - 1)
            logger.info(f"加载手动指定section页码: {pages}")
            return pages
    return []


def get_api_config(args) -> tuple[str, str, str, str]:
    if args.use_silicon and config.silicon.api_key:
        logger.info("使用硅基流动API")
        return (
            config.silicon.api_base,
            config.silicon.api_key,
            config.silicon.vlm_model,
            config.silicon.llm_model,
        )
    elif args.use_silicon and not config.silicon.api_key:
        logger.warning("未设置SILICON_CLOUD_API_KEY，回退到本地API")
    return args.api_base, args.api_key, args.vlm_model, args.llm_model


def build_page_embeddings(
    pages: list,
    text_embedder: TextEmbedder,
    vector_store: VectorStore,
    api_key: str,
    vlm_model: str,
):
    logger.info("正在计算页面文本embedding...")

    pages_needing_embedding = []
    for page in pages:
        page_id = vector_store._compute_page_id(page.source_file, page.page_index)
        if page_id not in vector_store.metadata:
            pages_needing_embedding.append(page)

    logger.info(f"需要计算 {len(pages_needing_embedding)} 个页面的embedding")

    if pages_needing_embedding:
        all_texts = []
        page_mapping = []

        for page in pages_needing_embedding:
            combined_text = page.raw_text
            if page.texts:
                combined_text += " " + " ".join(page.texts)
            all_texts.append(combined_text)
            page_mapping.append(page)

        embeddings = text_embedder.batch_encode_concurrent(all_texts, batch_size=32)

        for i, (page, embedding) in enumerate(zip(page_mapping, embeddings)):
            page_id = vector_store._compute_page_id(page.source_file, page.page_index)
            file_mtime = os.path.getmtime(page.source_file_full)
            vector_store.add_text_embedding(
                source_file=page.source_file,
                page_index=page.page_index,
                page_number=page.page_number,
                raw_text=page.raw_text,
                texts=page.texts,
                embedding=embedding.tolist(),
                file_mtime=file_mtime,
            )

        vector_store.save()
        logger.info("文本embedding已保存到向量数据库")

    logger.info(f"向量数据库共有 {vector_store.get_count()} 个页面")


def main():
    parser = argparse.ArgumentParser(description="PPT内容智能匹配工具")
    parser.add_argument(
        "--api-base",
        type=str,
        default=config.local.api_base,
        help="API base URL (本地服务)",
    )
    parser.add_argument("--api-key", type=str, default=config.local.api_key, help="API key")
    parser.add_argument(
        "--use-silicon",
        action="store_true",
        help="使用硅基流动API (需要设置SILICON_CLOUD_API_KEY环境变量)",
    )
    parser.add_argument(
        "--vlm-model",
        type=str,
        default="Qwen/Qwen3-VL-32B-Instruct",
        help="VLM模型名称 (硅基流动: Qwen/Qwen3-VL-32B-Instruct)",
    )
    parser.add_argument(
        "--llm-model",
        type=str,
        default="Qwen/Qwen2.5-7B-Instruct",
        help="LLM模型名称 (硅基流动: Qwen/Qwen2.5-7B-Instruct)",
    )
    parser.add_argument(
        "--embed-model",
        type=str,
        default="Qwen/Qwen3-Embedding-4B",
        help="Embedding模型名称 (硅基流动: Qwen/Qwen3-Embedding-4B)",
    )
    parser.add_argument(
        "--use-api-embedding",
        action="store_true",
        help="使用硅基流动API进行Embedding (需要API key)",
    )
    parser.add_argument("--text-weight", type=float, default=0.35, help="文本相似度权重")
    parser.add_argument("--image-weight", type=float, default=0.35, help="图片相似度权重")
    parser.add_argument("--llm-weight", type=float, default=0.30, help="LLM判断权重")
    parser.add_argument("--threshold", type=float, default=0.3, help="相似度阈值")
    parser.add_argument("--max-matches", type=int, default=5, help="每个section最大匹配数")
    parser.add_argument(
        "--enhanced-ppt",
        action="store_true",
        help="生成增强版PPT（在每个section后插入匹配的源页面）",
    )
    parser.add_argument("--clear-cache", action="store_true", help="清除图片和向量缓存")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="增量模式：只处理新增/修改的PPT页面",
    )
    parser.add_argument("--sources-dir", type=str, help="源PPT目录")
    parser.add_argument("--target-dir", type=str, help="目标PPT目录")
    parser.add_argument("--output-dir", type=str, help="输出目录")
    args = parser.parse_args()

    api_base, api_key, vlm_model, llm_model = get_api_config(args)

    setup_logger(config.paths.log_file)

    if args.clear_cache:
        import shutil

        if os.path.exists(config.paths.image_cache_dir):
            shutil.rmtree(config.paths.image_cache_dir)
            os.makedirs(config.paths.image_cache_dir, exist_ok=True)
            logger.info("已清除图片缓存")

        vector_store_path = "data/.cache/vector_store"
        if os.path.exists(vector_store_path):
            shutil.rmtree(vector_store_path)
            logger.info("已清除向量数据库")

    logger.info("=" * 50)
    logger.info("PPT内容智能匹配工具启动")
    logger.info(f"API: {api_base}")
    logger.info("=" * 50)

    sources_dir = args.sources_dir or config.paths.sources_dir
    target_dir = args.target_dir or config.paths.target_dir
    output_dir = args.output_dir or config.paths.output_dir

    pptx_files = PPTXParser(config.paths.image_cache_dir).find_pptx_files(sources_dir)
    if not pptx_files:
        logger.error(f"未在 {sources_dir} 目录下找到PPT文件")
        sys.exit(1)

    logger.info(f"找到 {len(pptx_files)} 个源PPT文件")

    target_files = PPTXParser(config.paths.image_cache_dir).find_pptx_files(target_dir)
    if not target_files:
        logger.error(f"未在 {target_dir} 目录下找到目标PPT文件")
        sys.exit(1)

    target_pptx = target_files[0]
    logger.info(f"目标PPT: {target_pptx}")

    parser = PPTXParser(config.paths.image_cache_dir)

    logger.info("正在解析目标PPT的sections...")
    manual_pages = load_manual_sections(target_dir)
    sections = parser.extract_sections(target_pptx, manual_pages)

    if not sections:
        logger.warning("未识别到任何section，请检查目标PPT格式或手动指定section页码")
        logger.info("创建空的section列表...")
        sections = []

    logger.info(f"共识别 {len(sections)} 个sections")

    logger.info("正在解析所有源PPT页面...")
    all_pages = []
    for pptx_path in tqdm(pptx_files, desc="解析PPT"):
        pages = parser.extract_all_pages_with_images(pptx_path)
        all_pages.extend(pages)

    logger.info(f"共提取 {len(all_pages)} 个页面")

    logger.info("正在分析图片内容...")
    image_analyzer = ImageAnalyzer(api_base, api_key, vlm_model, max_workers=4)
    image_cache = image_analyzer.batch_analyze(all_pages)

    logger.info("正在初始化匹配引擎...")
    text_embedder = TextEmbedder(
        model_name=args.embed_model,
        api_base=api_base,
        api_key=api_key,
        use_api=args.use_api_embedding or config.embedding.use_api,
        max_workers=8,
    )

    embedding_dim = 2560 if args.use_api_embedding or config.embedding.use_api else 384
    vector_store = VectorStore(dimension=embedding_dim)

    if args.incremental:
        logger.info("增量模式：检查并更新页面embedding...")
        build_page_embeddings(all_pages, text_embedder, vector_store, api_key, vlm_model)
    else:
        logger.info("全量模式：清除旧数据并重新计算...")
        vector_store.clear()
        build_page_embeddings(all_pages, text_embedder, vector_store, api_key, vlm_model)

    logger.info("正在初始化Matcher...")
    matcher = Matcher(
        text_embedder=text_embedder,
        image_analyzer=image_analyzer,
        api_base=api_base,
        api_key=api_key,
        llm_model=llm_model,
        text_weight=args.text_weight,
        image_weight=args.image_weight,
        llm_weight=args.llm_weight,
        threshold=args.threshold,
        max_matches=args.max_matches,
        max_workers=4,
    )

    logger.info("开始匹配...")
    checkpoint_file = os.path.join(output_dir, ".checkpoint.json")
    results = {}

    if os.path.exists(checkpoint_file):
        try:
            import json

            with open(checkpoint_file) as f:
                results = json.load(f)
            completed = len(results)
            logger.info(f"从断点恢复，已完成 {completed}/{len(sections)} 个sections")
        except Exception as e:
            logger.warning(f"加载断点失败: {e}")
            results = {}
    else:
        results = {}

    for i, section in enumerate(tqdm(sections, desc="匹配Sections")):
        section_key = f"section_{section.page_index + 1}"
        if section_key in results:
            logger.info(f"Section {section.page_number}: 已完成，跳过")
            continue
        matches = matcher.match_section(section.content, all_pages, image_cache)
        results[section_key] = [
            {
                "source_file": m.source_file,
                "page_index": m.page_index,
                "page_number": m.page_number,
                "score": m.score,
                "reason": m.reason,
                "text_similarity": m.text_similarity,
                "image_similarity": m.image_similarity,
                "llm_confidence": m.llm_confidence,
            }
            for m in matches
        ]
        logger.info(f"Section {section.page_number}: 找到 {len(matches)} 个匹配")

        with open(checkpoint_file, "w") as f:
            import json

            json.dump(results, f, indent=2)

    logger.info("正在生成输出索引...")
    indexer = Indexer(output_dir)
    indexer.export_json(results, sections, "matching_index.json")
    indexer.export_excel(results, sections, "matching_report.xlsx")
    indexer.export_summary(results, sections)

    if os.path.exists(checkpoint_file):
        os.remove(checkpoint_file)

    if args.enhanced_ppt:
        logger.info("正在生成增强版PPT...")
        indexer.export_enhanced_ppt(target_pptx, results, sections, "target_with_sources.pptx")

    logger.info("=" * 50)
    logger.info("处理完成！")
    logger.info(f"结果文件: {output_dir}/matching_index.json")
    logger.info(f"报告文件: {output_dir}/matching_report.xlsx")
    if args.enhanced_ppt:
        logger.info(f"增强PPT: {output_dir}/target_with_sources.pptx")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
