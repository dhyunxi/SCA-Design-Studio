# 本地建模参考库

本库随工作台一起安装。生成时按用途选取少量方法和表项，建模和复核由程序执行。返修时可按故障类型读取 SimpleCADAPI 随包文档的相关段落。

## 按任务查阅资料

[skill_navigation.py](skill_navigation.py) 提供新建单件、装配、改参数、改局部特征、测量、返修和导出七个任务入口。上下文只携带推荐入口及方法路径；推荐可以换选，不是必须执行的指令，也不要求用户确认内部步骤。

资料通过现有工作区工具访问，以下是工具的 `ids` 示例：

1. `read_file ["skills/index.json"]` 查看任务与方法索引；`read_file ["skills/tasks/assembly.md"]` 查看任务输入、方法及能力边界。
2. `read_file ["skills/methods/fit.json"]` 查轴孔方法。卡中的 `references` 给出来源ID、可读路径与是否有本地正文。
3. 对所需引用执行 `read_file ["skills/references/<卡片返回的ID>.md", "1", "80"]`，需要更多内容时继续读取后续行。不要自行猜ID。
4. 连接卡位于 `skills/connections/<id>.json`；返修先读 `skills/repair/index.json`，再读如 `skills/repair/boolean.json`。

`skills/` 是虚拟只读目录。索引列出七个任务、19条方法、启用的连接卡和16个返修主题，正文直到读取时才写入本轮工作副本。`list_files ["skills/"]` 不预读正文；`search_files` 只搜索已经加载的资料。当前可加载范围是登记方法所引用的本地指南及返修主题，不是整个上游资料目录。原有少量方法建议和相关预防摘录继续保留，不会每轮发送全套手册。

本地引用按 `sources.json` / `sca-sources.json` 中的固定SHA-256核对。SCA正文优先取工作区的固定文档，发布包可回退到SDK随包文档；任一已找到版本的摘要不符时明确报错，不静默换版本。缺失正文、链接来源和未登记路径均返回错误；该工具不下载资料、不运行参考脚本。外部build123d/CadQuery示例仍需适配为SCA后试建。

本轮 `inputs/skill_selection.json` 保存当前推荐与作用范围，`run/skills.json` 保存实际 `read_file` 的成功、空返回或失败、请求行段、是否截断、返回字符数、来源版本及摘要；`run/tools.json` 和候选 `trace.workspace_tools` 同时保留读取事件。未提供目标时范围留空，不猜测已作用的部件。读取只证明提供了哪些文本，执行、几何和交付结果继续分别查看 `run/check.json`、`run/rehearsal.json` 及版本验收记录。

## 发现错误与返修

- [返修手册](repair_book.py) 把 SDK 的错误处理、布尔工具、装配定位等内容组织成 16 个主题。生成时按需求提供少量预防提示，出错后再给对应段落及来源。
- [切除检查](cut_checks.py) 在试建进程里检查独立刀具、明确声明的孔数、贯穿基体的盲孔和未用于建模的腔深参数。对同一轴线的阶梯孔按轴线计数。限制在可辨认的命名切除步骤和轴向圆柱面，无法从缺失的需求推测全部设计意图。
- [外形估算复核](estimates.py) 只对未锁定、没有外部尺寸依据的自估值开放更正。重算公式后用两组改变过的参数完整试建，不接受直接填入当前实测常数。
- [外部安装基准](mounting.py) 区分共用外部安装面的导向座和应该直接连接的零件。检查安装孔、基准、滑动件和行程，不凭名称推断固定。

## 连接方法

- [连接目录](connections/index.json) 管理十张卡的编号、状态、版本、适用词和来源。详见[维护说明](connections/README.md)。
- [选择方法](linkbook.py) 读本轮需求、澄清回答、已有组件和限制，向助手提供最多三张连接卡的做法。已有模型实测的接口摘要可供下一轮使用。
- [接口构造](joinery.py) 把实测位置展开为可重建的 SimpleCADAPI 并集和差集。更改已选零件时，按原件几何冻结保护范围。
- [独立复核](linkfit.py) 检查导向、轴孔、圆榫和支承。正式结果重新读取 STEP，提案、试调和导出各有独立检查。卡片中的文字不能使几何通过。

## 其他资料

- [操作手册](sca-design-playbook/SKILL.md)说明什么时候该选结构、查表、暂停或验收。
- [methods.json](methods.json) 有 19 条自行整理的中文方法。每条包括适用情况、可选做法、容易做错的地方、验证关系和来源。设计选择由项目提出，来源支持其中的方法，不为每一句建议背书。
- [handbook.py](handbook.py) 负责接收模型的动作和引文建议，限制一次返回的条目，精确查表并记录出处。查表只返回参考值或待选项。并未把整套上游指南发给模型。
- [control.py](control.py) 接受主程序给出的已确认要求、可用能力、参数与表列对应、独立实测结果。检查允许采取的动作、数据来源、过期证据、失败重试及同一状态的标量冲突。对参数的语义对应和实际测量均依赖调用方。

## 哪些材料从哪里来

| 固定来源 | 保存和使用方式 | 内容许可 |
|---|---|---|
| [SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI/tree/389d430667679d5fda3188956b023542aa4237f2/docs/skill) 2.3.0.post1 | [513 份本地 Markdown 的索引](sca-sources.json)。直接引用工作区的官方导航、单件和装配流程、规则和 API，不重复拷贝。 | [上游仓库](https://github.com/PhySpace/SimpleCADAPI) 标注 Apache-2.0 |
| [BaratiLab](https://github.com/BaratiLab/mechanical-engineering-skills/tree/119b1a946e2ea43784f5d045057b59757a1a7dd1/skills) | [只读参考](sources/barati/)，取参数化零件、CADSmith、工艺审查、尺寸链的 4 份指南及 4 份附属文档。 | [MIT 原文](sources/barati/LICENSE) |
| [AgentCAD](https://github.com/n3r/AgentCAD/tree/4b00aa503776eef9404bea9e489f3a244f423d3c/agentcad/skills) | [只读参考](sources/agentcad/)，在 16 类中取 14 类，排除依赖特定求解器的草图约束和有限元工作流。 | [Apache-2.0 原文](sources/agentcad/LICENSE) |
| [bd_warehouse 0.4.0](https://pypi.org/project/bd-warehouse/0.4.0/) | [5 张启用的原表](sources/bd/)，[2 张表的发布版和指定开发快照对照](sources/quarantine/)。对照版本为 [27da3e2](https://github.com/build123d/bd_warehouse/tree/27da3e2a1c9377f7731a4931f0e45a2f0751b9ed/src/bd_warehouse/data)。 | [Apache-2.0 原文](sources/bd/LICENSE) |
| BOSL2、MIT、MISUMI、NASA、OpenFlexure、FunCAD-Harness | 采用自行总结的经验卡和原始链接。没有复制这些来源的模型或整套手册。[来源登记与版本](sources.json) | 各来源单独说明 |

原始文件内容按字节保留。外部 `SKILL.md` 在本地命名为 `guide.md`，只用于查阅。原包可能指向同仓库未带入的脚本或说明，需查看 [原路径、版本、SHA-256 与许可清单](sources.json)。本库自身的启动说明是上面的项目手册。

## 目前能精确查询的范围

| 用途 | 传入字段 | 程序返回什么 |
|---|---|---|
| 装配光孔 | 公称规格，选填 Close / Normal / Loose | 指定档值，或尚未决定的三个候选 |
| 攻丝底孔 | 规格和螺距，选填 Soft / Hard | 原表对应的候选值，未选择工艺就不作决定 |
| 圆柱头螺钉 | 规格、牙距和 ISO 4762 | 头径与头高，仍需独立决定让位和装入面 |
| 平垫圈 | 规格和 ISO 7089 | 内径、外径和厚度 |
| 单列深沟球轴承 | 完整的受支持纯数字代号 | 内径、外径和宽度，不能据此锁定座孔公差 |

读表只支持已核对的公制列及相应代号。索引的行数和能完整给值的型号数不等。查不到、有歧义、列缺值、后缀不明或系列不受支持时停止取值。读出的数值是特定版本件库中的数据，不代替现行标准、厂家图或用户图纸。界面选择了七组常用规格作示范，程序能访问的范围见 [审计结果](../../项目研究/验证/T42/source-audit.json)。

单个查表示例，在本目录运行。只用 Python 标准库。

```powershell
python -B -c "import handbook as h; print(h.lookup('clearance','M5','Normal'))"
python -B -c "import handbook as h; print(h.lookup('socket_head','M5-0.8',standard='ISO4762'))"
python -B -c "import handbook as h; print(h.lookup('bearing','608'))"
```

[工作区内的离线核查脚本](../../项目研究/验证/T42/freeze_sources.py) 默认只核对本地内容与版本。需要重新对照原始字节时，显式加 `--upstream`，只下载同一版本进行内存校验。维护时另存新版本并复查差异，已确认项目继续引用原版本。
