# PPT内容智能匹配工具

从多个源PPT中智能匹配与目标PPT各section相关的页面。

## 功能特性

- **PPTX解析**: 提取文本和图片
- **多模态分析**: 文本(Embedding) + 图片(VLM)
- **智能匹配**: 加权综合评分 + LLM最终判断
- **输出索引**: JSON + Excel格式

## 快速开始

### 1. 安装依赖

```bash
uv sync
```

### 2. 启动 Web 界面

```bash
./run_web.sh
```

浏览器会自动打开 http://127.0.0.1:8501

### 3. 配置和使用

在 Web 界面中：
1. 填写 API 配置（VLM、LLM、Embed）
2. 配置匹配参数
3. 配置路径（源目录、目标目录、输出目录）
4. 点击"开始匹配"

## 项目结构

```
ppt_tracking/
├── pyproject.toml           # uv项目配置
├── streamlit_app.py         # Web界面入口
├── run_web.sh               # Web界面启动脚本
├── main.py                  # 命令行入口
├── run.sh                   # 命令行启动脚本
├── src/
│   ├── pptx_parser.py       # PPT解析
│   ├── image_analyzer.py    # 图片分析(VLM)
│   ├── text_embedder.py     # 文本向量化
│   ├── matcher.py           # 匹配引擎
│   └── indexer.py           # 输出索引
├── data/
│   ├── sources/             # 源PPT
│   ├── target/              # 目标PPT
│   └── .cache/images/       # 图片缓存
├── output/                  # 输出目录
└── config.json              # 用户配置
```

## 默认 API 配置

| 配置项 | 默认值 |
|--------|--------|
| API URL | `https://api.siliconflow.cn/v1` |
| VLM 模型 | `Qwen/Qwen3-VL-32B-Instruct` |
| LLM 模型 | `Qwen/Qwen2.5-7B-Instruct` |
| Embed 模型 | `Qwen/Qwen3-Embedding-4B` |

## 输出文件

- `output/matching_index.json` - JSON格式索引
- `output/matching_report.xlsx` - Excel报告
- `output/summary.json` - 摘要统计
- `output/target_with_sources.pptx` - 增强版PPT（可选）

## 手动指定Sections

如果自动识别不准，可以在`data/target/`目录创建`.section_pages`文件：

```bash
# 每行一个页码（从1开始）
echo -e "1\n3\n5" > data/target/.section_pages
```

## 命令行使用

```bash
python main.py \
  --api-base https://api.siliconflow.cn/v1 \
  --vlm-model Qwen/Qwen3-VL-32B-Instruct \
  --llm-model Qwen/Qwen2.5-7B-Instruct \
  --text-weight 0.35 \
  --image-weight 0.35 \
  --llm-weight 0.30 \
  --threshold 0.30 \
  --max-matches 5
```
