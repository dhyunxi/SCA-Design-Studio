# SCA 设计工作台

图形学 Project 3。用自然语言描述产品，智能体通过 SimpleCADAPI 建模。用户可以在三维画布上选部件、调参数、查看装配，再让智能体接着修改，最后导出 STEP 与参数化源码。

[下载完整开发包或自配版 EXE](https://github.com/kafuucirno/SCA-Design-Studio/releases/tag/v1.17.0) · [源码导读](开发文档/02-源码导读.md) · [模型设置](开发文档/03-模型设置.md)

## 参与开发

使用 Windows x64、Git 和 Git LFS。用已获本仓库访问权限的 GitHub 账号克隆，运行环境会随仓库一起下载。

```powershell
git lfs install
git clone https://github.com/kafuucirno/SCA-Design-Studio.git
cd SCA-Design-Studio
.\启动开发版.cmd
```

浏览器会自动打开工作台。首次启动需在本机展开 Python 与建模库。开发时保留命令窗口，按 Ctrl+C 停止服务。若克隆时跳过了大文件，在仓库目录执行 `git lfs pull`。

如果只想先试用，可以从[发布页](https://github.com/kafuucirno/SCA-Design-Studio/releases/tag/v1.17.0)下载独立 EXE。需要离线开发时，下载 `SCA-Team-1.17.0.zip`，完整解压后双击「启动开发版.cmd」。GitHub 自动生成的 Source code 压缩包可能只有运行环境的指针。

## 第一次接手

1. 点「拆开看连接」，打开样件，保存后导出 STEP。这条路径无需密钥。
2. 要试自己的需求，在输入框下方点模型名，填写自己的 DeepSeek 密钥或配置其他供应商。密钥由 Windows 在本机保护。
3. 在本地打开 [项目成果与系统实现报告](项目研究/44-SCA设计工作台完整成果图册.html) 和 [后续开发与项目交接说明](项目研究/45-队友接手方案与三条图像建模路径.html)。用浏览器打开 HTML 可以查看交互模型和各方向的研究问题。
4. 用编辑器打开整个仓库，从 `需求工作台/` 开始修改。前端改动后按 Ctrl+F5 刷新，后端改动后重启开发版。

| 需要了解的内容 | 入口 |
|---|---|
| 环境与 IDE | [开发环境](开发文档/01-开发环境.md) |
| 任务流程和代码位置 | [源码导读](开发文档/02-源码导读.md) |
| 供应商和密钥 | [模型设置](开发文档/03-模型设置.md) |
| 检查、调试与打包 | [运行与发布](开发文档/04-运行与发布.md) |
| 分支与协作 | [协作说明](开发文档/05-协作.md) |
| 作业与基础代码 | [课程要求](project3/README-zh.md) · [上游与依赖](THIRD_PARTY_NOTICES.md) |
