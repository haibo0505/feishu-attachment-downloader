from __future__ import annotations

# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Contributors

import http.cookiejar
import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import tkinter as tk
from tkinter import messagebox, ttk


BG = "#F5F7FB"
CARD = "#FFFFFF"
TEXT = "#172033"
MUTED = "#667085"
BLUE = "#3370FF"
GREEN = "#18A957"
ORANGE = "#E66A1F"
RED = "#D92D20"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36"
)
STREAM_HOST = "https://internal-api-drive-stream.feishu.cn"

SUPPORTED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/vnd.ms-excel.sheet.macroenabled.12",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.ms-powerpoint",
}
OOXML_SUFFIXES = {".xlsx": "xl/workbook.xml", ".xlsm": "xl/workbook.xml",
                  ".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}
OLE_SUFFIXES = {".xls", ".doc", ".ppt"}


@dataclass
class FileCandidate:
    token: str
    name: str = "飞书附件"
    mime_type: str = ""
    embedded_size: int = 0
    version: str = ""
    expected_size: int = 0
    mount_point: str = ""
    available_preview_types: set[int] | None = None


@dataclass
class DownloadResult:
    path: Path
    source_name: str
    is_original: bool


def safe_filename(name: str) -> str:
    value = re.sub(r'[<>:"/\\|?*]', "_", name).strip(". ")
    return value or "飞书附件"


def available_path(folder: Path, name: str) -> Path:
    path = folder / safe_filename(name)
    if not path.exists():
        return path
    number = 2
    while True:
        candidate = folder / f"{path.stem} ({number}){path.suffix}"
        if not candidate.exists():
            return candidate
        number += 1


def decode_json_text(value: str) -> str:
    try:
        return json.loads('"' + value + '"')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return value


def create_session() -> tuple[urllib.request.OpenerDirector, http.cookiejar.CookieJar]:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    return opener, jar


def fetch_page(
    opener: urllib.request.OpenerDirector,
    url: str,
) -> tuple[str, str, bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(request, timeout=45) as response:
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        disposition = response.headers.get("Content-Disposition", "")
        content = response.read()
    if content_type in SUPPORTED_MIME_TYPES:
        return content_type, "", content, disposition
    return content_type, content.decode("utf-8", errors="replace"), content, disposition


def filename_from_disposition(disposition: str) -> str | None:
    encoded = re.search(r"filename\*=UTF-8''([^;]+)", disposition, re.I)
    if encoded:
        return urllib.parse.unquote(encoded.group(1))
    plain = re.search(r'filename="?([^";]+)', disposition, re.I)
    return plain.group(1) if plain else None


def discover_candidates(page_html: str, final_url: str) -> tuple[list[FileCandidate], str]:
    found: list[FileCandidate] = []
    seen: set[str] = set()
    obj_tokens = re.findall(r'"obj_token":"([^"]+)"', page_html)
    root_mount_token = obj_tokens[0] if obj_tokens else ""

    pattern = (
        r'"token":"([^"]+)","mimeType":"([^"]+)",'
        r'"size":(\d+),"name":"((?:\\.|[^"])*)"'
    )
    for token, mime_type, size, encoded_name in re.findall(pattern, page_html):
        mime_type = mime_type.lower()
        if mime_type not in SUPPORTED_MIME_TYPES or token in seen:
            continue
        seen.add(token)
        found.append(
            FileCandidate(
                token=token,
                name=decode_json_text(encoded_name),
                mime_type=mime_type,
                embedded_size=int(size),
            )
        )

    # Direct PDF/file pages usually expose their own token here.
    for token in obj_tokens:
        if token not in seen:
            seen.add(token)
            found.append(FileCandidate(token=token))

    parsed = urllib.parse.urlsplit(final_url)
    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) >= 2 and path_parts[-2] == "file":
        token = path_parts[-1]
        if token not in seen:
            found.append(FileCandidate(token=token))
        if not root_mount_token:
            root_mount_token = token
    return found, root_mount_token


def csrf_from_jar(jar: http.cookiejar.CookieJar) -> str | None:
    return next((cookie.value for cookie in jar if cookie.name == "swp_csrf_token"), None)


def common_headers(share_url: str, csrf_token: str) -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Referer": share_url,
        "X-CSRFToken": csrf_token,
        "X-Requested-With": "XMLHttpRequest",
    }


def fetch_file_info(
    opener: urllib.request.OpenerDirector,
    origin: str,
    share_url: str,
    csrf_token: str,
    candidate: FileCandidate,
) -> FileCandidate | None:
    headers = {**common_headers(share_url, csrf_token), "Content-Type": "application/json"}
    request = urllib.request.Request(
        origin + "/space/api/box/file/info/",
        data=json.dumps({"file_token": candidate.token}).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with opener.open(request, timeout=40) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    if payload.get("code") != 0:
        return None
    info = payload.get("data") or {}
    mime_type = str(info.get("mime_type") or candidate.mime_type).lower()
    if mime_type not in SUPPORTED_MIME_TYPES:
        return None
    candidate.mime_type = mime_type
    candidate.name = safe_filename(str(info.get("name") or candidate.name))
    candidate.version = str(info.get("version") or "")
    candidate.expected_size = int(info.get("size") or candidate.embedded_size or 0)
    candidate.mount_point = str(info.get("mount_point") or "")
    candidate.available_preview_types = {
        int(value) for value in info.get("available_preview_type", [])
    }
    return candidate


def validate_pdf(path: Path) -> None:
    size = path.stat().st_size
    with path.open("rb") as source:
        if source.read(5) != b"%PDF-":
            raise RuntimeError("下载内容不是有效的 PDF。")
        source.seek(max(0, size - 4096))
        if b"%%EOF" not in source.read():
            raise RuntimeError("PDF 文件末尾不完整。")


def validate_original(path: Path, expected_size: int) -> None:
    actual_size = path.stat().st_size
    if expected_size and actual_size != expected_size:
        raise RuntimeError(f"文件大小不完整：{actual_size}/{expected_size} 字节。")
    suffix = path.suffix.lower()
    with path.open("rb") as source:
        signature = source.read(8)
    if suffix == ".pdf":
        validate_pdf(path)
    elif suffix in OOXML_SUFFIXES:
        if not signature.startswith(b"PK") or not zipfile.is_zipfile(path):
            raise RuntimeError("Office 文件压缩结构无效。")
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or OOXML_SUFFIXES[suffix] not in names:
                raise RuntimeError("Office 文件缺少必要的内部结构。")
    elif suffix in OLE_SUFFIXES and signature != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise RuntimeError("旧版 Office 文件签名无效。")


def download_response(
    opener: urllib.request.OpenerDirector,
    request: urllib.request.Request,
    temp_path: Path,
    callback: Callable[[int], None] | None = None,
) -> tuple[int, str, str]:
    downloaded = 0
    with opener.open(request, timeout=150) as response, temp_path.open("wb") as target:
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        disposition = response.headers.get("Content-Disposition", "")
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
            downloaded += len(chunk)
            if callback:
                callback(downloaded)
    return downloaded, content_type, disposition


def try_original_download(
    opener: urllib.request.OpenerDirector,
    headers: dict[str, str],
    candidate: FileCandidate,
    root_mount_token: str,
    temp_path: Path,
    callback: Callable[[int], None] | None = None,
) -> bool:
    query = urllib.parse.urlencode(
        {
            "mount_node_token": root_mount_token or candidate.token,
            "mount_point": candidate.mount_point,
            "version": candidate.version,
        }
    )
    url = f"{STREAM_HOST}/space/api/box/stream/download/all/{candidate.token}/?{query}"
    request = urllib.request.Request(url, headers=headers)
    try:
        download_response(opener, request, temp_path, callback)
        return True
    except urllib.error.HTTPError as error:
        if error.code in {400, 401, 403, 404, 406}:
            return False
        raise


def select_preview_type(candidate: FileCandidate) -> int | None:
    available = candidate.available_preview_types or set()
    if candidate.mime_type == "application/pdf":
        for value in (22, 9, 15):
            if value in available:
                return value
    else:
        for value in (9, 15):
            if value in available:
                return value
    return None


def download_preview_pdf(
    opener: urllib.request.OpenerDirector,
    headers: dict[str, str],
    candidate: FileCandidate,
    temp_path: Path,
    callback: Callable[[int], None] | None = None,
) -> None:
    preview_type = select_preview_type(candidate)
    if preview_type is None:
        raise RuntimeError(f"“{candidate.name}”不允许原文件下载，也没有可用的 PDF 预览。")
    query = urllib.parse.urlencode(
        {"preview_type": preview_type, "version": candidate.version}
    )
    url = (
        f"{STREAM_HOST}/space/api/box/stream/download/preview/"
        f"{candidate.token}/?{query}"
    )
    request = urllib.request.Request(url, headers=headers)
    _, content_type, _ = download_response(opener, request, temp_path, callback)
    if content_type != "application/pdf":
        raise RuntimeError(f"“{candidate.name}”的预览流不是 PDF。")
    validate_pdf(temp_path)


def preview_filename(original_name: str) -> str:
    stem = Path(original_name).stem
    return safe_filename(f"{stem}（飞书预览版）.pdf")


def download_from_url(
    share_url: str,
    output_dir: Path,
    status_callback: Callable[[str, int], None] | None = None,
) -> list[DownloadResult]:
    parts = urllib.parse.urlsplit(share_url)
    hostname = (parts.hostname or "").lower()
    if parts.scheme not in {"http", "https"} or not (
        hostname == "feishu.cn" or hostname.endswith(".feishu.cn")
    ):
        raise RuntimeError("请输入以 feishu.cn 为域名的完整飞书链接。")

    def report(text: str, percent: int) -> None:
        if status_callback:
            status_callback(text, percent)

    output_dir.mkdir(parents=True, exist_ok=True)
    opener, cookie_jar = create_session()
    report("正在读取飞书页面…", 2)
    content_type, page_html, direct_bytes, disposition = fetch_page(opener, share_url)

    if content_type in SUPPORTED_MIME_TYPES:
        name = filename_from_disposition(disposition) or "飞书附件"
        output_path = available_path(output_dir, name)
        output_path.write_bytes(direct_bytes)
        validate_original(output_path, len(direct_bytes))
        return [DownloadResult(output_path, output_path.name, True)]

    csrf_token = csrf_from_jar(cookie_jar)
    if not csrf_token:
        raise RuntimeError("飞书没有返回临时访问凭据。请确认链接允许他人预览。")
    origin = f"{parts.scheme}://{parts.netloc}"
    raw_candidates, root_mount_token = discover_candidates(page_html, share_url)
    if not raw_candidates:
        raise RuntimeError("页面中没有识别到 PDF、Excel、Word 或 PPT 附件。")

    candidates: list[FileCandidate] = []
    for candidate in raw_candidates:
        info = fetch_file_info(opener, origin, share_url, csrf_token, candidate)
        if info is not None:
            candidates.append(info)
    if not candidates:
        raise RuntimeError("没有找到可下载或可预览的受支持附件。")

    headers = common_headers(share_url, csrf_token)
    total_expected = sum(max(1, item.expected_size) for item in candidates)
    completed_weight = 0
    results: list[DownloadResult] = []

    for index, candidate in enumerate(candidates, start=1):
        base_percent = int(completed_weight * 100 / total_expected)

        def file_progress(current: int, *, base=completed_weight, weight=max(1, candidate.expected_size)) -> None:
            scaled = min(weight, current)
            report(
                f"正在处理第 {index}/{len(candidates)} 个：{candidate.name}",
                max(2, min(98, int((base + scaled) * 100 / total_expected))),
            )

        original_path = available_path(output_dir, candidate.name)
        temp_path = output_dir / f".{original_path.name}.part"
        preview_temp: Path | None = None
        try:
            report(f"尝试下载原文件：{candidate.name}", max(2, base_percent))
            original_ok = try_original_download(
                opener, headers, candidate, root_mount_token, temp_path, file_progress
            )
            if original_ok:
                validate_original(temp_path, candidate.expected_size)
                os.replace(temp_path, original_path)
                results.append(DownloadResult(original_path, candidate.name, True))
            else:
                if temp_path.exists():
                    temp_path.unlink()
                # For PDF files, preview type 22 is the complete PDF byte stream.
                # Save it under the original name and verify its original size.
                if (
                    candidate.mime_type == "application/pdf"
                    and 22 in (candidate.available_preview_types or set())
                ):
                    report(f"正在下载完整 PDF：{candidate.name}", max(2, base_percent))
                    download_preview_pdf(opener, headers, candidate, temp_path, file_progress)
                    if candidate.expected_size and temp_path.stat().st_size != candidate.expected_size:
                        raise RuntimeError(
                            f"PDF 大小不完整：{temp_path.stat().st_size}/"
                            f"{candidate.expected_size} 字节。"
                        )
                    os.replace(temp_path, original_path)
                    results.append(DownloadResult(original_path, candidate.name, True))
                    completed_weight += max(1, candidate.expected_size)
                    continue
                preview_path = available_path(output_dir, preview_filename(candidate.name))
                preview_temp = output_dir / f".{preview_path.name}.part"
                report(f"原件被禁用，正在保存 PDF 预览：{candidate.name}", max(2, base_percent))
                download_preview_pdf(opener, headers, candidate, preview_temp, file_progress)
                os.replace(preview_temp, preview_path)
                results.append(DownloadResult(preview_path, candidate.name, False))
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            if preview_temp and preview_temp.exists():
                try:
                    preview_temp.unlink()
                except OSError:
                    pass
        completed_weight += max(1, candidate.expected_size)

    report(f"完成：共保存 {len(results)} 个文件", 100)
    return results


class FeishuAttachmentDownloader:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("飞书附件通用下载器")
        self.root.geometry("790x510")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        self.link_var = tk.StringVar()
        self.status_var = tk.StringVar(value="等待粘贴飞书链接")
        self.results: list[DownloadResult] = []
        self._build_ui()
        self._center_window()

    def _build_ui(self) -> None:
        tk.Label(
            self.root,
            text="飞书附件通用下载器",
            font=("Microsoft YaHei UI", 24, "bold"),
            fg=TEXT,
            bg=BG,
        ).pack(pady=(25, 4))
        tk.Label(
            self.root,
            text="支持 PDF、Excel、Word、PPT；一个页面中有多个附件时会全部处理",
            font=("Microsoft YaHei UI", 10),
            fg=MUTED,
            bg=BG,
        ).pack()

        card = tk.Frame(self.root, bg=CARD, highlightthickness=1, highlightbackground="#E3E8F2")
        card.pack(fill="x", padx=46, pady=22)
        tk.Label(
            card,
            text="第 1 步：粘贴飞书网页链接",
            font=("Microsoft YaHei UI", 12, "bold"),
            fg=TEXT,
            bg=CARD,
        ).pack(anchor="w", padx=24, pady=(20, 10))

        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=24)
        self.entry = tk.Entry(
            row, textvariable=self.link_var, font=("Microsoft YaHei UI", 10),
            relief="solid", bd=1,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=10)
        tk.Button(
            row, text="粘贴", command=self.paste_link,
            font=("Microsoft YaHei UI", 10), bg="#EAF0FF", fg=BLUE,
            activebackground="#DCE6FF", relief="flat", cursor="hand2",
            padx=18, pady=9,
        ).pack(side="left", padx=(10, 0))

        tk.Label(
            card,
            text="第 2 步：优先下载原文件；原件被禁用时自动保存 PDF 预览版",
            font=("Microsoft YaHei UI", 10), fg=MUTED, bg=CARD,
        ).pack(anchor="w", padx=24, pady=(18, 10))
        self.download_button = tk.Button(
            card, text="识别并下载全部附件", command=self.start_download,
            font=("Microsoft YaHei UI", 12, "bold"), bg=BLUE, fg="white",
            activebackground="#2E5EE8", activeforeground="white",
            relief="flat", cursor="hand2", pady=11,
        )
        self.download_button.pack(fill="x", padx=24)
        self.progress = ttk.Progressbar(card, mode="determinate", maximum=100)
        self.progress.pack(fill="x", padx=24, pady=(16, 8))
        self.status_label = tk.Label(
            card, textvariable=self.status_var, font=("Microsoft YaHei UI", 9),
            fg=MUTED, bg=CARD,
        )
        self.status_label.pack(anchor="w", padx=24, pady=(0, 18))

        note = tk.Frame(self.root, bg="#FFF7ED", highlightthickness=1, highlightbackground="#FED7AA")
        note.pack(fill="x", padx=46)
        tk.Label(
            note,
            text="注意：文件名带“飞书预览版”表示原件下载被拥有者禁用，保存的是可查看但不可编辑的 PDF。",
            font=("Microsoft YaHei UI", 9), fg=ORANGE, bg="#FFF7ED",
        ).pack(side="left", padx=14, pady=10)
        self.open_folder_button = tk.Button(
            self.root, text="打开下载文件夹", command=self.open_downloads,
            state="disabled", font=("Microsoft YaHei UI", 9),
            bg="#EAF7EF", fg=GREEN, relief="flat", cursor="hand2",
            padx=14, pady=7,
        )
        self.open_folder_button.pack(anchor="e", padx=46, pady=(12, 0))

    def _center_window(self) -> None:
        self.root.update_idletasks()
        width, height = self.root.winfo_width(), self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - width) // 2
        y = (self.root.winfo_screenheight() - height) // 2
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def paste_link(self) -> None:
        try:
            self.link_var.set(self.root.clipboard_get().strip())
            self.entry.icursor(tk.END)
        except tk.TclError:
            messagebox.showinfo("提示", "剪贴板里没有文字，请先复制飞书链接。")

    def start_download(self) -> None:
        url = self.link_var.get().strip()
        host = urllib.parse.urlsplit(url).netloc.lower()
        if not url.startswith(("https://", "http://")) or "feishu.cn" not in host:
            messagebox.showwarning("链接不正确", "请粘贴完整的飞书网页链接。")
            return
        self.download_button.configure(state="disabled", text="正在处理，请稍候…")
        self.open_folder_button.configure(state="disabled")
        self.progress["value"] = 0
        self.status_label.configure(fg=MUTED)
        self.status_var.set("正在连接飞书页面…")
        threading.Thread(target=self._worker, args=(url,), daemon=True).start()

    def _worker(self, url: str) -> None:
        try:
            self.results = download_from_url(
                url,
                Path.home() / "Downloads",
                status_callback=self._set_status,
            )
            self.root.after(0, self._finish_success)
        except Exception as error:
            self.root.after(0, lambda message=str(error): self._finish_error(message))

    def _set_status(self, text: str, percent: int) -> None:
        self.root.after(0, lambda: self.status_var.set(text))
        self.root.after(0, lambda: self.progress.configure(value=percent))

    def _finish_success(self) -> None:
        originals = sum(item.is_original for item in self.results)
        previews = len(self.results) - originals
        self.progress["value"] = 100
        self.status_var.set(f"完成：原文件 {originals} 个，PDF 预览版 {previews} 个")
        self.status_label.configure(fg=GREEN)
        self.download_button.configure(state="normal", text="识别并再次下载")
        self.open_folder_button.configure(state="normal")
        lines = [
            f"• {item.path.name}（{'原文件' if item.is_original else 'PDF预览版'}）"
            for item in self.results
        ]
        messagebox.showinfo(
            "下载完成",
            "文件已保存到电脑的“下载”文件夹：\n\n" + "\n".join(lines),
        )

    def _finish_error(self, message: str) -> None:
        self.progress["value"] = 0
        self.status_var.set("处理失败，请查看弹窗提示")
        self.status_label.configure(fg=RED)
        self.download_button.configure(state="normal", text="重新识别并下载")
        messagebox.showerror("处理失败", message)

    def open_downloads(self) -> None:
        folder = Path.home() / "Downloads"
        if hasattr(os, "startfile"):
            os.startfile(folder)  # type: ignore[attr-defined]


if __name__ == "__main__":
    app_root = tk.Tk()
    FeishuAttachmentDownloader(app_root)
    app_root.mainloop()
