# 真实建模评分验收

本目录定义三组结构不同的真实建模任务、独立验收协议和评分证据清单。创建基于 v1.17.0（`5fbb5ee`），协议中的初始运行状态为未执行。Windows实际进展见[建模验收进展](../../项目研究/验证/Windows/建模验收进展.md)，当前T1已完成单次真实几何验收及独立重建，T2按该记录更新。

## 文件与职责

| 文件 | 用途 |
|---|---|
| [cases.json](cases.json) | 精确的用户输入、阶段、预定期望值、容差及检查 ID |
| [ACCEPTANCE.md](ACCEPTANCE.md) | 如何从实际几何取得测量，检查范围及证据要求 |
| [EVIDENCE.md](EVIDENCE.md) | 评分覆盖清单、运行目录结构和完成条件 |
| [verification.py](verification.py) | 校验任务定义、创建空测量表、对外部测量值进行比较；只用标准库 |
| [test_verification.py](test_verification.py) | 检查比较器不能把空值、伪布尔、非有限值、缺证据和缺项算通过 |
| [M1_READING_STAND.md](M1_READING_STAND.md) | 开放用途扩展：功能补全、来源、修改保护与功能撤回；真实调用待执行 |

## 执行方法

1. 固定代码、供应商、精确模型标识、SCA 与系统版本及生成配置。使用独立数据目录和空白设计。
2. 先阅读 ACCEPTANCE，冻结协议；只将 `cases.json` 的 `turns` 用户话语逐轮提交给实际工作台。评审用数值表不另行注入模型上下文。
3. verification.py只比较已有测量，不发送API请求。run_t2_windows.py会调用真实模型并可能计费，仅用于用户已授权、已配置的独立Windows测试；不能用协议校验通过代替实际建模结果。
4. 不选择本地样件，不调用 `sample_catalog`，不用固定回复代替模型。每轮等待真实结果，保存完整日志和当前产物。
5. 在每个 `stage` 保存实际参数化源码及总装 STEP。导出后，按 ACCEPTANCE 在独立 CAD 进程/工具中读取并测量，填写测量表。
6. 运行比较器。比较器不执行几何测量，也不验证手工填值真实性；其通过仅表示所提交测量有出处且符合固定数值标准。人工仍须复核来源与测量方法。
7. Windows 重跑实际建模、交付和相关专项；macOS 的静态检查与比较器测试不计作 Windows 通过。

在项目根目录运行：

```sh
python3 tests/prod_verification/verification.py validate
python3 -m unittest discover -s tests/prod_verification -p 'test_*.py'
python3 tests/prod_verification/verification.py init T2 baseline --out /tmp/sca-prod-T2-baseline
python3 tests/prod_verification/verification.py evaluate /tmp/sca-prod-T2-baseline/measurements.json
```

Windows 使用相应 Python 解释器替换 `python3`。`init` 创建独立目录及未填写的测量表，不覆盖已有目录；最后一条命令在数据未填时应失败。默认写入位置由操作者显式提供，请勿用实际设计目录。

## 三组任务

| ID | 任务 | 主要覆盖 |
|---|---|---|
| T1 | 带盲槽和四孔阵列的定位板 | 澄清、实际孔位、盲槽留底、改长联动、局部加孔与旧条件保护 |
| T2 | 轴向定位的导向轮装配 | 四独立件、同轴、间隙、盲座、改轴径和轮宽后多约束保持，复杂度最高档候选 |
| T3 | 带中隔板的滑动托盒 | 两独立件、前开口、间隙、等分隔室、抽出采样、改宽和局部握持孔 |

任务包含明确的几何范围，属于受约束设计测试；不能据此声称仅凭模糊用途的开放设计能力已经验证。T2 的固定插接用胶接几何假设表达，不评价材料、强度、耐久或真实制造。T3 的运动检查为离散姿态，不能宣称连续行程全部无碰撞。

没有出现真实建模错误时，不能将正常修改算作自动返修证据。故障注入、执行限制和图文专项另按 EVIDENCE 记录，真实结果与模拟控制测试分开。图文和Infra均纳入考虑，另建同条件重复对照，合计加分最多5分；图文专项V1的图片和精确协议尚待建立，本目录现有三组任务与9个几何阶段不因此改变。


## Windows T2执行入口

`run_t2_windows.py`按固定用户原话建立空白测试设计，每轮构建后运行`measure_t2.py`。量具通过AP242实例名称识别base、shaft、wheel、cap，独立测量圆柱面、边界、配合间隙、同轴和相交体积，并与固定协议的几何做双向差集。生成每阶段`measurements.json`、`comparison.json`和原始量具输出。未知实例名停止待核对，不按体积或顺序猜身份。

命令必须使用已准备的Windows SCA解释器；下面的路径由实际环境输出确定。

```powershell
& $testPython -B -X utf8 tests/prod_verification/run_t2_windows.py `
  --out dist/prod-test-T2-new-run `
  --settings-home $testSettingsHome
```

`--out`使用新目录，配置来自指定的Windows加密模型配置。该入口会发起真实请求，不读取仓库`.key`，不输出模型密钥或完整模型回复。工作流失败或独立几何未通过即停止后续轮次。产物仍在preview阶段，不能据此认定界面正式保存、EXE或交付包已通过。

CAD量具回归单独运行，避免要求原有标准库比较器测试安装CAD。

```powershell
& $testPython -B -m unittest discover -s tests/windows -p 'test_t2_measurements.py'
```

上述合成几何只用于检查量具是否能发现旧孔径、错位和未知身份，不计为真实建模验收。真实T2三阶段通过后，仍须独立源码重建和直接改参数重建。


`rebuild_t2.py --source <最终build目录> --out <新验收目录>`可在新进程中仅靠交付源码独立重建，再按最终T2阶段检查。可追加`--d 14 --w 28`只改源码中的两个驱动参数，检查额外参数关系；额外试验不替换原协议的三阶段。该工具不读取模型配置或调用API。


## Windows T3执行入口

`run_t3_windows.py`沿用T2入口的`--out`和`--settings-home`参数，按T3固定原话调用真实模型，可能计费。`measure_t3.py`测量两件、壁厚、隔板、间隙、握持孔及五个平移姿态，生成标准测量/比较表。边界检查复用具名AP242读取器，五姿态不证明连续运动。量具CAD回归可用`python -B -m unittest discover -s tests/windows -p 'test_t3_measurements.py'`执行。

历史首轮T3的滑动间隙连接误判已修复；72项相关回归及新运行三个真实阶段、最终源码独立重建通过。历史错误和当前结果分别见Windows建模验收进展。rebuild_t3.py使用与rebuild_t2.py相同的--source/--out参数，只验证最终交付参数，不接受T2的d/w覆盖。


T3交付源码额外变参可使用rebuild_t3.py的--outer-width 120，仅修改主源码outer_width，保持最终固定握持孔X=45..65；对应parameter-rebuild.json单独存储，不替换三阶段标准。构建报告的79项相关回归及5条实际CAD路径对照通过，但粒度仍为整模型，不能据此宣称独立件增量构建已通过。


## CAD复用对照

`compare_cad_reuse.py --state <T3成功测试project.json> --out <新目录>`只读已有测试状态，运行全量、STEP复用、包复用、变参失效及同参数全量五条路径。每条路径重新检查，并用具名实体双向差集比较实际几何；不读取模型配置或调用API。结果在comparison-report.json，失败即停止。运行需Windows SCA环境，建议在已验证的沙箱外执行。


CAD对照追加--definitions可检查独立件快照复用、损坏缓存重建及重复body实例。首轮重复实例参考原点错误保留在WIN-009；修正后85项回归、10条路径及6组全量对照通过，见WIN-010。定义缓存不读取供应商配置，当前生成器仅允许受限SCA操作，无任意外部文件依赖。


CAD对照可追加--model-state，检查每条路径的工程/模型身份、实际产物摘要、变参旧引用拒绝和失败候选保护。当前92项回归及10条CAD路径、6组全量对照通过，详见WIN-011。该契约为已有状态兼容投影，尚未全面替换各工具入口的版本验证；导出仍保留原文件摘要核验。


## 编辑/导出入口实际检查

`verify_reference_entries.py --state <成功T3测试project.json> --out <新目录>`在新项目和仅本机HTTP服务中执行实际CAD构建、保存、STEP/ZIP导出及版本/文件拒绝反例。拒绝过期输入是预期检查，其他失败立即停止。工具不读取供应商配置或调用模型，退出关闭服务和CAD进程；不启动浏览器或原生编辑器。当前99项回归及11项实际入口检查通过，见WIN-012。

## M4失败路由与恢复故障注入

`verify_failure_routing.py --state <成功T3测试project.json> --out <新目录>`只读已有测试状态，在独立目录构建T3并进行明确标记的故障注入。仅删除新建副本中的一个unit源码、缩短本次测试计时预算，以及终止本次测试的首个worker；预期失败按类型断言，其他失败立即停止。

6项检查涵盖基准独立几何、实际缺文件类型传递、禁止环境错误进入模型返修、超时关闭worker、进程中断后单次全量重启及独立几何、旧成功产物摘要保持。failure-report.json记录结果，evidence中的baseline与interrupted-restart保留标准T3测量和比较表。需Windows SCA运行时，当前沙箱外验收通过。

该工具不读取密钥或供应商配置，不调用模型，退出关闭全部测试worker。当前106项相关回归通过（Windows51、M1/M2共50、比较器5），含7项失败路由回归。故障注入不证明真实模型自动返修成功，尚未覆盖全部取消和检查点边界，见WIN-013。

## M4跨阶段进展与取消恢复离线回归

`python -B -X utf8 -m unittest discover -s tests/windows -p 'test_task_control.py'`使用独立临时目录和模拟工作线程/工具结果，不调用CAD、供应商或模型。覆盖重复失败、A/B/A振荡、可比测量改善、预算和检查点接续、四个阶段取消后的迟到结果、worker完成消息与取消竞争，以及实际build入口的预算恢复。

WIN-014本次21项中20通过、1错误后停止。test_repair_checkpoint_replays_and_rechecks_guards的补丁夹具缺少必填summary，准备candidate时被prebuild.apply_patch拒绝，重放与保护断言未执行。现场保存在dist/m4-control-offline-20261230/regression-report.json；未修正夹具或继续原全套回归，不能据此前WIN-013的106项通过认定本轮改动通过。

WIN-015按用户要求补齐summary后再次运行上述21项，20通过、1错误。同夹具继续因缺少assumptions字段在prebuild.apply_patch中报KeyError，尚未进入重放断言。已按遇错停止要求停止，未补该字段、未启动原有回归；新现场为dist/m4-control-offline-20261230-summary-fix/regression-report.json，旧现场保留。

当前结果为WIN-016：补齐assumptions、tools和特征after，按现有REPAIR_SCHEMA验证夹具顶层及特征必填字段。新增21项全部通过，随后Windows72项（含新增21项）、M1/M2共50项、比较器5项共127项相关回归通过；固定3组9阶段协议有效。不要将首次单独21项与后续72项重复累加。结果保存在dist/m4-control-offline-20261230-fixture-complete/regression-report.json，历史失败现场保留。

新增测试使用模拟工具结果，检查点重放使用真实补丁处理与保护校验；原Windows回归包含合成CAD量具测试。本次没有供应商配置或密钥读取，没有真实模型调用，也未新增实际CAD端到端的多阶段取消/接续验收。

## M4实际CAD取消与项目重载接续

`verify_cancel_recovery.py --state <成功T3测试project.json> --out <新目录>`只读原测试状态，在新项目中运行真实工作流/CAD。先构建、独立T3量具核验并正式保存基准，然后在worker启动后的构建边界、导出和检查阶段逐次取消。导出取消要求已有CAD包，检查取消要求已有STEP；构建取消是worker启动后、发送建模请求前的边界，不宣称中断了内核内部算法。

每次取消后检查worker退出、候选未采用、保存历史及文件摘要保持、检查点阶段/预算保留，再从磁盘project.json构建新Project对象并显式重建，续建结果通过独立STEP量具，且没有自动worker重启。用一个明确标记的测试预算占位验证计数保持，占位不发起模型请求。8项检查已通过，结果在dist/m4-cad-cancel-recovery-20261230/recovery-report.json，四组成功构建的标准测量/比较表在evidence中，见WIN-017。

该工具设置独立数据与配置目录，拦截model_api.infer及供应商选择入口，不读取密钥、不调用模型，退出清理工作线程和CAD进程。重载发生在同一个解释器中，尚未验证整个应用进程崩溃或真实模型分组返修恢复。原127项离线回归为WIN-016结果，本轮生产代码未修改，没有重复累计回归数量。

## M5实际交付包与源码独立重建

`verify_delivery_package.py --state <成功T3测试project.json> --out <新目录>`建立新项目，通过本机HTTP正式构建、保存和ZIP导出。使用delivery.verify核对delivery-manifest.json、保存版本、原STEP及完整源码摘要；清单覆盖自身以外全部文件，requirements.txt固定SimpleCADAPI版本，Python版本作为原环境记录。该包不包含解释器或完整依赖锁文件，测试使用已准备好的Windows SCA环境，没有联网安装依赖。

工具独立测量包内STEP，再仅复制model.py和unit源码到两个新目录，按包内说明通过新CLI进程运行sca run --no-cache和sca export；第一组原参数重建，第二组仅将outer_width改为120，仍保持最终握持孔X=45..65。原参数和额外变参分别使用固定T3量具/额外参数量具核对。旧包证据不当作新参数证据。

WIN-018新增6项交付清单回归、全部133项相关回归及8项实际交付检查通过。后者包含HTTP构建保存、包清单/版本、导出STEP几何、源码CLI重建、改宽重建、篡改拒绝、缺源码拒绝及原项目/原包保持。结果在dist/m5-delivery-package-20261230/delivery-report.json，实际delivery.zip及exported目录保留交付文件，evidence保存三组独立几何测量，CLI日志保存在重建阶段目录。

工具拦截模型和供应商选择，不读取密钥或配置，不修改原设计；CLI子进程只运行导出的源码。未验证浏览器点击、原生编辑器、EXE或T1/T2新ZIP端到端，不能据此认定完整M5或制造可用性通过。

### 三组交付包当前结果（WIN-019）

上述入口现支持`--case T1|T2|T3`，默认仍为T3。T1额外源码实验仅改hole_dia=7，其他尺寸和盲孔保持；T2改d=14、w=28；T3仍只改outer_width=120，握持孔固定X=45..65。三个实验均与冻结任务协议分开记录，不修改cases.json或原模型。

T1独立量具已从历史dist验证脚本整理为measure_t1.py，继续按相对路径引用项目研究/验证/measure_plate.py，固定孔槽参考、边界/有效性及双向差体积阈值0.001mm³保持；可明确传入额外通孔直径，不从实际模型反推期望。新增3项量具回归覆盖固定最终件通过、7mm孔对6mm原条件拒绝及明确7mm实验通过。

本轮Windows81项、M1/M2共50项、比较器5项共136项通过，三组新项目各8项实际交付检查，共24项全部通过。目录分别为dist/m5-delivery-T1-20261230、m5-delivery-T2-20261230、m5-delivery-T3-20261230，各有delivery.zip、delivery-report.json、exported及evidence；总摘要在dist/m5-delivery-all-20261230/acceptance-report.json。

T1的独立几何证据为independent-verification.json（沿用历史量具），T2/T3原参使用标准测量/比较表，额外变参使用单独实验记录。仅源码重建与变参各在新目录、新CLI进程运行，不复制旧包、旧STEP或旧验证文件作为重建输入。真实模型调用0；浏览器、原生编辑器和EXE仍待验收。

## M4/M5真实模型返修联调（会产生真实请求）

`run_m4_m5_real.py --state <成功T1测试project.json> --settings-home <已有Windows加密配置目录> --out <新目录>`仅在用户明确授权真实模型时运行。配置只加载到内存，随后本机写入切换到out下隔离目录；不读取仓库.key，不复制密钥到项目或交付包。该入口会实际调用供应商，不能当离线回归运行。

先以当前CAD重建并独立验证历史T1，再把最后一个构造改为“原结果减自身”，明确标记空实体故障注入。锁定全部原参数，并保护原checks/probes/requirements，实际试建确认FeatureFailure后交由prebuild.resolve及真实model_api.infer返修，沿用原预算和协议拒绝机制。没有自然模型错误，不将本次称为自然失败或全新任务生成。

WIN-020使用deepseek-flash两次返修入口请求，第一次features与edit_file同时提交被原规则拒绝，第二次正确通过文件编辑修复locator_plate，试建及原条件复查通过。修复项目随后交给verify_delivery_package.py的T1路径，8项实际交付检查全部通过，包括独立STEP、源码CLI重建与通孔6→7变参。顶层5项联调检查与子流程8项交付检查分开记录，不重复称为13项独立案例。

证据位于dist/m4-m5-real-20261230，acceptance-report.json记录结果、注入标记和调用次数，injected-failure.json/repair-run.json保留失败、拒绝与复查，model-replies.json仅存结构化补丁及用量元数据，不存模型私有推理。m5-delivery/delivery.zip为实际修复交付，子报告和evidence包含独立几何。原项目摘要保持，输出文本与ZIP条目完成明文密钥检查。此轮读取了已授权的Windows加密配置，不应误写为“未读取任何配置”；未打印密钥或改动原配置。浏览器、原生编辑器和EXE仍未验收。
