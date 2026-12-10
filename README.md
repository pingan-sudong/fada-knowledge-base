# 法答网精选答问知识库

最高人民法院「法答网精选答问」的离线检索知识库 + Android APK。支持全文检索、按批次/部门法筛选、原文跳转官网，并提供官网增量同步脚本。

> **数据来源**：[最高人民法院官网](https://www.court.gov.cn/) 公开发布的「法答网精选答问」系列。截至 2026-12，共 40 批 178 条。第 18、27 批官网未单列，采用地方法院转载页补全并已在数据中标注来源。

## 目录结构

```
.
├── index.html          # 离线检索主界面（双击即可打开，无需服务器）
├── data.js             # 全量数据（window.FADA_DATA，178 条）
├── update.js           # 网页端更新逻辑（APK 内走原生网络）
├── MD问答库/           # 178 个独立 Markdown，按 40 个批次分目录
├── scripts/
│   ├── fetch_all.py    # 全量抓取 + 解析
│   ├── auto_update.py  # 增量同步（只抓官网新增批次）
│   └── all_qa.json     # 结构化数据源
└── apk/                # Android 安装包（见 Releases）
```

## 快速开始

### 1. 网页版
直接用浏览器打开 `index.html` 即可离线检索。支持：
- 关键词全文检索 + 高亮
- 按批次 / 部门法双模式筛选
- 展开查看答疑意见、咨询人、答疑专家
- 一键跳转最高法官网原文

### 2. Android App
从 [Releases](../../releases) 下载 APK 安装。App 内置全部数据，离线可查；顶部「检查官网更新」按钮可增量拉取新批次。

### 3. 数据更新
抓取脚本依赖 `requests` 和 `beautifulsoup4`：

```bash
pip install requests beautifulsoup4
python scripts/auto_update.py
```

脚本会自动发现官网新批次、解析后合并进 `all_qa.json`，并同步更新 `data.js` 和 `MD问答库`。幂等设计，重复运行不会污染已有数据。

## 数据字段

每条问答包含：`id`、`batch`（批次）、`batchTitle`、`topic`（部门法）、`date`（发布日期）、`question`、`answer`（答疑意见全文）、`consultant`（咨询人）、`expert`（答疑专家）、`url`（原文链接）、`source`（来源）。

部分早期批次官网原文未列明咨询人/专家，标注为「官网原文未列明」，答疑全文完整。

## ⚠️ 版权与免责声明

- 答疑意见著作权归**最高人民法院及答疑专家**所有。
- 本项目仅为**个人学习研究整理**，非官方发布，具体内容以官网原文为准。
- 转载、商用或再分发请自行评估授权风险。

## 更新日志

详见 [Releases](../../releases) 与提交历史。`auto_update.py` 每次运行会在 `scripts/update_log.txt` 留痕（该文件已被 .gitignore 排除，不入库）。

## License

代码部分 MIT License；数据部分见上方版权声明。
