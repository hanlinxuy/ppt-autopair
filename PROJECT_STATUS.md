# PPT内容智能匹配工具 - 项目状态

## 项目目标

从多个源PPT中智能匹配与目标PPT各section相关的页面，生成包含匹配素材的增强版PPT。

## 当前状态

### ✅ 已完成

- PPT解析（文本+图片提取）
- 硅基流动API集成
- Qwen3-Embedding-4B (2560维) 文本向量化
- Qwen/Qwen3-VL-32B-Instruct VLM模型配置
- LLM智能匹配（关键词初筛 + LLM判断）
- JSON/Excel输出
- PPT增强版生成（基本功能）

### ⚠️ 待修复问题

1. **Section识别问题** - 目标PPT有5页，但只识别到1页
   - 原因: `_is_section_page` 字数限制200字太严格
   - 修复: 已调整为500字

2. **匹配来源单一** - 只从第一个文件匹配，未充分利用所有源PPT
   - 原因: 关键词过滤太严格，keyword_limit=100太小
   - 修复: 调整为200，增加fallback

3. **PPT增强功能异常** - shape复制失败警告
   - 原因: `MSO_SHAPE.TEXT_BOX` 等枚举在新版python-pptx中不存在
   - 修复: 改用 `hasattr(shape, 'text_frame')` 判断

## 技术架构

### 核心模块

| 模块 | 文件 | 功能 |
|------|------|------|
| PPT解析 | `src/pptx_parser.py` | 提取文本和图片 |
| 图片分析 | `src/image_analyzer.py` | VLM图片理解 |
| 文本向量化 | `src/text_embedder.py` | Embedding API/本地 |
| 匹配引擎 | `src/matcher.py` | 关键词过滤 + LLM判断 |
| 索引输出 | `src/indexer.py` | JSON/Excel导出 |
| PPT构建 | `src/pptx_builder.py` | 复制页面内容 |

### 配置 (`config/config.py`)

```python
# 硅基流动配置
vlm_model: "Qwen/Qwen3-VL-32B-Instruct"
llm_model: "Qwen/Qwen2.5-7B-Instruct"
embedding_model: "Qwen/Qwen3-Embedding-4B"  # 2560维

# 匹配权重
text_weight: 0.35
image_weight: 0.35
llm_weight: 0.30
```

### 使用方式

```bash
# 使用硅基流动 + API Embedding + 生成增强PPT
python main.py --use-silicon --use-api-embedding --enhanced-ppt --max-matches 5
```

## 数据情况

### 源PPT (17个)
- `01_Deloitte_SOC Proposal_FINAL...` - 121页
- `Deloitte MSSP Response (1)_C.pptx` - 165页
- `CyberSecurityServices_Proposal...` - 104页
- 其他14个PPT - 共约1002页

### 目标PPT (5页)
1. Endpoint Security
2. Incident Response & Forensics
3. Compliance & Reporting
4. Cloud Security
5. Vulnerability Management

## 待完成

1. [ ] 验证Section识别修复（应识别5个section）
2. [ ] 验证多文件匹配（应从多个文件找匹配）
3. [ ] 修复PPT增强功能（消除警告）
4. [ ] 完整测试运行

## 下一步操作

```bash
# 1. 运行修复后的版本
cd /Users/hanlinxuy/Documents/CodeSpace/ppt_tracking
source .venv/bin/activate
python main.py --use-silicon --use-api-embedding --enhanced-ppt --max-matches 5

# 2. 验证输出
# - matching_index.json 应有5个sections
# - 匹配结果应来自多个源文件
# - target_with_sources.pptx 应包含增强内容
```

## 文件清单

```
ppt_tracking/
├── pyproject.toml           # uv项目配置
├── main.py                  # 主入口
├── run.sh                   # 启动脚本
├── README.md                # 使用说明
├── config/config.py         # 配置
├── src/
│   ├── pptx_parser.py       # PPT解析（需验证修复）
│   ├── image_analyzer.py    # VLM图片分析
│   ├── text_embedder.py     # Embedding (2560维)
│   ├── matcher.py           # 匹配引擎（需验证修复）
│   ├── indexer.py           # 输出索引
│   └── pptx_builder.py      # PPT构建（需验证修复）
├── data/
│   ├── sources/             # 17个源PPT
│   ├── target/              # 目标PPT (5页)
│   └── .cache/images/       # 图片缓存
└── output/                  # 输出目录
```
