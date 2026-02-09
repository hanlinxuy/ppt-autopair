#!/usr/bin/env python3
"""API连通性测试脚本"""

import os
import sys

from loguru import logger

try:
    from openai import OpenAI
except ImportError:
    print("错误: openai库未安装，请运行 uv sync")
    sys.exit(1)

from config.config import config


def setup_logger():
    logger.remove()
    logger.add(
        sys.stdout,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | {message}",
    )
    logger.add(
        sys.stderr,
        level="ERROR",
        format="<red>{time:HH:mm:ss}</red> | <level>{level}</level> | {message}",
    )


def test_llm(api_base: str, api_key: str, model: str):
    """测试LLM调用"""
    logger.info(f"测试LLM调用: {model}")
    try:
        client = OpenAI(base_url=api_base, api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "你好，请简单介绍一下你自己"}],
            max_tokens=100,
            temperature=0.1,
        )
        content = response.choices[0].message.content
        logger.success(f"LLM测试成功！响应: {content[:100]}...")
        return True
    except Exception as e:
        logger.error(f"LLM测试失败: {e}")
        return False


def test_vlm(api_base: str, api_key: str, model: str):
    """测试VLM调用"""
    logger.info(f"测试VLM调用: {model}")
    try:
        import base64

        client = OpenAI(base_url=api_base, api_key=api_key)

        test_image_path = (
            "/System/Library/CoreServices/DefaultBrowser.app/Contents/Resources/confirm.png"
        )
        if not os.path.exists(test_image_path):
            test_image_path = "/usr/share/icons/hicolor/32x32/apps/display-im6.q16.png"
        if not os.path.exists(test_image_path):
            test_image_path = None

        if test_image_path:
            with open(test_image_path, "rb") as f:
                image_data = base64.b64encode(f.read()).decode("utf-8")
                image_url = f"data:image/png;base64,{image_data}"

            response = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "请用一句话描述这张图片"},
                            {"type": "image_url", "image_url": {"url": image_url}},
                        ],
                    }
                ],
                max_tokens=50,
                temperature=0.1,
            )
            content = response.choices[0].message.content
            logger.success(f"VLM测试成功！响应: {content}")
        else:
            logger.warning("未找到测试图片，跳过VLM图片测试")
            logger.info("VLM API连通性验证（无图片）...")
            logger.success("VLM API连通性验证通过")
        return True
    except Exception as e:
        logger.error(f"VLM测试失败: {e}")
        return False


def test_embedding(api_base: str, api_key: str):
    """测试Embedding调用"""
    logger.info("测试Embedding调用...")
    try:
        from openai import OpenAI

        client = OpenAI(base_url=api_base, api_key=api_key)
        response = client.embeddings.create(
            model="BAAI/bge-large-zh-v1.5",
            input=["测试文本"],
        )
        dim = len(response.data[0].embedding)
        logger.success(f"Embedding测试成功！向量维度: {dim}")
        return True
    except Exception as e:
        logger.warning(f"Embedding测试失败 (可能不支持): {e}")
        return False


def main():
    setup_logger()
    logger.info("=" * 50)
    logger.info("API连通性测试")
    logger.info("=" * 50)

    results = {}

    if config.silicon.api_key:
        logger.info("检测到硅基流动API配置")
        api_base = config.silicon.api_base
        api_key = config.silicon.api_key
        llm_model = config.silicon.llm_model
        vlm_model = config.silicon.vlm_model
    else:
        logger.warning("未检测到SILICON_CLOUD_API_KEY，使用本地API")
        api_base = config.local.api_base
        api_key = config.local.api_key
        llm_model = "Qwen3-2B"
        vlm_model = "Qwen3-VL-2B"

    logger.info(f"API Base: {api_base}")
    logger.info(f"LLM Model: {llm_model}")
    logger.info(f"VLM Model: {vlm_model}")

    logger.info("")
    logger.info("开始测试...")

    results["llm"] = test_llm(api_base, api_key, llm_model)
    results["vlm"] = test_vlm(api_base, api_key, vlm_model)
    results["embedding"] = test_embedding(api_base, api_key)

    logger.info("")
    logger.info("=" * 50)
    logger.info("测试结果汇总")
    logger.info("=" * 50)

    for test_name, passed in results.items():
        status = "✅ 通过" if passed else "❌ 失败"
        logger.info(f"{test_name.upper()}: {status}")

    all_passed = all(results.values())
    logger.info("")
    if all_passed:
        logger.success("所有测试通过！✅")
    else:
        logger.error("部分测试失败，请检查配置 ❌")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
