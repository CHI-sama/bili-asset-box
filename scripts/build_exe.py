#!/usr/bin/env python3
"""把 GUI + 内核 DLL 打包成 Windows 桌面程序（PyInstaller，onedir）。

产物：dist/BiliAssetBox/BiliAssetBox.exe（同目录还有 _internal，整个文件夹可拷贝分发）

用法:
    python scripts/build_exe.py            # 打包
    python scripts/build_exe.py --clean    # 先删 dist/ 再打包

说明:
    - 用 onedir 而不是 onefile：启动快，PySide6 解压一次即可，也方便看日志。
    - 只读资源（assets、bili_core.dll、CA 证书）打进 _internal，由 gui/paths.py 定位；
      可写的 settings.json / data / downloads / logs 放在 exe 旁边。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
DIST = ROOT / "dist"
WORK = ROOT / "build" / "pyi"
RUNTIME_ENTRIES = ("data", "downloads", "logs", "settings.json", ".cache")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _python_info(python: Path) -> dict:
    code = (
        "import json, sys, _ssl;"
        "print(json.dumps({'base_prefix': sys.base_prefix, 'prefix': sys.prefix, 'ssl_module': _ssl.__file__}))"
    )
    out = subprocess.check_output([str(python), "-c", code], text=True, encoding="utf-8")
    return json.loads(out.strip())


def _ssl_imports(python: Path, ssl_pyd: Path) -> list[str]:
    """读 _ssl.pyd 的导入表，返回它真正依赖的 OpenSSL DLL 名。"""
    code = (
        "import json, sys\n"
        "try:\n"
        "    import pefile\n"
        "    pe = pefile.PE(sys.argv[1], fast_load=True)\n"
        "    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])\n"
        "    names = [e.dll.decode('ascii', 'ignore') if isinstance(e.dll, bytes) else str(e.dll) "
        "for e in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', [])]\n"
        "    print(json.dumps(names))\n"
        "except Exception:\n"
        "    print('[]')\n"
    )
    out = subprocess.check_output([str(python), "-c", code, str(ssl_pyd)], text=True, encoding="utf-8")
    return json.loads(out.strip() or "[]")


def _find_file_ci(directory: Path, name: str) -> Path | None:
    target = name.lower()
    try:
        for entry in directory.iterdir():
            if entry.is_file() and entry.name.lower() == target:
                return entry
    except OSError:
        return None
    return None


def _find_ssl_dlls(python: Path) -> list[Path]:
    """找出目标 Python 的 _ssl.pyd 对应的 OpenSSL DLL，避免硬编码 -x64 命名。"""
    info = _python_info(python)
    ssl_pyd = Path(info["ssl_module"])
    search_dirs: list[Path] = []
    for raw in (
        Path(info["base_prefix"]) / "DLLs",
        Path(info["base_prefix"]),
        Path(info["prefix"]) / "DLLs",
        Path(info["prefix"]),
    ):
        if raw.is_dir() and raw not in search_dirs:
            search_dirs.append(raw)

    wanted: list[str] = []
    for name in _ssl_imports(python, ssl_pyd):
        low = name.lower()
        if low.startswith(("libssl", "libcrypto")) and name.lower() not in {w.lower() for w in wanted}:
            wanted.append(name)

    if wanted:
        found: list[Path] = []
        for name in wanted:
            for directory in search_dirs:
                candidate = _find_file_ci(directory, name)
                if candidate is not None:
                    found.append(candidate)
                    break
            else:
                dirs_text = ", ".join(str(d) for d in search_dirs)
                raise SystemExit(
                    f"[exe] 目标 Python 的 _ssl.pyd 依赖 {name}，但在 Python 目录里找不到；已搜索：{dirs_text}"
                )
        return found

    for directory in search_dirs:
        ssls = sorted(p for p in directory.glob("libssl*.dll") if p.is_file())
        cryptos = sorted(p for p in directory.glob("libcrypto*.dll") if p.is_file())
        if len(ssls) == 1 and len(cryptos) == 1:
            return [ssls[0], cryptos[0]]
        for ssl_dll in ssls:
            suffix = ssl_dll.name[len("libssl"):]
            for crypto_dll in cryptos:
                if crypto_dll.name[len("libcrypto"):] == suffix:
                    return [ssl_dll, crypto_dll]
    raise SystemExit(
        "[exe] 没找到目标 Python 的 OpenSSL DLL（libssl/libcrypto）；"
        "请确认用的是带 ssl 模块的 Windows Python。"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true", help="先清掉 dist 和中间目录")
    args = ap.parse_args()

    python = VENV_PY if VENV_PY.exists() else Path(sys.executable)
    dll = ROOT / "build" / "bin" / "bili_core.dll"
    if not dll.exists():
        raise SystemExit(f"找不到内核 DLL：{dll}\n先运行 python scripts/build_core.py")

    base_prefix = subprocess.check_output(
        [str(python), "-c", "import sys; print(sys.base_prefix)"],
        text=True,
        encoding="utf-8",
    ).strip()
    dlls_dir = Path(base_prefix) / "DLLs"
    ssl_dlls = _find_ssl_dlls(python)
    print("[exe] OpenSSL DLL: " + ", ".join(p.name for p in ssl_dlls), flush=True)

    ca_files = [
        p
        for p in (ROOT / "third_party" / "ca-bundle.crt", ROOT / "third_party" / "cacert.pem")
        if p.is_file()
    ]
    if not ca_files:
        raise SystemExit("[exe] 找不到 CA 证书，先运行 python scripts/fetch_deps.py")

    app_dist = DIST / "BiliAssetBox"
    backup_dir = WORK / "_preserve_runtime"
    preserved: list[str] = []

    if args.clean:
        for d in (DIST, WORK):
            if d.exists():
                shutil.rmtree(d)
    elif app_dist.exists():
        backup_dir.mkdir(parents=True, exist_ok=True)
        for entry in RUNTIME_ENTRIES:
            src = app_dist / entry
            if src.exists():
                dst = backup_dir / entry
                if dst.exists():
                    if dst.is_dir():
                        shutil.rmtree(dst)
                    else:
                        dst.unlink()
                shutil.move(str(src), str(dst))
                preserved.append(entry)

    cmd = [
        str(python), "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--windowed",                      # 不带控制台窗口
        "--name", "BiliAssetBox",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--distpath", str(DIST),
        "--workpath", str(WORK),
        "--specpath", str(WORK),
        "--paths", str(ROOT),
        "--add-data", f"{ROOT / 'assets'};assets",
        "--add-data", f"{dll};build/bin",
    ]
    for ca_file in ca_files:
        cmd.extend(["--add-data", f"{ca_file};third_party"])
    for ssl_dll in ssl_dlls:
        cmd.extend(["--add-binary", f"{ssl_dll};."])
    cmd.append(str(ROOT / "run.py"))

    env = os.environ.copy()
    if dlls_dir.is_dir():
        env["PATH"] = f"{dlls_dir};{env.get('PATH', '')}"

    print("[exe] " + " ".join(cmd), flush=True)
    try:
        rc = subprocess.call(cmd, cwd=str(ROOT), env=env)
    finally:
        if preserved:
            app_dist.mkdir(parents=True, exist_ok=True)
            for entry in preserved:
                src = backup_dir / entry
                dst = app_dist / entry
                if src.exists():
                    if dst.exists():
                        if dst.is_dir():
                            shutil.rmtree(dst)
                        else:
                            dst.unlink()
                    shutil.move(str(src), str(dst))
            try:
                if backup_dir.exists() and not any(backup_dir.iterdir()):
                    backup_dir.rmdir()
            except OSError:
                pass

    if rc != 0:
        print(f"[exe] PyInstaller 失败，exit={rc}")
        return rc

    exe = app_dist / "BiliAssetBox.exe"
    if not exe.exists():
        print("[exe] 没找到产物：", exe)
        return 2

    internal_dir = app_dist / "_internal"
    for ssl_dll in ssl_dlls:
        bundled = internal_dir / ssl_dll.name
        if not bundled.is_file():
            print(f"[exe] 校验失败：缺少 {bundled}")
            return 3
        if _sha256(bundled) != _sha256(ssl_dll):
            print(f"[exe] 校验失败：{bundled} 与 {ssl_dll} 不一致（可能被系统 PATH 里的旧版 OpenSSL 覆盖）")
            return 3

    size = sum(p.stat().st_size for p in app_dist.rglob("*") if p.is_file())
    print(f"[exe] 完成：{exe}")
    print(f"[exe] 整个目录 {size / 1048576:.0f} MB，可整体拷贝给别人")
    return 0


if __name__ == "__main__":
    sys.exit(main())
