# 10.1 纯钨自间隙原子邻位路径

2026 年 12 月 6 日归档

沿用已归档 MNB EAM 势和 55 个钨原子的 3×3×3 BCC 周期胞。把低能自间隙构型整体平移半个 [111] 晶格矢量，并按最小镜像下的总平方位移匹配同种原子的索引。WS 检验确认，多占位由 `[4.7475, 4.7475, 4.7475] Å` 转至 `[6.33, 6.33, 6.33] Å`，最大匹配单原子位移约 1.63 Å。｜[端点匹配](endpoint-mapping.json) · [计算输入](project.json)

| 路径 | 结果 | 物理验收 |
|---|---|---|
| 直接 NEB | 最高点相对初态约 0.9491 eV，最大力约 0.00204 eV/Å | 最低两个曲率约 −1.731、−1.730 eV/Å²，候选属于高阶鞍点，目录拒收 |
| 横向扰动后的 NEB | 用高阶鞍点的第二条不稳定方向扰动路径内点，最大扰动 0.18 Å。最高点的候选能差降到约 0.1160 eV，局部图像力为 9.54×10⁻⁶ eV/Å | 全路径迭代未达收敛要求。图像能量出现多个峰谷，因此对局部最高点继续做独立鞍点检查 |

直接和横向扰动路径使用同一组邻位端点。局部候选和全路径都按其各自的收敛、曲率与双向连通证据记录。候选峰值能差仅用于定位下一步校验。｜[直接路径](search/tasks/w_sia_neighbor_111/result.json) · [扰动依据](transverse/seed.json) · [完整路径回执](transverse/search/tasks/w_sia_neighbor_transverse/result.json) · [逐图像力与能量](transverse/image-audit.json)

## 独立事件验收及 KMC 回放

从横向试算保存的第 1 张内点图像单独核查。最大力为 9.54×10⁻⁶ eV/Å，最低两个曲率为 −0.97267 和 +0.26535 eV/Å²。沿负模的双向弛豫分别连接经检查的初态和产物。正、反势垒为 0.116020、0.116014 eV。占位核对确认多占位跨到 [111] 最近邻，位移约 2.741 Å，同时分裂方向转过约 71.0°。因此，这个具体的通道是一次伴随取向变化的平移，能与同一格点重取向及高阶鞍点候选区分。｜[完整事件证明](transverse/fragment-search/tasks/w_sia_fragment_001/result.json) · [占位与方向复核](transverse/fragment-audit.json)

纯钨试算目录增加一个双向通道。在声明的常数前因子 10¹³ s⁻¹ 下，600、900、1,200 K 的正向单通道速率分别为 1.06×10¹²、2.24×10¹² 和 3.26×10¹² s⁻¹。对这个有限目录，900 K 的已登记源态逃逸速率由空目录的零贡献增加到 2.24×10¹² s⁻¹。KMC 以种子 20261206 提交并回放了一个跃迁，抽到的等待时间为 0.604 ps。该等待时间属于一次随机抽样。真实总逃逸率、其他取向通道的相对权重和振动前因子仍需独立证据。｜[目录](transverse/catalog/catalog.json) · [KMC 提交](transverse/advance.log) · [回放](transverse/replay.log)

10.1 的纯钨代表构型新通道搜索已验收。10.3 的扩展目录覆盖、对象库存交接，以及 09.2 的标定与外推仍分别按原关口推进。

```powershell
$env:PYTHONPATH = (Get-Location).Path
$src = 'results/w_sia_neighbor_20261205/transverse'
$out = 'results/w_sia_neighbor_reverify'
python -m mlkmc.engine.cli run "$src/validate-fragment-project.json" --output "$out/search" --workers 1 --threads 1
python -m mlkmc.engine.cli export "$src/validate-fragment-project.json" --search-output "$out/search" --output "$out/catalog"
python -m mlkmc.engine.cli advance "$out/catalog" --temperature 900 --seed 20261206 --output "$out/commit"
python -m mlkmc.engine.cli replay-step "$out/commit"
```

[完整平台回归](tests.log) · [机器可读测试记录](tests.xml)
