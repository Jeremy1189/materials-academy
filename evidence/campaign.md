# 扩展测试启动与验收边界

开发版本：2.0.6.dev20261107。结果目录：`results/extended_validation_20261107_v1/`，故障/环路径结果另存`results/faults_loops_20261107_v1/`。

本轮全部计算已结束。实际结果见`results/extended_validation_20261107_v1/REPORT.zh-CN.md`及`RESULTS.json`，完整运行说明在其`release/RUN.zh-CN.md`。

## 实际验收结果

| 项目 | 实际结果 | 边界 |
|---|---|---|
| 1/2/4/8 GPU，各3次同24项任务 | 全通过；搜索均值110.985/61.109/31.837/17.306 s | 含CPU/I/O/缓存效应，8卡整阶段平均GPU利用率约16%，未填满GPU |
| 107/255全活动原子 | 4/2候选全部准入 | 有限目录与小体系，非材料精度认证 |
| LRU与连续演化 | 0/2/64上限通过；2条缓存下6跳/7态/72合格搜索 | 6步不是长期内存泄漏认证 |
| NEB原生batch | 7图像各2候选通过、势垒一致 | 本次9.612 s比逐帧7.809 s慢 |
| 四类受控故障恢复 | 均恢复至2步并与参考事件/RNG/时钟/坐标一致 | 不等同真实NIC/GPFS全局故障 |
| 原生Linux LAMMPS | E/F差分约1e-9 eV/Å，3跳/4态/36合格搜索 | 原始ASE逐值差异与固定funcfl常数诊断分开保留 |
| MACE GPU | 2候选+1次KMC通过 | 非材料精度或MACE多步认证 |
| 四组元通用KMC | 3次提交/36搜索/75.486 ps，状态0→1→2→1 | 只新增2态，第3跳返回，未屏蔽反向事件 |
| 含双环1494原子 | 两条SIA迁移连接通过，一次KMC提交 | SIA仍2、环关联WS簇22/22；无SIA吸收/持续长大缩小结果 |
| 真正DFT | H2 E/F、grid4约束NH3事件/KMC、周期Al E/F通过 | Ni SCF未通过；非晶体DFT鞍点/KMC、非VASP实算 |
| 通用Linux/Slurm完整入口 | 748192，从生成输入到GPU弛豫/KMC/重放/导出通过 | 单GPU1步冒烟；多步多卡由其他作业独立验证 |

## 本轮测试矩阵

| 类别 | 启动内容 | 通过条件 |
|---|---|---|
| 8卡与重复计时 | 同一V100S节点，1/2/4/8卡，每种3次，轮换顺序，同一批24项搜索 | 原始任务/模型/代码/环境一致，合格事件数、终态和势垒对照；同时报告均值/离散性及初始化与I/O开销 |
| 更多任务 | 12个方向各两次搜索起点，共24项任务 | 这是24项计算任务，不计成24种独立机制或24次KMC跳跃 |
| 更大体系/活动区 | 107原子全活动4个候选；255原子全活动2个候选 | 保留原有源态稳定、单负模鞍点、受力、双向回落和终态稳定门槛，逐项记录失败原因 |
| 原生批量求力 | 同一真实GPU势的逐帧与批量E/F比较 | 逐帧能量/力误差通过，实际CUDA张量与批量帧数证据 |
| NEB图像批量求力 | 7张图像，标量/原生批量两条路径 | IDPP仍使用IDPP插值力；通过同样的鞍点/回落准入，检查最终势垒/终态，不能以批量API调用代替物理通过 |
| 缓存与内存 | 0/2/64条LRU；2条上限的6步连续演化 | 缓存容量/数组负载边界、逐次命中/驱逐、进程峰值RSS、CUDA峰值分配/预留、GPU利用率；6步不是长期泄漏认证 |
| Slurm计算步取消 | 第1步提交、第2步已有claim时取消本项目记录的srun步 | 当前epoch不提交，先前证明不变，旧步停止后recover，与不间断2步的事件/RNG/坐标/时钟一致 |
| 协调器退出 | SIGKILL本项目子协调器，并停止其记录的srun步 | 同上，禁止把发现/搜索墙钟时间加到KMC时间 |
| 控制路径不可用 | 只重命名本项目session/control.json | 报错和恢复；这是应用控制文件路径失效，不是真正GPFS服务故障 |
| 无响应worker | SIGSTOP本项目已持有claim的worker，触发超时再恢复/退出 | 不自动偷取未确认停止的claim；恢复前确认旧Slurm步消失；不是物理网络断链认证 |
| 分子真实DFT | PySCF/PBE/sto-3g H2，解析力/能量有限差分 | 真实SCF日志和收敛标记、Hartree/Bohr转换；不算晶体DFT、鞍点或DFT-KMC通过 |
| 周期真实DFT | QE7.4，周期4Ni、PBE PAW、位移构型，解析力/能量差分 | 真正电子迭代与收敛、ASE输出解析、E/F与差分；低成本输入不是Ni精度认证 |
| 原生Linux经验势 | LAMMPS库EAM与ASE EAM对照；匹配MPICH/mpi4py；两worker搜索和一次KMC提交 | 库ABI一致、COMM_SELF隔离、实际E/F和事件证明，不能只计import/版本查询 |
| 第二ML家族 | 官方MACE-MP-0 small，CUDA E/F及2个候选搜索 | 模型SHA256、所有张量CUDA、真实E/F；单点和鞍点分别计数，不以覆盖元素数代替材料验证 |
| 多环间隙吸收 | 2 eV/Å²外层弹簧，1494原子全活动；healed A和canonical S2的同元素周期映射路径各一条 | 映射/初始弛豫零时间；只有连接鞍点通过、回落终态缺陷数显示吸收，才进入一次实际KMC提交；不能宣称持续多环长大缩小 |

## 已遇到的问题与处理

- 初始QE模块加载失败：模块层级要求先加载`default`。
- QE自旋测试前两次有收敛输出，第三次XML明确为`convergence_achieved=false`、100次SCF；ASE能带解析AssertionError掩盖了不收敛原因。先检查原始电子收敛与JOB DONE，再调用结果解析器；另用非磁性输入独立验证周期E/F合同，不能当作磁性Ni精度或DFT-KMC通过。
- 原生LAMMPS与默认OpenMPI mpi4py ABI不一致：使用本轮独立MPICH/mpi4py目录，不替换共享软件环境。
- pip `--target`没有保留MPICH wheel的非标准lib目录：从同一官方wheel提取共享库到独立目录，显式设置MPI4PY_LIBMPI。
- 原生LAMMPS实际求力后暴露适配器metadata依赖`spec['calculator']`的KeyError：修复为实际calculator类名回退，新增回归检查。该修复不改变E/F计算。
- 原生LAMMPS与ASE对同一funcfl文件有小差异：LAMMPS使用`27.2*0.529`，ASE使用其CODATA Hartree*Bohr，另有插值实现差异。分别报告原始对照、固定常数约定对齐的诊断对照，并独立检查原生E/F有限差分；不能把原始严格对照失败写成通过。
- Windows并发轮询状态文件复现短暂PermissionError：只对Windows读/原子替换的PermissionError加入最多0.5秒重试；路径缺失、JSON损坏与Unix权限错误仍立即报错。该修复在8卡计时结束前只修改本机，不改变运行中集群代码。
- 两条独立Slurm服务并行时，默认继承整个allocation的20 GiB内存请求，导致第二个服务等不到资源并在180秒启动上限报错。`scontrol show step`已确认首个step独占20G；后续各独立step显式使用8 GiB（`SLURM_MEM_PER_NODE=8192`），而非修改正在运行的内核。首次失败属于资源启动，不是路径鞍点不收敛。只补测未实际启动的路径，不重复已经通过的四类故障。

## 新实现

`minimum_cache.py`提供按条目和数组/元数据负载字节双重限制的LRU；此字节数不等于总进程RSS。默认64条、128 MiB，可用`minimum_cache_max_entries/bytes`配置，0关闭。

`ForceProvider.evaluate_batch`提供共同合同；支持原生batch的现有DeePMD使用一次底层批量调用，其余provider逐帧回退。`neb_native_batch=true`启用NEB图像预取，`neb_batch_size`限制组大小。原子分块的特殊DP路径不标为原生多帧batch。曲率的正负方向有限差分仍为标量，尚未实现曲率批处理。

`pyscf_calculator.py`与`espresso_calculator.py`复用ASE DFT合同，保留实际电子计算文件及显式收敛条件。任何协议单元测试均不计真实DFT。

## 仍需外部条件的项目

真实NIC断开、共享GPFS服务故障、调度器真实抢占事件可能影响其他用户，不在本轮主动施加。当前只取消本项目计算步、信号本项目进程和修改本项目测试文件；真实硬件/服务故障演练需要管理员协调。本轮也不覆盖数百GPU性能、事件完备性、超盆/跨尺度物理标定或目标合金精度认证。
