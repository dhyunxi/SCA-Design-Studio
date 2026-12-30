# 真实建模评分验收

本目录定义三组结构不同的真实建模任务、独立验收协议和评分证据清单。创建基于 v1.17.0（`5fbb5ee`），所有真实运行初始状态均为 **未执行**。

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
3. 本目录不发送 API 请求。项目要求不自动发起真实模型调用，实际调用待明确授权和配置后执行。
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
