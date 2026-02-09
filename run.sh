#!/bin/bash
set -e

echo "=========================================="
echo "PPT内容智能匹配工具"
echo "=========================================="

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "创建虚拟环境..."
    uv venv .venv
fi

source .venv/bin/activate

echo "安装依赖..."
uv sync

echo ""
echo "使用说明:"
echo "  - 确保 mlx-lm 服务已启动: mlx_lm serve --model Qwen3-VL-2B --port 8000"
echo "  - 将源PPT放入: data/sources/"
echo "  - 将目标PPT放入: data/target/"
echo ""
echo "运行:"
echo "  python main.py"
echo ""
echo "可选参数:"
echo "  --api-base       API地址 (默认: http://localhost:8000/v1)"
echo "  --vlm-model      VLM模型 (默认: Qwen3-VL-2B)"
echo "  --llm-model      LLM模型 (默认: Qwen3-2B)"
echo "  --clear-cache    清除图片缓存"
echo ""

read -p "是否立即运行? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    python main.py "$@"
fi
