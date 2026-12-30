# 归盘核对 PalletProof · TOS 7 原生包

两种处理器各用一份独立的单包 Deb。两个 App ID 暂按下表预留在本地。平台尚未核名。未传元数据时生成本地验证稿。仓库的开发者测试包另传入 release.json，仍需 TOS 实机验证。

| 平台 | Debian 架构 | App ID 与运行用户 | TCP 端口 | 产物 |
|---|---|---|---:|---|
| x86_64 | amd64 | palletproof-x64 | 18763 | palletproof-x64_x86_64.deb |
| aarch64 | arm64 | palletproof-arm64 | 18764 | palletproof-arm64_aarch64.deb |

## 本地打包

从项目根目录执行。使用已有的 Python 3.10 以上版本和 Go 编译器，不联网安装依赖。脚本只读 `server/main.go` 和 `web` 下的 `index.html`、`icon.svg`、`icon.png`，在临时目录内交叉编译。每次选用未存在的输出目录。

```powershell
python -B -X utf8 .\packaging\build.py --output .\artifacts
python -B -X utf8 .\packaging\build.py --verify .\artifacts
python -B -X utf8 .\packaging\test_packaging.py
```

两个 .deb 各有一份 .sha256。共同的 `audit.json` 记录输入与成品的校验值、ELF 架构、语言覆盖和待办。核对命令须使用打包时的源文件及同一份元数据。退出码 0 仅说明本地检查通过，校验失败或目录已存在时打包器返回 2。测试使用临时合成资源，结束后清理，不复制到交付包。

## 包内设计

- `config.ini`、语言文件、SVG、服务和程序都位于 `/usr/local/<App ID>/` 下。服务由 TOS 创建的专用用户启动，非 root。全静态 Go 二进制不依赖目标机 Go 和 C 运行库，附带 Go 及其所用依赖的许可。
- 浏览器通过 `http://${ip}:端口` 直连，在新标签页打开。仅适合可信私有网络，页面不要求 TOS 账户验证。勿映射到公网。除回环和私有地址限制外，共享局域网的其他用户仍可能打开静态页面。应用无 NAS 文件或账户操作，不请求共享目录，不接收上传。程序内嵌网页和 PNG，同包另附 `webui.bz2`。直接端口模式不配置 nginx 或平台套接字。
- 安装时用绝对路径注册应用目录中的 systemd 单元并重启服务。升级前停止旧服务，升级后重启。移除时停止、取消启用，文件由 dpkg 清理。脚本没有网络操作，不创建账号或递归删除目录。单元仅列出可缺省的应用内 data 和 logs 路径，程序不创建文件。
- 商店元数据涵盖 26 种语言环境，简体中文、繁体中文和英文各有说明，其他语言环境按指南采用英文。实际交互界面为中文及英文两种。

## 重新打包与上架核对

| 核验事项 | 处理 |
|---|---|
| 公开署名与邮箱 | 默认构建只有项目名。开发者测试包使用 release.json 中的公开署名与提交标识。 |
| 帮助与反馈 | 开发者测试包的帮助页链接到仓库说明，使用反馈由 GitHub Issues 受理。未传元数据时帮助为随包的 `/help`。 |
| 元数据重建 | 获得授权和真实信息后，另存仅含三个字符串字段 `publisher`、`email` 和 `help_url` 的 UTF-8 JSON。帮助页用公开 HTTPS 地址。打包和核对命令均加 `--metadata` 及该文件路径。这些字段将公开写入两个包。 |
| 账号及上架 | 核对两个不可改名的 App ID 是否可用。使用同一开发者账号、相同软件名称和公开 GitHub 或 Gitee 仓库，按架构分别选择对应 Release 附件。包型均为 Deb。不得把本地测试稿当成正式附件。 |
| 设备与审核 | 分架构运行可信来源的官方自检，在 TOS 7 验证安装、端口占用、启动及停止、网页 `/`、`/health`、`/help`、文件核对、升级、重启和卸载。检查图标与说明、截图、许可、反馈链接及最终版本和摘要。 |

## 自查范围与依据

本地测试使用项目自己的 Go 服务和一次性网页夹具，分别生成两套包。测试覆盖重建一致性、嵌入资源、错配架构、归档截断、权限、输出防覆盖及非法元数据。装有 Bash 或 libarchive tar 时还会分别执行生命周期模拟和独立解包验证。模拟仅调用自定义的空服务管理器，不操作主机服务。无 TOS 真机和官方审核结果。

参考 [TOS 7 开发指南第 8 章](https://github.com/terramaster-tos/tos-app-pkg-tools/blob/main/TOS%207%20Application%20Development%20Guide/08_Deb_Development.md)、[审核标准](https://github.com/terramaster-tos/tos-app-pkg-tools/blob/main/TOS%207%20Application%20Development%20Guide/16_Review_Standards.md)、[上架流程](https://github.com/terramaster-tos/tos-app-pkg-tools/blob/main/TOS%207%20Application%20Development%20Guide/15_Publishing_Process.md)、[官方自测说明](https://github.com/terramaster-tos/tos-app-pkg-tools/tree/main/TOSAppSelfTestingTool) 和 [奖励公告](https://forum.terra-master.com/en/viewtopic.php?t=10736)。查阅日期 2026 年 12 月 30 日，[仓库版本](https://github.com/terramaster-tos/tos-app-pkg-tools/tree/e8e48a772465a683c341c38e80bb566ac60d52d2)。

