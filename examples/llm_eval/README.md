# Experiment 4: LLM Text Extraction Evaluation (Snapshots & Failure Analysis)

本目录用于存放实验 4（可选 LLM 文本抽取评估）的脱敏输入文本、真实 API 运行后的抽取快照 YAML、人工标注 Gold Graph 及失败案例分析。

## 运行步骤（配置临时环境变量，切勿写入仓库）

```powershell
$env:REVIEWGRAPH_API_KEY="your-key"
$env:REVIEWGRAPH_BASE_URL="https://api.openai.com/v1"
$env:REVIEWGRAPH_MODEL="gpt-4o-mini"

python -m reviewgraph.cli extract examples/llm_eval/<sample>.txt --out examples/llm_eval/<sample>_extracted.yaml --scope excerpt
python -m reviewgraph.cli check examples/llm_eval/<sample>_extracted.yaml --report examples/llm_eval/<sample>_report.md
```

> 安全提醒：所有落盘快照均须确认不含 API Key、账号或个人隐私信息；抽取器强制将 `scope` 限定为 `excerpt` 或 `idea`，绝不自动升级为 `reviewed`。
