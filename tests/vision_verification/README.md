# 视觉能力测试

## Windows V2首版与离线检查（WIN-022）

视觉分支已同步Windows建模成果。新增visual_evidence输出只用于实际附图的设计、blueprint、segment和edit_features请求，分别记录explicit_dimension、visible_shape、inference、unknown；slot关联真实请求图片，region采用左上原点归一化坐标。后端补充来源ID/版本/摘要/角色，目标parameters/features/components按最终提案核对。

结构合法且可追踪时仍是linked_unverified/interpretation=unverified，不代表识别正确，不提升为确认尺寸或几何检查通过。错误槽位、非法区域、缺尺寸原文等记录拒绝；旧图、旧模型、跨项目、缺目标分别标记失效。无图请求不能创建“本轮看图”证据，旧记录不会冒充新识别。

`python -B -m unittest discover -s tests -p 'test_v*.py'`覆盖25项V1（含新增入口关联）与17项V2；Windows另有2项public只读/失效集成回归。完整Windows83、M1/M2/V1/V2共92、视觉协议15、建模比较器5共195项通过，两套协议有效。所有模拟观察仅测试记录逻辑，本轮模型调用0；真实VIS-01至09仍为not_run。

运行证据及代码摘要在dist/vision-v2-20261230/regression-report.json。public增加visual_evidence投影，原始记录在trace.visual_evidence；桌面包收集清单已加入新模块，但没有构建或验证EXE。现有验收协议不因首版字段而放宽，真实观察仍须按ACCEPTANCE/EVIDENCE映射与人工/几何独立复核。

测试分两层：原有V1接口回归，以及覆盖视觉路线V1–V5的端到端协议。下方保留最小看图说明；新增端到端用例均为 `not_run`，当前功能尚未覆盖的项目应如实记录缺项。

| 资料 | 用途 |
|---|---|
| [protocol.json](protocol.json) | 9类场景、18个阶段、9张固定图片、输入及评审标准 |
| [ACCEPTANCE.md](ACCEPTANCE.md) | 图文识别、独立几何、A/B控制、同会话更新和异常判定 |
| [EVIDENCE.md](EVIDENCE.md) | 每阶段及跨阶段证据清单 |
| [fixtures/](fixtures/) | 7张新增工程图/草图/标记图和2份非法输入；原符号图保留在本目录 |
| [verification.py](verification.py) | 离线协议校验、输入准备和记录比较，不调用模型或CAD |
| [test_protocol.py](test_protocol.py) | 15项协议与比较器测试；其中使用的合成记录只测试比较逻辑 |

推荐先执行VIS-01真实看图，再做VIS-02的A/B建模与VIS-03多视图，之后用VIS-04–09暴露澄清、版本和局部修改缺口。用例以用户结果组织，不以当前功能是否已实现来降低标准。

从项目根目录运行：

```sh
python3 -B tests/vision_verification/verification.py validate
python3 -B -m unittest discover -s tests/vision_verification -p 'test_*.py'
python3 -B tests/vision_verification/verification.py init VIS-02 a --out /tmp/sca-vision-VIS02-a
python3 -B tests/vision_verification/verification.py evaluate /tmp/sca-vision-VIS02-a/review/measurements.json
```

Windows将 `python3` 换为实际Python解释器，并选择独立目录。`init` 不覆盖已有目录；最后一条在未填写测量和证据时应返回非零，不能视为通过。

运行目录的 `input/` 包含当前提示、图片及slot/角色清单；VIS-09/invalid还提供固定GIF和损坏PNG，须分别执行。给模型的资料仅为这些图片与提示，不能上传协议、绘图源码、`review/` 或验收答案。`review/run-plan.json` 提供操作者的前置状态及引用操作；VIS-07恢复旧图时应选择旧附件，不是上传input里的副本冒充历史重用。真实应用数据目录与该评审目录分开。

完成真实任务后，将脱敏对话、请求记录、当前源码/STEP、独立量具输出和截图放进 `evidence/`，在空白评审表填写实际值、路径及摘要，再运行 `evaluate`。工具逐阶段比较记录；跨会话配置控制和同会话版本链还须按ACCEPTANCE审查。它不自动发请求、不测量STEP、不认证证据，也不自动裁定得分。

[make_drawings.py](make_drawings.py) 用Pillow生成自制工程图，图片已随仓库固定，运行测试不需要Pillow。不要为普通测试重新生成或自动刷新摘要；绘图版本变化须先复核、修订协议并留记录。无尺度图是示意图，不是照片。

## 原有V1图像接收与传输验证

这里验证视觉路线的阶段V1，不是视觉路线V5中的完整图文建模评分用例。测试图是自制的二维符号图，不提供STEP、模型源码或几何验收答案。实际模型识别和Windows联调尚未执行。

## 离线检查

从项目根目录运行：

```sh
python3 -B -m unittest discover -s tests -p 'test_v1*.py'
```

24项测试覆盖原图字节保存、来源版本、旧图重用与损坏检测、角色/顺序、现有模型版本绑定、三种协议的实际HTTP请求体序列化、配置拦截、失败及不重复提交。SDK和HTTP连接使用替身，凭据读写被隔离；这不验证服务端接受图片或识别能力。PNG/JPEG/WebP仅作容器头检查，不代表完整解码通过。

`make_fixture.py` 用标准库生成两张PNG，无网络和模型调用。已随仓库保存原图，后续修改图像时应同时更新 `cases.json` 的摘要；测试期不要临时修改答案。`expected_for_reviewer` 仅供验收者查看，不能传给模型。

## Windows最小真实看图验收（待执行）

1. 使用独立项目目录，从源码版启动，记录应用提交、实际供应商、模型ID、协议。连接测试仅证明文本接口可用；`allowed_unverified` 表示当前项目允许尝试携图，不表示供应商能力已被证实。不要导出密钥或配置文件。
2. 新建空白会话，选“只诊断”，上传 `input-a.png`，视图角色可选“草图”。只发送 `cases.json` 中的统一提示，不额外描述颜色、数量或布局。
3. 检查图片原始字节摘要、附件的 `source_id/source_revision`，以及本轮 `inputs/visual_input.json` 的slot、角色和输入模型版本。原图保存在当前项目的 `sources/<sha>`，界面缩略图不覆盖原图。
4. 保存回答及 `run/visual_requests.json`。逐项核对图片摘要与slot、实际请求协议、`submission_started/submitted`、HTTP状态、返回模型ID、请求体摘要。`submitted` 只表示本地HTTP发送函数已返回；部分发送或断线可以是 `transport_unconfirmed`，不能当作服务已收到。日志不包含密钥、原图base64或私有推理。
5. 验收者独立对照原图与 `expected_for_reviewer`，记录回答是否识别了图中而非文字给出的特征。服务返回200、JSON可解析或有图片预览均不能替代此项；系统保持 `interpretation=unverified`，验收结论另记。
6. 用同一模型配置在另一空白会话上传 `input-b.png`，发送相同提示，重复步骤3–5。若回答没有对应当前图片的数量和布局变化，应记录失败。
7. 在独立会话中以相同文件名重新上传另一张图，核对来源版本递增、原图仍可找回；再从资料入口引用旧图，核对实际请求摘要回到旧图。不同文件名要明确替换关系时，附件接口支持 `replaces=<原附件id>`。这只验证输入版本追踪，不证明V4的几何依赖失效机制。
8. 源码版通过后在Windows发布包复验。旧版本项目可读取原有附件，首次重用时补上来源版本元数据；不迁移或覆盖原图。

证据至少包含：用例ID、平台/提交、无密钥的模型配置、项目/会话标识、输入图片摘要、来源版本、请求记录ID、回答原文、人工逐项对照结论及失败说明。当前所有真实验收状态均为 `not_run`。

## 当前边界

视图角色由用户可选，不自动推断。未附图的后续请求明确标记历史图片没有重传，不能声称重新识别。换图不会在V1阶段自动撤回旧几何结论；区域依据、尺寸事实、部件映射、旧证据失效和真实CAD验收分别由V2–V5推进。
