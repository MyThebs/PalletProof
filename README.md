# 归盘核对 · PalletProof

把照片库复制到 NAS 后，两个目录各有 11 个文件。原件里的一张底片没到，备份里却多了一份旧的调色记录。文件总数相等，漏掉的底片得按路径找。

PalletProof 在浏览器内按相对路径核对两个文件夹。尺寸相同的文件可以逐字节读完，遇到差异时标出第一个不同的位置。两块硬盘无法同时连接时，可以先存文件清单，再换盘比较。

[下载测试包](https://github.com/MyThebs/PalletProof/releases) · [报告问题](https://github.com/MyThebs/PalletProof/issues) · [English](#english)

![归盘核对的示例目录和差异列表](docs/zh.png)

## 在电脑上直接使用

1. 下载仓库源码并解压。用近期桌面版 Chrome 或 Edge 打开 [web/index.html](web/index.html)。初始 12 条路径为演示数据。
2. 在左侧选原件、右侧选备份。需要比对 NAS 时先在电脑上挂载共享文件夹。选入真实数据后，示例自动清空。浏览器可能询问是否“上传”，页面只在本地处理选中的文件。
3. 先查“备份缺失”“备份独有”和“有差异”。选中任一类可以筛选路径。两边都选文件夹时，点“逐字节核对”。文件按 1 MiB 分块读取，差异偏移从 0 算起，中途停止后可以继续。
4. “存清单”保存单侧 JSON，导入后只核对路径、大小和修改时间。清单不能证明字节相同。“导出全部报告”包含全部路径和状态，不受筛选影响。清单和报告都可能含私人路径，分享前请检查。

相对路径保留大小写和 Unicode 形式。修改时间只作提示。空目录、权限、浏览器没有列出的文件不在核对范围内。每侧上限 100,000 个文件，清单上限 32 MiB。文件比较期间请勿改动目录，文件有变动时需重新选择。程序不做复制、删除或增量同步。页面刷新后会清空进度。

## TOS 7 测试包

请使用 **1.0.1 或更新的开发者测试版**。1.0.0 的 USTAR 归档未通过官方 T02 检查，1.0.1 已改用 GNU tar。已做本地浏览器、服务和双架构包结构测试，尚未完成 TOS 7 设备安装验证或平台审核。请在授权的隔离测试环境验证安装、启停、升级及卸载。

| 目标 | 应用 ID | TCP 端口 |
| --- | --- | --- |
| AMD64 | palletproof-x64 | 18763 |
| ARM64 | palletproof-arm64 | 18764 |

Go 服务只提供内嵌页面、图标、帮助和健康检查。端口模式独立于 TOS 登录，允许直连本机和私有地址的客户端访问静态页面。仅在可信局域网使用，不要向公网转发端口。服务没有 NAS 文件读写接口。程序本身不向服务器发送所选路径和文件，反馈链接由用户主动打开。

## 构建和复测

在仓库根目录运行。构建需要 Go 及 Python 3.10 或以上版本。每次输出使用新目录。浏览器测试另外需要 Python Playwright 和 Chromium，可用环境变量 `BROWSER_EXE` 指定桌面 Chrome。脚本不会安装工具。

```sh
python -B packaging/build.py --output artifacts --metadata release.json
python -B packaging/build.py --verify artifacts --metadata release.json
python -B packaging/test_packaging.py
python -B qa/acceptance.py
```

[打包说明](packaging/README.md) · [验证范围](docs/testing.md) · [MIT 许可证](LICENSE)

## English

PalletProof compares backup folders by relative path, then optionally checks equal-sized pairs byte by byte. The folder picker and all comparisons run in your browser. No file upload is required.

![PalletProof sample report](docs/en.png)

Open `web/index.html` in a recent desktop Chrome or Edge, choose **English**, then select the source and backup roots. Mount NAS shares on the desktop first. The bundled sample disappears when you load your first folder or inventory. Use **Verify bytes** to check live files in 1 MiB chunks. The first differing byte uses a zero-based offset.

For drives that cannot be connected together, save the first inventory, switch drives and load the JSON beside the second folder. Inventories carry metadata only. An unverified same-size pair can still differ. The full JSON report includes unfiltered relative paths. Keep these downloads private.

Paths are case-sensitive, without Unicode normalization. Empty directories, permissions and files omitted by the browser are out of scope. Up to 100,000 files per side and 32 MiB per inventory. Reselect folders after any change. Nothing is copied, deleted or synchronized.

Use 1.0.1 or later. The 1.0.0 archive format failed the official T02 check. Version 1.0.1 uses GNU tar. The AMD64 and ARM64 Debian packages are **test builds pending TOS 7 device validation**. On a trusted private LAN only, the Go service exposes embedded static content directly on the ports above. It does not use TOS account authentication or serve data from the NAS. Do not forward these ports to the internet. See [test scope](docs/testing.md). Please use [Issues](https://github.com/MyThebs/PalletProof/issues) for feedback, with synthetic file names and no personal data.

