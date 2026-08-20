# 飞书附件通用下载器

一个面向 Windows 新手用户的飞书附件下载工具。粘贴飞书链接后，程序会自动识别页面中的 PDF、Excel、Word 和 PowerPoint 附件，并尽可能保存到系统“下载”文件夹。

## 功能

- 支持 PDF：`.pdf`
- 支持 Excel：`.xlsx`、`.xls`、`.xlsm`
- 支持 Word：`.docx`、`.doc`
- 支持 PowerPoint：`.pptx`、`.ppt`
- 一个页面包含多个附件时自动全部处理
- 优先下载原始文件
- 原件下载被文件拥有者禁用时，自动保存飞书允许访问的 PDF 预览版
- 自动校验 PDF 文件头/结尾、Office 文件内部结构和原文件大小
- 同名文件自动编号，不覆盖已有文件
- 仅使用 Python 标准库，无需安装第三方依赖

## 工作方式

工具只读取当前飞书链接已经允许访问的内容：

1. 如果飞书允许原件下载，保存原始 PDF、Excel、Word 或 PowerPoint 文件。
2. 如果原件下载被禁用，但页面允许在线预览，保存为 `文件名（飞书预览版）.pdf`。
3. 如果页面既不允许下载也不允许预览，工具会停止并显示错误，不会绕过权限。

> PDF 预览版只能用于查看，不会保留 Excel 公式、宏、可编辑工作表、Word 修订记录或 PowerPoint 动画。

## 系统要求

- Windows 10 或 Windows 11
- Python 3.10 或更高版本

安装 Python 时请勾选 **Add python.exe to PATH**。

## 使用方法

1. 下载本仓库代码或 Release 压缩包并解压。
2. 确保 `启动下载器.cmd` 和 `feishu_attachment_downloader.pyw` 位于同一文件夹。
3. 双击 `启动下载器.cmd`。
4. 从浏览器地址栏复制完整的飞书链接。
5. 在下载器窗口中点击“粘贴”。
6. 点击“识别并下载全部附件”。
7. 完成后点击“打开下载文件夹”。

## 支持的链接类型

- 飞书文件预览链接
- 飞书文档中的附件
- 飞书 Wiki 页面中的附件
- 一个页面中嵌入的多个受支持附件

链接必须以 `http://` 或 `https://` 开头，并且域名属于 `feishu.cn`。

## 限制

- 工具不会读取 Chrome、Edge 等浏览器的 Cookie 或登录信息。
- 仅登录后才能访问、且没有公开预览权限的链接无法直接处理。
- 文件拥有者禁用原件下载时，只能保存飞书开放的预览格式。
- Excel/Word/PPT 的 PDF 预览分页和排版由飞书生成，可能保留原文件中的空打印区域。

## 安全与合规

- 仅下载你有权访问、保存和使用的文件。
- 请遵守飞书服务条款、文件版权以及所在组织的数据安全规定。
- 提交 Issue 时请勿粘贴私有飞书链接、Cookie、访问令牌或包含敏感信息的截图。
- 本工具不会修改飞书文件、分享权限或账号设置。

## Codex Skill

仓库同时提供可自动发现的 Codex Skill：

```text
skills/feishu-attachment-downloader
```

安装后，可以使用 `$feishu-attachment-downloader` 让 Codex 调用命令行下载器，或为新手启动图形界面。Skill 与主程序遵守相同的权限边界：只下载链接已经允许访问的原文件或飞书提供的 PDF 预览，不读取浏览器 Cookie，也不绕过访问控制。

## 开发

脚本只依赖 Python 标准库。语法检查：

```powershell
python -m py_compile feishu_attachment_downloader.pyw
```

## 许可证

[MIT License](LICENSE)
