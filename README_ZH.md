### 你好，我是 Jacob Jin · `@CarryDream`

**资深全栈工程师 · 独立产品开发者 · AI 工程实践者** · 上海 · [English](./README.md)

十余年软件研发经验，长期参与高可靠业务系统架构与交付；业余持续打磨本地优先的桌面工具、跨平台系统服务、浏览器插件、空间可视化与 3D 交互产品，并围绕 AI Agent 与图形计算做一线技术研究。

> [!NOTE]
> **关注方向**：把前沿技术落到具体工作流痛点中——涵盖 **AI Agent / MCP 工程化**、**Rust / Tauri / .NET 桌面与本地服务**、**Chrome 浏览器扩展**、**GIS 空间与 3D 立体可视化**、**WebGPU 仿真** 与 **本地视觉推理**。

---

### 研究与技术实践

| 方向 | 核心实践与原型 | 关键技术 |
| :--- | :--- | :--- |
| **AI Agent、MCP 与模型评测** | 构建可复用的 Agent Skills 与多模态工作流库、数据库/文档类 MCP Server、覆盖推理/代码/视听多维度的模型评测体系，以及交互式大模型演化时间线。 | `MCP` `Agent Skills` `Spring AI` `Python` `TypeScript` |
| **跨平台本地打印代理服务** | 面向公网 Web 应用的本地 PDF / 图片面单与热敏指令打印服务：支持 Windows `winspool` 与 macOS/Linux `CUPS/IPP`、HTTPS/PNA 本机配对与防 SSRF、热敏条码锐度增强、配货信息叠加、零依赖 TS SDK 及 NativeAOT 验签。 | `.NET 9` `NativeAOT` `CUPS / IPP` `WebSocket` `TypeScript` |
| **浏览器扩展（Chrome MV3）** | 围绕网页结构化信息采集、购物页衣物识别与数字衣橱同步（`STILL` 配套扩展），以及集成本地 AI 模型的交互式填报与决策辅助开发 Manifest V3 插件。 | `Chrome MV3` `TypeScript` `Content Scripts` `Local AI` |
| **GIS 空间资产与立体仓储演示** | 面向校园/园区房屋资产管理与商业空间治理的 GIS 可视化原型，以及仓库立体分拣 3D 交互演示平台（支持矢量瓦片、空间索引、楼层/库位联动与业务数据可视化）。 | `MapLibre GL` `PMTiles` `Leaflet` `Three.js` `ECharts` |
| **WebGPU 与本地 3D 仿真** | 浏览器 WebGPU 计算着色器实验（群集、海洋、元球、粒子 — `WebGPU Lab`）；100% 本机闭环的 3D 试衣与参数化布料悬垂模拟（`STILL`）；2D/3D 网页游戏引擎实践（`StarRoam`、`GardenDefense`）。 | `WebGPU` `Three.js` `Babylon.js` `Havok` `Phaser 3` |
| **本地视觉与网络诊断工具** | 自托管 ONNX 证件照抠图与自动构图平台（`ID Photo Studio`）；浏览器 / TLS / HTTP2 指纹与 BGP 拓扑诊断平台（`NetFP Lab`）；Rust 高并发网络探测（`NetScan`）与开放测试数据引擎（`MockForge`）。 | `Go` `Rust` `Tokio` `ONNX Runtime` `Hono` |

---

### 桌面端产品

<table>
  <tr>
    <td width="50%" valign="top">
      <strong><a href="https://dbflux.visual-magic.cn/">DBFlux</a></strong>&nbsp; <code>桌面工具</code><br><br>
      本地优先的 DBF / Excel / 剪贴板数据互转工具，打通旧格式数据与现代电子表格工作流。<br><br>
      <sub><code>Rust</code> <code>Tauri 2</code> <code>React</code> · <a href="https://dbflux.visual-magic.cn/">dbflux.visual-magic.cn ↗</a></sub>
    </td>
    <td width="50%" valign="top">
      <strong><a href="https://pdfseal.art/">PDFSeal</a></strong>&nbsp; <code>桌面工具</code><br><br>
      纯本地运行的 PDF 批量电子签章助手，支持批量盖章、骑缝章、水印及 <code>p12/pfx</code> 数字签名。<br><br>
      <sub><code>Rust</code> <code>Tauri</code> <code>React</code> · <a href="https://pdfseal.art/">pdfseal.art ↗</a></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong><a href="https://github.com/CarryDream/bing-wallpaper-pro">Bing 壁纸 Pro</a></strong>&nbsp; <code>开源</code><br><br>
      原生 Bing 每日壁纸客户端，内置 SQLite 本地图库归档、UHD 降级、托盘驻留与双屏拼接。<br><br>
      <sub><code>Rust</code> <code>Tauri</code> <code>SQLite</code> · <a href="https://zhaolei.cyou/">zhaolei.cyou ↗</a></sub>
    </td>
    <td width="50%" valign="top">
      <strong><a href="https://github.com/CarryDream/weiguang">微光 Weiguang</a></strong>&nbsp; <code>Live · v0.1.28</code><br><br>
      安静克制的黑白风格 Windows 桌面陪伴伙伴，集成眼神互动、待办、便签、专注计时与健康提醒。<br><br>
      <sub><code>Rust</code> <code>Tauri 2</code> <code>Windows</code> · <a href="https://hiweiguang.xyz/">hiweiguang.xyz ↗</a></sub>
    </td>
  </tr>
</table>

### Web、3D 与交互作品

<table>
  <tr>
    <td width="50%" valign="top">
      <strong><a href="https://www.visual-magic.top/">VisualMagic</a></strong>&nbsp; <code>3D Web</code><br><br>
      沉浸式 3D 照片视觉展示平台，支持多种主题特效场景、手势交互与面部表情识别。<br><br>
      <sub><code>React</code> <code>Three.js</code> <code>MediaPipe</code> · <a href="https://www.visual-magic.top/">visual-magic.top ↗</a></sub>
    </td>
    <td width="50%" valign="top">
      <strong><a href="https://github.com/CarryDream/StarRoam">StarRoam · 星球漫游</a></strong>&nbsp; <code>3D 游戏</code><br><br>
      浏览器端第三人称 3D 太空滚球闯关游戏，含物理机关、全息幽灵竞速与可视化关卡工坊。<br><br>
      <sub><code>TypeScript</code> <code>Babylon.js</code> <code>Havok</code></sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <strong><a href="https://miaotools.art/">妙具 MiaoTools</a></strong>&nbsp; <code>Web 产品</code><br><br>
      轻量高效的在线创意与开发效率工具集合站，专注清晰分类与即开即用。<br><br>
      <sub><code>Astro</code> <code>React</code> <code>Tailwind CSS</code> · <a href="https://miaotools.art/">miaotools.art ↗</a></sub>
    </td>
    <td width="50%" valign="top">
      <strong><a href="https://clock.visual-magic.top/">专注时钟</a></strong>&nbsp; <code>Web 产品</code><br><br>
      毛玻璃风格时间管理页面，集成模拟/数字时钟、世界时区、番茄钟、倒计时与定时提醒。<br><br>
      <sub><code>React</code> <code>TypeScript</code> <code>Vite</code> · <a href="https://clock.visual-magic.top/">clock.visual-magic.top ↗</a></sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <strong><a href="https://www.aisync.cyou/">宜童快乐学习乐园</a></strong>&nbsp; <code>互动学习</code><br><br>
      面向儿童的直观图形化互动学习导航站，整合故事小电台、阅读、绘画、手工、数学、音乐与建构资源，支持收藏与家长设置。<br><br>
      <sub><code>Web App</code> <code>Interactive Learning</code> · <a href="https://www.aisync.cyou/">aisync.cyou ↗</a></sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>更多开源工具</strong> — 桌面额度小组件、保活脚本、日历与早期工具</summary>
<br>

| 项目 | 说明 | 技术栈 |
| :--- | :--- | :--- |
| **[cpa-quota-widget](https://github.com/CarryDream/cpa-quota-widget)** | 跨平台桌面 API 额度悬浮卡片，支持隐私脱敏、磁吸对齐与系统主题同步（`v0.1.0`）。 | `Rust` `Tauri` `TypeScript` |
| **[supabase-keep-alive](https://github.com/CarryDream/supabase-keep-alive)** | 轻量多项目 Supabase 保活运行器与实时状态监控页。 | `Python` `GitHub Actions` |
| **[exam-calendar](https://github.com/CarryDream/exam-calendar)** | 精简高效的考试日程与日历管理工具。 | `Rust` |
| **[WPF.DBF](https://github.com/CarryDream/WPF.DBF)** | 早期 WinForm / WPF 版 DBF 与 Excel 双向筛选转换工具（`v1.0`）。 | `C#` `WPF` |

</details>

---

### 技术栈

| 领域 | 常用技术 |
| :--- | :--- |
| **编程语言** | `TypeScript` `JavaScript` `Rust` `C#` `Java` `Go` `Python` |
| **前端、图形与 GIS** | `React 19` `Vue` `Astro` `Tailwind CSS` `WebGPU` `Babylon.js` `Three.js` `Phaser 3` `MapLibre GL` `PMTiles` `ECharts` |
| **桌面、扩展与后端** | `Tauri 2` `GPUI` `.NET 9 / NativeAOT` `Chrome MV3` `Spring` `Node.js` `Hono` |
| **数据与存储** | `PostgreSQL` `Oracle` `MySQL` `SQLite` `Redis` `Supabase` |
| **AI 与多模态** | `AI Agents & Skills` `MCP` `ONNX Runtime` `MediaPipe` `OCR 与多模态工作流` |
| **工程与运维** | `Docker` `Linux` `Nginx` `GitHub Actions` `Shell` |

---

<sub>上海 · 10+ 年软件开发经验 · <a href="https://github.com/CarryDream">github.com/CarryDream</a> · 把事情做清楚，把工具做好用。</sub>
