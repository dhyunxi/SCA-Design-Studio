# 视觉能力测试

## V2单张工程图观察（WIN-025，区域复核未通过）

`v2_drawing_case.json`独立固定单图观察任务和review_only期望，沿用plate-a.png原始摘要。该任务只提取结构、标注和未知，不进行VIS-02的建模；原VIS协议不修改。`run_v2_drawing_real.py --settings-home <已授权加密配置目录> --out <新目录>`只有用户明确授权时运行，真实发送上限1，格式重试或工具后续请求不能再消耗额外调用。

workflow现在把诊断观察保存到inspection.visual_evidence，并在public只读投影，支持无设计/无turns的诊断。依据面板显示类别、标注原文和来源版本；查看原图时以独立SVG叠加模型区域，原图字节保持，未知/非法区域不绘制，SHA不符不显示旧框。前端没有新增确认步骤或自动把图像值写成硬条件。

调用前204项Python及3项Node前端测试、JS语法和两套原协议校验通过。本次新增5项Python（诊断投影2、单图协议3）和3项前端测试；完整Python由Windows85、M1/M2/V1/V2共92、视觉协议/入口22、建模比较器5构成。前端测试验证渲染、转义和错误来源/区域，不等于浏览器交互通过。

用户授权后，deepseek-flash发送1次、HTTP200、格式重试0，返回30条来源关联观察：20条明确标注、7条可见结构、3条未知。板体120×80×12、4×D6通孔、孔心X=20/100和Y=15/65、槽50×20/中心60,40/深5/留底7等内容对应原图；无CAD对象，所以targets为空，没有生成设计或模型。

区域独立复核发现ev_overall_height和ev_section_thickness只框了尺寸线，未完整包含“80”“12”的文字。“80”数字原图深色像素框约[46,546,74,564]、模型框[72,224,180,896]；“12”约[53,1244,79,1262]、模型框[72,1184,162,1344]。只读像素审计的覆盖率约10%/36%，用于说明明显缺口，不是事后新增通过阈值。模型框未手工扩大，图片未修改。

已按遇错停止要求停止，不额外请求、不修改模型返回区域、不继续浏览器或其他用例。review/comparison.json为11项内容/传输通过、1项区域失败、1项不确定性完整审阅pending；V2整体未通过。证据dist/vision-v2-drawing-20261231，region-review.html以未改原图、橙色模型框和绿色文字像素框展示缺口，原始requests/public-state及模型观察完整保留。原配置摘要保持，明文密钥扫描通过；未读取.key、未操作已有设计。当前代码改动仍需后续完成真实验收，不能以离线通过替代区域质量结论。

## V2/V3构造关联首版（WIN-028，遇错停止）

visual_evidence.realization尝试将已有关联映射到model_state的定义与实例，并用当前条目的artifact绑定构建/STEP/源码摘要。它是构造依赖元数据，不代表精确面身份、重新核验文件或图文几何通过；旧成功构建不得冒充未构建的新设计。workflow.public和files.js已接入首版，尚未完成验收。

新增Windows回归6项、前端回归1项。首次UTF-8执行Windows视觉专项10项，9项通过、共享特征重复实例1项失败：期望left/right，实际occurrence_ids为空。原因尚未区分为映射逻辑或夹具装配有效性；按遇错停止约定未排查修复、未重跑、未继续前端/全量或实际CAD。dist/vision-v2-v3-20261231/execution-report.json记录失败；本轮真实调用0、凭据读取0、已有设计修改0。下方WIN-027通过数为历史结果，不能替代此次新增代码的验收。

## V2离线推进（WIN-027，UTF-8回归通过）

用户授权以UTF-8重跑后，原M1/M2的50项测试全部通过，未修改测试；后续V1/V2共47、Windows85、视觉协议/入口22、生产比较器5共209项Python、7项前端及files.js/studio.js语法通过。统一使用PYTHONUTF8=1与python -X utf8，避免Windows默认GBK读取UTF-8夹具。

新增review_summary保留四类观察统计及推断/未知的原行位置；界面将推断与未知集中展示，对象反查仍显示观察类别与旧模型/旧图状态，不新增确认步骤，不写入确认尺寸。新增2项Python、2项前端回归，覆盖同一参数的明确/推断/未知并存、只读、不定位区域、旧来源和界面顺序/类别。

只读复用dist/vision-v2-drawing-20261231的30条观察，3条unknown未补造精确数值或结构；但关于隐藏结构和孔口细节的保守措辞不能覆盖原图SHARP EDGES / NO EXTRA FEATURES。不确定性审阅仅覆盖已有单图诊断回包，不代表未知量驱动澄清或真实CAD通过。原始public/requests及失败报告摘要保持；未发真实请求、未读取凭据、未操作已有设计。

新证据在dist/vision-v2-offline-20261231：execution-report.json、uncertainty-review.json、只读visual-evidence-projection.json及preview.html。HTML使用现有前端函数与未改原PNG，提供展开的观察/未知列表和原始模型框；它是离线展示预览，不替代浏览器实测。WIN-025区域问题继续暂缓，历史报告不改为通过，V2仍待真实CAD映射、界面和EXE验证。

## V2继续开发（WIN-026，区域问题暂缓）

用户已明确暂时忽略区域定位偏差，继续开发。此决定只解除开发阻塞，不把region_support改为通过；WIN-025原始模型框、comparison和execution-report均保留。原提示未明确要求框包含完整数字文字，不能仅凭文字覆盖复核判定模型能力不足。

新增按参数、特征、部件反查依据的只读target_index及界面入口。观察通过行位置和request_id定位，跨请求重名ID不混淆；旧模型/旧图/缺失对象保留失效状态；无设计的诊断不生成对象关联，不提升为确认尺寸。新增3项Python及2项前端回归，当前V2专项20、Windows85、前端5项通过。

扩大到M1/M2回归时共50项，48项通过、2项因默认GBK读取UTF-8 JSON发生UnicodeDecodeError。本次命令漏设UTF-8模式，随后停止，未修改测试或重跑；其余协议/比较器未继续执行。新记录为dist/vision-v2-followup-20261231/execution-report.json，真实调用0、未读取凭据、未操作已有设计。不确定性完整审阅、浏览器/EXE和真实CAD对象关联仍待验证。

## VIS-01当前结果（WIN-024，通过）

验收脚本已改为从实际V1请求回执读取来源和输入版本，不依赖诊断模式的turns。`--reuse <已有阶段目录>`把旧记录复制到新的--out补齐产物，不导入或执行模型请求路径；`--stage b --baseline <已通过A目录>`在发送前核对A通过及配置一致。新调用开始前即保存非敏感配置，便于失败后恢复。原首轮A的非敏感配置依据未改写的原加密配置（文件修改时间早于原运行）补记，并与真实回执的模型/格式/推理档位核对，来源明确记录在恢复报告中。

本轮新增4项诊断记录回归，连同原协议测试共19项通过。A在dist/vis01-real-20261230/a-recovered复用原请求和回答，6项通过，新增API请求0；原dist/vis01-real-20261230/a保持失败现场。B在独立空白项目中使用相同deepseek-flash配置、相同原始提示和reference.png上传名，完成1次真实调用，6项通过。

A实际回答蓝方块/2红圆/左上与右下并排；B实际回答绿方块/3红圆/右侧上一下二。对照检查同提示、相同应用/模型/推理/输出配置、会话独立且均无旧设计、实际原图摘要与source_revision1均通过。总摘要dist/vis01-real-20261230/acceptance-report.json，每阶段review/comparison.json及evidence/recognition-review.json保留逐项判断。模型观察仍标unverified，独立验收判断另行记录，未提升为几何事实。

包括原A在内共2次真实调用，本轮新增仅B的1次；两次格式重试均0。A输入8754/输出975/缓存输入384，B输入8750/输出937/缓存输入7552 tokens，缓存是输入子集，不重复相加或推算费用。加密配置保持，未读取.key、未输出密钥，扫描未发现明文。VIS-01通过只涵盖固定符号图识别/传输，不等于VIS-02–09、图像建模、界面或EXE通过。

## VIS-01真实首次执行历史（WIN-023，停止现场保留）

用户授权后在沙箱外新增run_vis01_real.py，先单独执行A，采用固定原话、reference.png上传名、sketch角色和空白项目。使用现有deepseek-flash本机加密配置，配置仅在内存使用，后续文件写入切换独立目录，没有读取.key或修改原配置。

A完成一次真实携图调用，HTTP200、image_count=1、原图SHA与冻结A一致，格式重试0。模型实际描述蓝色方块在左上、两个红圆在右下水平并排，经原图对照内容正确。随后脚本第85行读取project.s['turns'][-1]失败；diagnose流程保留旧turns，将答复存入inspection/calls，因此空白会话的turns为空。这是验收脚本假设错误，不是模型识别或服务连接失败。

已按遇错停止要求停止，未修正脚本、未重跑、未执行B。标准产物/measurements记录尚未补齐，不能宣称A完整阶段或VIS-01通过。实际响应和请求回执保存在dist/vis01-real-20261230/a/evidence/requests.json，项目中inspection也保留回答；execution-report.json和postmortem.json记录失败与A局部人工对照。停止后扫描15个本次文本产物，未发现明文密钥。未来需修正诊断模式记录读取，并保留本次失败，不能无声覆盖或反复收费重跑。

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

Windows将 `python3` 换为实际Python解释器并加 `-X utf8`，设置 `SCA_TEAM_BATCH=1`，选择独立目录。`init` 不覆盖已有目录；最后一条在未填写测量和证据时应返回非零，不能视为通过。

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
