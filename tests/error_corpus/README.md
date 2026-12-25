# Keryx 构建期故障语料

这是**只存在于构建/测试阶段**的故障语料，不随应用打包，也不在运行时读取。
目的：验证文件格式识别、工作区级纠错、根因排序和修复建议，并为后续训练/评测准备带标签数据。

## 为什么有这个目录

真实开发中，最难处理的往往不是单条错误，而是：

- 扩展名和内容不一致（例如 HTML 保存为 `.json`）；
- 一个根因引发几百条派生错误；
- 单文件看不见的跨文件 import / include / 大小写问题；
- 编译器不报错、但语义有问题的代码（可变默认参数、闭包晚绑定、`==`、阻塞赋值、虚析构）。

语料刻意同时包含 **正确版本** 和 **错误版本**，并要求给出根因而不是逐条报错。

## 目录

```text
tests/error_corpus/
├── manifest.json          # 带根因/修复/参考的标签
├── SOURCES.md             # 官方文档/规范来源
├── cases/                 # 每个 case 含 broken/ 和 fixed/
├── file_identity.py       # 文件内容/扩展名探测原型
├── collect_features.py    # 采集特征与 Keryx 工作区结果
├── collected/             # 生成的 JSONL，用于训练或评测
└── README.md
```

## 运行

```bash
# 只采集本目录的格式探测和标签
.venv/bin/python tests/error_corpus/collect_features.py   --output tests/error_corpus/collected/features.jsonl

# 同时采集 Keryx 工作区分析结果
.venv/bin/python tests/error_corpus/collect_features.py   --with-keryx   --output tests/error_corpus/collected/features.jsonl
```

## 如何使用

- **评测**：看 `should_flag`、根因命中、误报率、派生错误数量；
- **根因排序**：把 `expected_root_cause` 作为标签；
- **修复验证**：比较 `broken/` 和 `fixed/` 的分析结果；
- **训练**：把特征和标签做根因分类/排序，不建议先微调大模型。

## 注意

- 不要把本目录的错误文件当成产品示例；
- 不要把 `broken/` 里的 Python 文件通过 `pytest` 自动收集（文件名不含 `test_`）；
- 不要把 LLM 生成的解释当作标签，标签应来自注入动作、编译器或人工验证。


## 自动扩展与根因模型

- `inject_faults.py`：把 20 个种子扩展成 500 个变体；按 base case 切分，避免同一模板的变体泄漏到测试集。
- `collect_features.py --manifest ... --cases-dir ...`：对变体采集格式、探针和工作区诊断。
- `train_root_cause.py`：在 500 个变体上训练一个小型多项式逻辑回归，作为根因排序基线。
- `collected/generated_features.jsonl`、`collected/root_cause_model.json`：采集结果和模型权重。

当前基线（变体级切分，根因类别在训练集中都出现过）测试准确率约 85%；这不等于“遇到全新根因也能泛化”。真实的新根因需要人工标注、工具验证和更多项目级样本。
