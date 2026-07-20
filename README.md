# 世界模型论文自动挖掘器

## 👉 [点此打开在线网页（无需登录，任何人可访问）](https://wxx827.github.io/spatial-intelligence-world-models/)

> 在线检索库：**https://wxx827.github.io/spatial-intelligence-world-models/**
> 支持标题 / 作者 / 摘要 / 中文介绍全文搜索，以及主题、年份、类型、来源筛选，
> 每篇论文都有中文卡片并直达 arXiv / DOI / 项目页 / 代码。

[![打开网页](https://img.shields.io/badge/在线网页-GitHub%20Pages-2ea44f?style=for-the-badge)](https://wxx827.github.io/spatial-intelligence-world-models/)

一个可恢复、可审计的 Python 流水线：从 arXiv、OpenAlex、Semantic Scholar 和
Crossref 构建候选池，用 Unpaywall 补充开放获取地址，按世界模型六个方向筛选，
并只下载可验证的开放获取 PDF。

## 数据边界

- 默认目标为 500 篇 PDF，先召回更大的候选池，再分类、评分和配额筛选。
- 401/402/403 或没有可信 OA 地址的论文只保存元数据。
- 不抓取 Google Scholar，不绕过登录、验证码、付费墙或访问控制。
- arXiv 请求使用单连接并至少间隔 3.1 秒；其他来源也会限速、缓存和退避重试。

## Windows PowerShell 安装

```powershell
cd "C:\Users\wjx\Desktop\世界模型"
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

把 `.env` 中的值加载到当前终端。`UNPAYWALL_EMAIL` 是 Unpaywall 要求的联系邮箱；
OpenAlex Key 推荐填写；Semantic Scholar Key 可选。

```powershell
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*([^#][^=]*)=(.*)$') {
    [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), 'Process')
  }
}
```

OpenAlex Key 可从 <https://openalex.org/settings/api> 免费获取。不要提交 `.env`。

## 推荐运行顺序

先做小规模冒烟采集：

```powershell
world-paper-miner smoke --download-limit 25
```

检查以下内容：

- `data/exports/accepted.jsonl` 的相关性；
- `data/exports/review.jsonl` 的边界样本；
- `reports/collection_report.md` 的方向覆盖和失败原因；
- `papers/` 中 PDF 能否正常打开。

确认后执行完整流程：

```powershell
world-paper-miner all --per-query 40
```

完整流程可能持续较久。所有 API 响应和数据库状态均会缓存，可重复执行；已验证 PDF
不会覆盖下载。也可以分阶段运行：

```powershell
world-paper-miner discover --per-query 40
world-paper-miner enrich
world-paper-miner rank
world-paper-miner download
world-paper-miner verify
world-paper-miner report
```

如果某一步中断，重新执行该命令即可。下载阶段可先限制数量：

```powershell
world-paper-miner download --limit 50
```

若前 500 条中存在无法访问的 OA 镜像，可从高分 `review` 论文继续补齐，直到本地
通过校验的 PDF 总数达到 `target_count`：

```powershell
world-paper-miner download --backfill
world-paper-miner verify
world-paper-miner report
```

## 输出

- `data/catalog.sqlite`：主目录、去重别名、API 缓存和状态；
- `data/exports/papers.csv`：适合 Excel 的 UTF-8 BOM 表格；
- `data/exports/papers.jsonl`：完整机器可读记录；
- `data/exports/references.bib`：BibTeX；
- `data/exports/{accepted,review,rejected}.jsonl`：筛选清单；
- `papers/<方向>/`：按稳定 ID 命名且通过校验的 PDF；
- `reports/collection_report.md`：数量、分布、OA 成功率和失败摘要。

## 分类与调整

查询词、排除词、软配额、阈值、目标数和路径都在
`config/world_models.yaml`。六个默认方向为：

1. `foundations`
2. `model_based_rl`
3. `embodied_robotics`
4. `autonomous_driving`
5. `video_prediction_generation`
6. `spatial_intelligence`

评分是可解释规则组合，并写入每条记录的 `score_details`。它不是同行评审质量判断；
正式写综述前仍应人工复核 `accepted` 和 `review` 清单。

## 测试

```powershell
pytest
```

单元测试不访问网络。真实网络冒烟采集需显式运行上面的 `smoke` 命令，以免消耗 API
额度或误触发限流。

## 空间智能综述语料库

当前配置以李飞飞与 World Labs 所讨论的 spatial intelligence 为主线，覆盖：

- 3D/4D 场景表征与重建；
- 空间推理、认知地图与空间记忆；
- 视频和可交互世界生成；
- 物理动态与神经模拟；
- 具身智能、机器人与生成式仿真；
- 数据集、评测和综述。

`Marble`、`World API` 等产业项目会显示在网站的“项目与观点资料”区域，但不会被
计作学术论文。

增量构建 1,000 篇综述语料：

```powershell
world-paper-miner discover --per-query 100
world-paper-miner rank
world-paper-miner download
world-paper-miner verify
world-paper-miner download --backfill
world-paper-miner verify
world-paper-miner rank
world-paper-miner summarize
world-paper-miner review-report
world-paper-miner report
world-paper-miner build-site
```

也可使用 `world-paper-miner review-all --per-query 100` 运行完整增量流程。

默认 `summarize` 生成有证据约束的抽取式论文卡片。它只使用摘要或 PDF 前三页；
缺失信息会写“摘要未说明”，不会猜测实验数字。配置 `.env` 中的 OpenAI 兼容接口后，
可执行以下命令做中文精炼：

```powershell
world-paper-miner summarize --llm --force
```

每次 LLM 请求的证据摘录和摘要来源会保存在 SQLite 中，以便核查。

### 打开本地检索网站

```powershell
cd site
python -m http.server 8000
```

浏览器访问 <http://localhost:8000>。网站支持标题、作者、摘要、中文介绍全文搜索，
以及主题、年份、论文类型、本地 PDF 状态、最新程度和引用数筛选。论文详情页提供
本地 PDF、arXiv、DOI、项目页和代码链接。

综述写作材料位于：

- `reports/spatial_intelligence_review_outline.md`
- `data/exports/papers.csv`
- `data/exports/papers.jsonl`
- `data/exports/references.bib`
- `site/data/papers.json`
