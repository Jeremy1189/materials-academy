# 10.3 从已提交的 KMC 跃迁到缺陷库存

2026 年 12 月 6 日

将已经通过回放的纯钨 KMC 事件 E0000f 转成同一套 54 个 BCC 参考格点上的前后库存。导出重新核对随机事件、时刻、完整坐标、检查点和事件证明文件指纹，并以只读方式查验原始提交。两帧都为 0 个空位、1 个额外间隙原子。多占位从格点 40 移至 26，在 6³ 体元中由 `[3,3,3]` 移至 `[4,4,4]`。两帧分别进入 OKMC 和 SRSCD 的初始化，均读到一个 I₁ 对象和相应位置。｜[两帧库存](inventory_verified.json) · [独立交接检查](handoff-check.json)

换用错误事件编号后，回放拒绝导出。将目录源端点移动 0.1 Å 并生成与该改动一致的检查点时，原始事件证明的端点对照仍会拒绝导出。档案同时保留两项未进入目录的尝试及原因，包括直接路径的高阶鞍点，以及横向扰动后全路径的收敛失败。这里的时钟来自有限目录及声明的前因子。向 OKMC 与 SRSCD 传递用于材料预测的迁移率时，仍需检验事件目录的覆盖范围和取向相关性。｜[端点检查](source-endpoint-check.json) · [原子路径与目录](../w_sia_neighbor_20261205/REPORT.zh-CN.md)

10.3 的原子提交、参考库存与对象初始化已完成守恒检查。高能级联中，按同一原子体积用 `b·A/Ω₀` 计算环的几何等效量，平滑和原始环几何分别给出 7.12 和 10.04，附近 WS 多占位为 14。几何等效量随环提取方式改变，无法由此确定哪些占位应归属于环。高能级联的联合库存仍保持进行中。｜[联合归属核查](loop-ownership-triage.json) · [高能级联的同源环和团簇](../w_ws_dxa_overlap_20261205/REPORT.zh-CN.md)

```powershell
$env:PYTHONPATH = (Get-Location).Path
$src = 'results/w_sia_neighbor_20261205/transverse/commit'
$reference = 'results/w_kmc_ws_handoff_20261206/bcc-reference.json'
python -m mlkmc.multiscale.defect_inventory $src --from-kmc-step --reference $reference --grid 6 6 6 --output results/w_kmc_ws_handoff_recheck.json
```

[平台回归](tests_current.log) · [机器可读测试记录](tests_current.xml)
