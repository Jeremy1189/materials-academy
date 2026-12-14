# 通用 off-lattice KMC：扩展验证与实际结果

版本：2.0.6.dev20261107；日期：2026-11-07。Linux/Slurm集群以Burgundy为主，本机GTX 1060作回归。本轮实际使用经验势、DeePMD和MACE；DFT按具体电子计算与事件门槛分别验收。

## 本轮已经得到的结果

- 8张不同物理V100S已执行真实CUDA内核及势函数求力。相同24次搜索、12个方向，1/2/4/8卡各3次，全部通过相同事件准入。
- 107原子全活动区4候选、255原子全活动区2候选均通过。
- Ni：8GPU常驻服务连续6跳、7个不同态、72次合格搜索、21.605671 ns；无重访、无立即反向。8个模型实例跨6个epoch复用，共35817次任务内求力。
- 本机新版GPU路径：启用NEB原生batch和LRU2，连续2跳、3态、24次合格搜索、6.326776 ns。
- Co–Cr–Fe–Ni：31原子、1500 K、双GPU、每epoch12项新搜索，3次提交、3个不同态，75.486232 ps。状态0→1→2→1，新增2态，第3跳返回；不能说成3个新态。
- MACE-MP-0 small：双GPU2候选均通过，随后1次真正KMC提交；900 K、所选势垒0.802039 eV、等待0.736285 ns。
- 含双环1494原子Co–Cr–Fe–Ni：两条路径都连接到SIA迁移，分别约2.405/4.843 Å；游离SIA数仍2，环簇内容量仍22/22。第一条已真正KMC提交，第二条保留为合格事件。吸收与持续长大/缩小仍未通过。
- 四类作业内故障恢复通过。81项本机/集群回归通过；Windows并发状态文件故障修复后，同一双worker双epoch检查另重复10次通过。

## 1/2/4/8卡重复计时

| 实际GPU worker数 | 搜索+证明I/O均值 ± 样本标准差/s | 含服务启动/关闭的整阶段均值/s | 搜索比例/单卡 | 整阶段比例/单卡 |
|---:|---:|---:|---:|---:|
| 1 | 110.985 ± 0.267 | 119.025 | 1.000 | 1.000 |
| 2 | 61.109 ± 0.459 | 69.179 | 1.816 | 1.721 |
| 4 | 31.837 ± 0.422 | 40.760 | 3.486 | 2.920 |
| 8 | 17.306 ± 0.104 | 27.421 | 6.413 | 4.341 |

作业747101，单个gpu-v100s-01节点、8卡allocation内部改变实际worker数，三轮轮换执行顺序。每轮24项是12个方向各两个起点，不是24种机制或24次KMC跳跃。1/2/4/8卡实际任务求力次数分别10064/10136/10280/10568，缓存复用随rank数变化；每worker2个CPU线程，总活动CPU从2增加到16，计时也包含文件系统、初始化与收集开销。这是CPU+GPU并行工作流比例，不是纯GPU推理速度，也不能外推数百GPU或GPU小时成本。
各任务势垒跨配置最大差2.84e-14 eV，目标坐标分量最大差7.29e-14 Å。原始CSV、误差条图和逐任务对照在`audit_final/`。

## 原生批量求力、缓存和内存

真实GTX 1060三帧E/F：能量差0，力最大差5.21e-17 eV/Å。7图像NEB的逐帧/原生batch各2项事件均通过，势垒差0，目标坐标差2.18e-14 Å。batch确实发生（最多291批/679帧的累计记录），但本次小体系搜索9.612 s，比逐帧7.809 s慢；不能宣称已获得图像batch加速。
LRU上限0/2/64分别通过容量与数组/元数据负载字节核对；64上限本次最多用4条。6步计算在每worker上限2条时，缓存负载最多2138 B、进程峰值RSS约1.68 GB，CUDA张量峰值分配约63.1 MB、预留约71.3 MB。RSS、缓存负载和驱动显存是不同指标。这里只覆盖6步，尚非长期内存泄漏认证；曲率正负有限差分仍逐帧求力。

2秒nvidia-smi采样覆盖实际活动GPU：8卡三次整阶段平均利用率分别15.64%、15.94%、15.99%，采样峰值30%；6步整阶段平均16.70%。驱动显存采样约501 MiB/卡，7图像batch约583 MiB/卡。这证明小体系并未填满GPU，不能把8卡可运行视为高GPU利用率已解决。原始逐UUID/阶段采样与功耗在CSV及audit_final/audit.json。

## 材料事件的阶段边界

| 路径 | 初始弛豫 | 候选/连接事件 | 真正KMC |
|---|---|---|---|
| canonical_S2，1494原子 | 原有参考下2 eV/Å²外层弹簧，零KMC时间 | 鞍点力0.033844 eV/Å；最低两曲率-0.367784/+0.191820 eV/Å²；双向回落连接源态与另一稳定态；势垒0.024961/1.153494 eV | 已从合格有限目录提交一次SIA迁移，1500 K，57.640 fs；不是吸收 |
| healed_A，1494原子 | 同一弱弹簧，零KMC时间 | 第二条连接事件，分类见下方原始数值 | 没有为增加步数而再次提交 |

healed_A实际结果：{"accepted_for_kmc": true, "forward_barrier_ev": 1.4691796207771404, "reverse_barrier_ev": 1.6653515562902612, "saddle_fmax_ev_a": 0.02752967872410148, "saddle_lowest_eigenvalues_ev_a2": [-2.3866588704779623, 0.1448314061334394], "downhill_source_matches": [false, true]}。分类：SIA_migration。

缺陷分类基于既有参考点占位及缺陷聚类，不等于本轮独立DXA/Burgers矢量复核。两条候选吸收终态经真实ML弛豫/路径搜索后都表现为SIA迁移；不能把初始终态文件中的吸收标记当作真实吸收。没有新的多个环持续长大/缩小结果。
747221中的healed_A首次事件服务没有获得资源：独立step继承全部20G，180秒启动上限退出。747260只补测该路径，各step实际8G已由scontrol确认。四项已通过故障没有重复。

## 实际DFT与原生经验势

PySCF H2的3次真实PBE/sto-3g SCF、解析力与能量差分已通过，力误差3.48e-5 eV/Å。磁性周期QE测试第3次SCF在100次后不收敛；此前ASE解析报错掩盖了这一点，不能计为完整通过。新桥接先检查原始SCF收敛和JOB DONE，再读结果。
下列条目直接来自最后的CPU计算目录；协议fixture和81项单元测试不计真实DFT：

- 原生LAMMPS独立E/F差分：passed=True；三帧解析力/能量差分最大误差5.18223e-09 eV/Å。固定常数比值0.99924683201的诊断保留在JSON。
- 原生LAMMPS连续KMC：3跳/4态，36次合格搜索，11.3297197 ns，重访0次。
- 非磁性周期QE E/F：passed=True；3次真实SCF，非磁性周期4Al，2×2×2 k点，解析力/能量差分误差2.4476e-05 eV/Å。只检验周期电子E/F合同，不是Ni精度或晶体DFT-KMC。
- 固定H的NH3真实DFT事件：passed=True；139次真实收敛SCF记录，前向势垒1.235144 eV，鞍点力0.000134207 eV/Å；最低两曲率[-20.49213716512726, 133.6288146935482]，双向回落连接通过，随后1次KMC提交与独立随机数/坐标/时钟重放通过。3个H固定，只放开N，不代表晶体或合金DFT-KMC。

Ni原始自旋输入第3次SCF不收敛；后一次预期非磁性测试漏清ASE默认磁矩，生成nspin=2，核对后只终止了本作业专有进程组；更正为实际nspin=1后仍有SCF不收敛。因此改用周期Al作接口对照，Ni仍未通过，所有失败目录保留。
NH3 grid_level=2首次计算在终态曲率对称性门槛被拒绝；只把积分网格提高到4、SCF阈值从1e-10收紧到1e-12，保持曲率/鞍点准入门槛不变后通过。原始RESULT.json残留搜索阶段的kinetic_time_assigned=false；真实KMC是否发生以commit/step.json、target.json、checkpoint.json及只读重放核验为准。后续驱动已同步该元数据。
该NH3示例固定三个H，采用最小基组和声明的1e13 Hz尝试频率，300 K模型等待时间约2.6691e7 s。这个数值只验证速率/随机数/时钟链路，不是对真实NH3反转寿命的预测，更不是晶体或多主元合金DFT-KMC验证。
LAMMPS最初与ASE的严格逐值对照没有通过（总能差0.074117 eV、力差0.001096 eV/Å）。LAMMPS funcfl使用27.2×0.529，ASE使用CODATA Hartree×Bohr；固定代码常数约定对齐的对照和原生能量有限差分分开报告，不以调大容差覆盖原始失败。LAMMPS测试使用独立MPICH/mpi4py及COMM_SELF，没有替换共享软件。
常数约定的直接来源：[LAMMPS stable_29Aug2024 pair_eam.cpp](https://github.com/lammps/lammps/blob/stable_29Aug2024/src/MANYBODY/pair_eam.cpp)。Al赝势来自[QE官方PSLibrary Al页面](https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/al)，实际UPF SHA256为450c947cbbf30c33a5a77685bbe9a270947816f8a93837c02c749d0ee4e3ab4a。
本轮没有VASP真实计算，没有晶体DFT鞍点/DFT-KMC验证，也没有原生LAMMPS GPU路径验证。DeePMD/MACE确实在GPU求力；本轮DFT是CPU电子计算。

## 故障恢复与结果完整性

取消本作业srun步、杀死本项目协调器、重命名本项目control.json、SIGSTOP本项目持有claim的worker，四项均先观察到失败，再确认旧step停止，恢复到第2步。先前提交证明不变，事件ID、RNG、时钟与不间断参考一致，坐标误差不超过7.82e-14 Å。没有主动修改真实NIC、GPFS服务或其他用户进程。
调度COMPLETED不等于全矩阵通过：747101中的回归首次受tests包遮蔽失败、MACE首次缺绘图库；747219故障/环尝试在DP/e3nn加载前失败；747221有一个资源启动失败。各次原始失败均保留，之后的成功项单独核对。

- `extended_validation_20261107_v1`：13974个文件SHA256通过，归档SHA256 `887290a4277d87d4600da9028a0e21256d219ab208aa5c84f4bb7067186d9351`。
- `faults_loops_20261107_v1`：298个文件SHA256通过，归档SHA256 `b05b78765b6a70274e4f766f8a9edb05e2564cb78c6216f211eee404693b2dfe`。
- `faults_loops_20261107_v2`：5187个文件SHA256通过，归档SHA256 `b600eb96aa86040b20f7e95d6758215f7d86d16f057ac336fe7d3f8aa7f6145f`。
- `alloy_generic_20261107_v1`：1660个文件SHA256通过，归档SHA256 `c817b5f2becfa4295bd5fbee4deed98583ecc64b70846f51ba8aebf477614392`。
- `generic_entry_20261107_v1`：560个文件SHA256通过，归档SHA256 `7621da985cad6b83abf6454e150b00ac1271b0167dfb09b916368cca53000afa`。
- `20261107_extended_v1`：16794个文件SHA256通过，归档SHA256 `57de960668e0806eecd09a8be3b82378558a398975af34482b44f1a186bfcccf`。

最后CPU归档包含先前GPU记录；其中13869个原始GPU目录文件与首次归档SHA256逐项一致，没有覆盖先前科学结果。不同归档有重复文件，以上文件数不能直接相加为独立文件总数。

## 新实现与可运行入口

最终内核90个模块与wheel逐文件一致。8卡计时使用较早快照，随后只修改Windows状态文件I/O与QE错误报告：差异模块为engine/contracts.py, engine/distributed.py, engine/espresso_calculator.py；原始快照完整保留。后续GPU合金/含环/故障计算使用最终快照。
- `mlkmc/engine/minimum_cache.py`：双容量限制LRU，0关闭，默认64条/128 MiB。
- `ForceProvider.evaluate_batch`和`ProviderBatchNEB`：DeePMD同构帧原生batch，其他provider逐帧回退；IDPP插值不会被ML批量力覆盖。
- `PySCFCalculator/VerifiedEspresso`：真实电子计算桥接及显式收敛门槛。
- `tools/audit_single_commit.py`：跨目录/跨作业单次提交的只读证明、速率、RNG、时钟、坐标核验；可生成动画，不重算势。
- `make_benchmark.py --alloy-elements Co Cr Fe Ni`：普通benchmark生成器支持均衡随机多组元占位，随后仍用同一协调器，无合金专用KMC算法。
- 动画自动选择fs/ps/ns等时间单位，非周期分子不再按真空盒缩小显示。
- `examples/unified_kernel/continuous_gpu.slurm`：通用从头计算入口；748192已实测脚本体、当前90模块和一张V100上的1步完整链路，含12次合格搜索和重放/导出。

本机/Linux与Slurm完整命令见`release/RUN.zh-CN.md`和`docs/EXTENDED_TEST_CAMPAIGN_2026-11-07.zh-CN.md`。输出用新目录；继续旧目录需要原有源码/模型/参数/环境身份。通用入口是`python -m mlkmc.engine.cli`及`tools/run_offkmc_slurm.sh --persistent`。

## 尚未完成

- 多个真实位错环稳定吸收间隙后长大/缩小的连续KMC。当前只验证了两个迁移连接与一次提交。
- 主流DFT的晶体鞍点、多MPI资源协同与DFT-KMC；VASP真实适配验证。
- NEB批量求力的性能收益、曲率批处理、长期内存稳定性、跨作业模型常驻、更多节点与数百GPU。
- 自动事件发现覆盖/完备性、超盆加速、多主元合金材料精度与跨尺度物理标定。当前是可运行通用内核验证版，不是任意材料的生产认证版。
