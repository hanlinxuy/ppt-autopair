"""Streamlit web interface for PPT Tracking."""

import streamlit as st
import json
import os
from pathlib import Path

st.set_page_config(page_title="PPT 内容智能匹配工具", layout="wide")

CONFIG_FILE = "config.json"


def load_config() -> dict:
    """Load configuration from file."""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    return get_default_config()


def save_config(config: dict) -> None:
    """Save configuration to file."""
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_default_config() -> dict:
    """Get default configuration."""
    return {
        "use_silicon": False,
        "vlm_url": "https://api.siliconflow.cn/v1",
        "vlm_key": "",
        "vlm_model": "Qwen/Qwen3-VL-32B-Instruct",
        "llm_url": "https://api.siliconflow.cn/v1",
        "llm_key": "",
        "llm_model": "Qwen/Qwen2.5-7B-Instruct",
        "embed_use_api": True,
        "embed_url": "https://api.siliconflow.cn/v1",
        "embed_key": "",
        "embed_model": "Qwen/Qwen3-Embedding-4B",
        "text_weight": 0.35,
        "image_weight": 0.35,
        "llm_weight": 0.30,
        "threshold": 0.30,
        "max_matches": 5,
        "enhanced_ppt": True,
        "incremental": False,
        "clear_cache": False,
        "sources_dir": "",
        "target_dir": "",
        "output_dir": "",
    }


def run_matching(config: dict) -> None:
    """Run the matching task."""
    import subprocess
    import sys

    args = [
        sys.executable,
        "main.py",
        "--api-base",
        config["llm_url"],
        "--api-key",
        config["llm_key"],
        "--vlm-model",
        config["vlm_model"],
        "--llm-model",
        config["llm_model"],
        "--embed-model",
        config["embed_model"],
        "--text-weight",
        str(config["text_weight"]),
        "--image-weight",
        str(config["image_weight"]),
        "--llm-weight",
        str(config["llm_weight"]),
        "--threshold",
        str(config["threshold"]),
        "--max-matches",
        str(config["max_matches"]),
    ]

    if config["embed_use_api"]:
        args.append("--use-api-embedding")
    if config["enhanced_ppt"]:
        args.append("--enhanced-ppt")
    if config["incremental"]:
        args.append("--incremental")
    if config["clear_cache"]:
        args.append("--clear-cache")
    if config.get("use_silicon"):
        args.append("--use-silicon")

    if config.get("sources_dir"):
        args.extend(["--sources-dir", config["sources_dir"]])
    if config.get("target_dir"):
        args.extend(["--target-dir", config["target_dir"]])
    if config.get("output_dir"):
        args.extend(["--output-dir", config["output_dir"]])

    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    output_area = st.empty()
    log_text = ""

    for line in process.stdout:
        log_text += line
        output_area.code(log_text[-3000:], language="bash")

    process.wait()
    return process.returncode == 0


def main():
    """Main app."""
    st.title("📊 PPT 内容智能匹配工具")

    if "config" not in st.session_state:
        st.session_state.config = load_config()
    if "running" not in st.session_state:
        st.session_state.running = False
    if "logs" not in st.session_state:
        st.session_state.logs = ""

    config = st.session_state.config

    with st.sidebar:
        st.header("💾 配置操作")
        if st.button("保存配置"):
            save_config(config)
            st.success("配置已保存！")

        if st.button("加载配置"):
            st.session_state.config = load_config()
            st.rerun()

        if st.button("清除配置"):
            if os.path.exists(CONFIG_FILE):
                os.remove(CONFIG_FILE)
            st.session_state.config = get_default_config()
            st.rerun()

        st.divider()
        st.header("📁 结果文件")
        output_dir = Path("output")
        if output_dir.exists():
            for f in sorted(output_dir.iterdir()):
                if f.is_file():
                    st.markdown(f"- [{f.name}]({f.absolute()})")
        else:
            st.info("暂无结果文件")

    col1, col2 = st.columns([1.2, 1])

    with col1:
        st.subheader("🔷 API 配置")

        st.markdown("**VLM 模型 (图片分析)**")
        config["vlm_url"] = st.text_input("API URL", value=config["vlm_url"], key="vlm_url")
        config["vlm_key"] = st.text_input(
            "API Key", value=config["vlm_key"], type="password", key="vlm_key"
        )
        config["vlm_model"] = st.text_input("模型名称", value=config["vlm_model"], key="vlm_model")

        st.markdown("**LLM 模型 (匹配判断)**")
        config["llm_url"] = st.text_input("API URL", value=config["llm_url"], key="llm_url")
        config["llm_key"] = st.text_input(
            "API Key", value=config["llm_key"], type="password", key="llm_key"
        )
        config["llm_model"] = st.text_input("模型名称", value=config["llm_model"], key="llm_model")

        st.markdown("**Embed 模型 (文本嵌入)**")
        config["embed_use_api"] = st.checkbox(
            "使用 API 进行 Embedding", value=config["embed_use_api"], key="embed_use_api"
        )
        config["embed_url"] = st.text_input("API URL", value=config["embed_url"], key="embed_url")
        config["embed_key"] = st.text_input(
            "API Key", value=config["embed_key"], type="password", key="embed_key"
        )
        config["embed_model"] = st.text_input(
            "模型名称", value=config["embed_model"], key="embed_model"
        )

    with col2:
        st.subheader("⚙️ 匹配参数")
        config["text_weight"] = st.selectbox(
            "文本权重", [0.2, 0.3, 0.35, 0.4, 0.5], index=2, key="text_weight"
        )
        config["image_weight"] = st.selectbox(
            "图像权重", [0.2, 0.3, 0.35, 0.4, 0.5], index=2, key="image_weight"
        )
        config["llm_weight"] = st.selectbox(
            "LLM 权重", [0.1, 0.2, 0.3, 0.4], index=2, key="llm_weight"
        )
        config["threshold"] = st.selectbox(
            "相似度阈值", [0.2, 0.25, 0.3, 0.35, 0.4], index=2, key="threshold"
        )
        config["max_matches"] = st.selectbox(
            "最大匹配数", [3, 5, 10, 15], index=1, key="max_matches"
        )

        st.divider()

        config["enhanced_ppt"] = st.checkbox(
            "生成增强版 PPT", value=config["enhanced_ppt"], key="enhanced_ppt"
        )
        config["incremental"] = st.checkbox(
            "增量模式", value=config["incremental"], key="incremental"
        )
        config["clear_cache"] = st.checkbox(
            "清除缓存", value=config["clear_cache"], key="clear_cache"
        )

        st.divider()

        st.subheader("📂 路径配置")
        config["sources_dir"] = st.text_input(
            "源 PPT 目录", value=config["sources_dir"], key="sources_dir"
        )
        config["target_dir"] = st.text_input(
            "目标 PPT 目录", value=config["target_dir"], key="target_dir"
        )
        config["output_dir"] = st.text_input(
            "输出目录", value=config["output_dir"], key="output_dir"
        )

    st.divider()
    st.subheader("▶️ 运行")

    col_start, col_stop = st.columns([1, 1])

    with col_start:
        if not st.session_state.running:
            if st.button("开始匹配", type="primary", use_container_width=True):
                save_config(config)
                st.session_state.running = True
                st.session_state.logs = ""
                st.rerun()

    with col_stop:
        if st.session_state.running:
            if st.button("停止任务", type="secondary", use_container_width=True):
                st.session_state.running = False
                st.rerun()

    if st.session_state.running:
        st.info("正在运行...")
        st.code(st.session_state.logs[-3000:], language="bash")

        success = run_matching(config)
        st.session_state.running = False

        if success:
            st.success("✅ 匹配完成！")
        else:
            st.error("❌ 匹配失败！")

        st.rerun()


if __name__ == "__main__":
    main()
