# 测试入口

| 范围 | 入口 | 能证明什么 |
|---|---|---|
| M1需求与约束 | `test_m1_requirements.py` | 来源、澄清、撤回及上下文的离线逻辑 |
| M2 Skill导航 | `test_m2_skill_navigation.py` | 任务入口、按需读取、摘要校验和查阅日志 |
| V1图像接口 | `test_v1_visual_input.py` | 原图与来源版本、协议序列化、失败处理；HTTP和SDK边界隔离 |
| 视觉端到端用例 | [vision_verification/README.md](vision_verification/README.md) | 图像识别、图文建模、多视图、换图及局部修改的固定测试协议，真实执行待完成 |
| 建模端到端用例 | [prod_verification/README.md](prod_verification/README.md) | T1–T3固定建模协议、独立几何和证据要求，真实执行待完成 |
| 原有启动/回放 | `smoke.py`、`replay.py` | 查看脚本所需Windows、模型和SDK条件后再执行，不属于下列离线检查 |

从项目根目录执行离线检查：

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B -m unittest discover -s tests/prod_verification -p 'test_*.py'
python3 -B -m unittest discover -s tests/vision_verification -p 'test_*.py'
python3 -B tests/prod_verification/verification.py validate
python3 -B tests/vision_verification/verification.py validate
```

这些命令不调用真实模型或CAD，不读取供应商密钥，使用独立临时目录。真实任务、Windows交互、STEP回读和发布包验证分别留证；比较器通过不能替代实际几何验收或自动裁定分数。
