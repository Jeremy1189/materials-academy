统一学习平台：解压后打开 index.html，按模块选课，资料与复现含三套 PPTX。新增课在编辑器中选模块后保存到 modules，运行 build.cmd。所有课程可离线阅读。
SEAKMC 与纯钨教学站。先打开 index.html，原课程在 tungsten.html。查看 practice.html 运行 python replay.py，查看 guide.html 与 author.html 添加课程。以下为原版纯钨复现说明。
纯钨辐照模拟实验室   2026-12-14
完整解压，双击 index.html 离线阅读。可在课程页切换节次、点击符号、打开求解源码。
Tungsten_Lesson.pptx 使用 PowerPoint 放映，每页单击三次显示方法、公式和结果。
anneal.html 为项目原有退火三维查看器，lineage.html 为已归档 V7 谱系。课内回放离线，外部参考和原项目相对路径不一定可用。

推荐使用 Python 3.13（验证使用 3.13.11、NumPy 2.4.4、SciPy 1.17.1）。
Windows 在可写目录双击 run.cmd。首次使用会新建本地 .venv 并从 pip 源安装依赖。
已有依赖时切换到解压后的目录，用 python reproduce.py full 即可。
macOS / Linux 可用 python3.13 -m venv .venv，随后执行
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python reproduce.py full

quick   从 C1 的五个 WS 缺陷对象开始，闭合退火 2 ns，核对每条轨迹 81 帧 V、I 和随机求解器末态事件账本。
full    增加 1 ms 背景汇、三次注入和 DDD 力学。验算 251 帧库存、V7 中心，重算无障碍、V7、C1 的 OKMC 和 SRSCD 组织的双臂最大前向位移。C1 的 CD 空样本复用无障碍结果。
ensemble   在 full 之上额外运行 OKMC 与 SRSCD 12³ 两组，每组 32 个随机种子，比较平均末态 V。
输出在 output/模式名，每次会刷新同模式生成文件。PASS 表示上述数值检查通过。
网站使用本次重算后导出的 course.js，修改参数后网页不会自动更新。请另存个人实验目录，参数修改后预期会与基准不符。
数据说明
data/inputs.json 从作业 841277 的三份 WS 末态与脉冲配置整理。data/expected.json 同源归档对照。data/samples.json 为第一次抽样前后速率数组，先列 5 个移动通道，再按 1-2、1-3、...、4-5 排列无序对。
data/handoff-summary.csv 为 C1 C2 组织交接。data/ddd-ensemble.csv 的同区末批后 8 份组织为独立存档；data/ensemble-summary.csv 为不同注入和网格的归档。data/hardness.csv 为独立试样读数，按原展示精度取两位小数。
基准核验不需要集群。不生成原始 MD、DFT、独立双陷阱、界面、DXA、体积、实验硬度或全体 DDD 轨迹。力学参数为教学设定。
solver/ 为项目求解器。OpenDiS v0.1.0 线段力内核附 BSD 许可，原始校验值见 dislocation_network.py。不得丢弃 LICENSE 和 solver/OpenDiS-LICENSE.txt。
