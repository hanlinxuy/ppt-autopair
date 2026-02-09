#!/bin/bash
set -e

echo "=========================================="
echo "PPT 内容智能匹配工具 - Web 界面"
echo "=========================================="

cd "$(dirname "$0")"

# 检查并安装依赖
if [ ! -d ".venv" ]; then
    echo "创建虚拟环境..."
    uv venv .venv
fi

source .venv/bin/activate

echo "安装依赖..."
uv sync

echo ""
echo "=========================================="
echo "启动 Web 服务..."
echo "=========================================="
echo ""
echo "请在浏览器中访问: http://127.0.0.1:8501"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""
echo "=========================================="
echo ""

# 启动 Streamlit
uv run streamlit run streamlit_app.py
