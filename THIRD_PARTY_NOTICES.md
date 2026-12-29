# 来源与使用范围

本包供 Project 3 队友在 Windows x64 上接续开发。课程说明与示例图片见 [project3](project3/README-zh.md)。

- [PhySpace/SimpleCADAPI](https://github.com/PhySpace/SimpleCADAPI) 源码基线 `389d430667679d5fda3188956b023542aa4237f2`，上游 [Apache 2.0 许可](SimpleCADAPI/LICENSE)。运行使用 2.3.0.post1 的预编译包。源码提交与发布标签仅相差发布工作流。
- CPython 3.13.7 的许可在 [Python 许可](environment/licenses/LICENSE.txt)。准确依赖版本见 [requirements.txt](environment/requirements.txt)。第三方 Python 库、OCP 与几何引擎随附的许可证保留在 `environment/runtime.zip` 中各自的包和 dist-info 目录。离线初始化用到的 pip 安装轮包含自身许可。
- Three.js 与 OrbitControls 使用 [随附许可](需求工作台/vendor/LICENSE.txt)。
- Microsoft.Web.WebView2 SDK 1.0.4402.50 的 [使用许可](environment/build/WebView2License.txt) 随包提供。桌面运行使用本机 WebView2 Runtime。
