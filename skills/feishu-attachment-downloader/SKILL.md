---
name: feishu-attachment-downloader
description: Download PDF, Excel, Word, and PowerPoint attachments from Feishu links on Windows when the user has permission to access them. Use for saving original files when allowed or Feishu-provided PDF previews when original download is disabled; do not use to bypass access controls or extract browser credentials.
---

# Feishu Attachment Downloader

Use the bundled standard-library downloader for Feishu attachment links. Preserve the user's authorization boundary: download only content the supplied link already permits the user to access.

## Choose the mode

- When the user supplies a Feishu URL and asks Codex to perform the download, prefer the command-line wrapper.
- When the user asks for a beginner-friendly window or wants to operate it themselves, launch the GUI.
- When the user only asks how to use or install the tool, explain the relevant steps without launching it.

## Requirements

- Require Windows 10 or 11 and Python 3.10 or newer.
- Accept only `http://` or `https://` links whose host belongs to `feishu.cn`.
- The downloader uses only the Python standard library and does not reuse browser login state.

## Command-line download

From this skill directory, run:

```powershell
python scripts/feishu_attachment_downloader_cli.py "<feishu-url>"
```

Use `--output "<folder>"` only when the user requests a destination other than the Windows Downloads folder. Report the saved filenames and distinguish original files from PDF preview fallbacks.

## GUI download

Launch `scripts/启动下载器.cmd`. Tell the user to paste the complete Feishu link, click “识别并下载全部附件”, and use “打开下载文件夹” after completion.

## Permission and fallback rules

- Prefer the original PDF, Excel, Word, or PowerPoint file when Feishu permits it.
- If original download is disabled but Feishu exposes a PDF preview, save the preview and label it accurately as non-editable.
- Never claim that a PDF preview preserves Excel formulas or macros, Word revisions, or PowerPoint animations.
- Do not read or request browser cookies, access tokens, CSRF values, DevTools exports, or account credentials.
- Do not bypass disabled preview, sharing restrictions, login requirements, or organization controls. If the link cannot be accessed, ask for a permitted share link or explain that the owner must enable access.

The bundled downloader validates PDF structure, Office container structure, and available size metadata before reporting success. Do not describe a file as complete when validation fails.
