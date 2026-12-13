"""Build an offline Windows x64 desktop ZIP from the public manifest and test its extracted EXE."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
import zipfile

from build_release import ROOT, source_files

NAME = "Codex Triad"
EXAMPLE = "cli-runtime-20261023.json"


def version_resource(version):
    from packaging.version import Version
    from PyInstaller.utils.win32 import versioninfo as vi

    v = Version(version)
    numbers = (v.major, v.minor, v.micro, v.pre[1] if v.pre else 0)
    strings = {"ProductName": NAME, "FileDescription": NAME + " desktop workbench",
               "FileVersion": version, "ProductVersion": version, "OriginalFilename": NAME + ".exe",
               "CompanyName": "Codex Triad contributors"}
    table = vi.StringTable("040904B0", [vi.StringStruct(k, value) for k, value in strings.items()])
    return str(vi.VSVersionInfo(ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers, flags=2 if v.pre else 0),
                                kids=[vi.StringFileInfo([table]), vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])]))


def smoke_test(executable, work):
    # Test under a different, non-ASCII path with no checkout, installed Python or Codex on PATH.
    project = work / "示例 项目"
    home = work / "profile"
    project.mkdir()
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "CODEX_", "TCL_", "TK_"))}
    env.update(PATH=str(Path(os.environ["SystemRoot"]) / "System32"), USERPROFILE=str(home),
               CODEX_HOME=str(home / ".codex"))
    subprocess.run([str(executable), "--self-test"], cwd=project, env=env, check=True, timeout=60)
    if any(project.iterdir()) or (home / ".codex-triad").exists():
        raise RuntimeError("Desktop self-test changed user or project data")


def main():
    if sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Build with a Windows x64 Python interpreter with Tcl/Tk and PyInstaller.")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    archive_name = f"codex-triad-{version}-windows-x64.zip"
    with tempfile.TemporaryDirectory(prefix="triad-desktop-") as tmp:
        work = Path(tmp)
        for path in source_files():
            relative = path.relative_to(ROOT)
            if relative.parts[0] == "src" or relative.as_posix() in (
                    "scripts/triad_gui.pyw", "tools/triad.ico", f"evaluation/{EXAMPLE}", "LICENSE"):
                target = work / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        (work / "version.txt").write_text(version_resource(version), encoding="utf-8")
        cmd = [sys.executable, "-I", "-m", "PyInstaller", "--name", NAME, "--windowed", "--onedir",
               "--noupx", "--log-level", "WARN", "--paths", "src", "--icon", "tools/triad.ico",
               "--version-file", "version.txt", "--add-data", "src/codex_triad/assets:codex_triad/assets",
               "--add-data", f"evaluation/{EXAMPLE}:codex_triad/assets", "scripts/triad_gui.pyw"]
        subprocess.run(cmd, cwd=work, check=True)
        app = work / "dist" / NAME
        licenses = app / "licenses"
        licenses.mkdir()
        shutil.copyfile(work / "LICENSE", licenses / "Codex-Triad.txt")
        shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
        for path in (Path(sys.base_prefix) / "tcl").glob("*/license.terms"):
            shutil.copyfile(path, licenses / (path.parent.name + ".txt"))
        (app / "README.txt").write_text(
            f"Codex Triad {version}  |  Windows x64\n\n"
            "请先完整解压，保留 _internal 目录。双击 Codex Triad.exe，选择项目目录。\n"
            "也可以把项目文件夹拖到程序图标上。按 F1 查看快捷键。\n"
            "编辑任务、预览和复制指令无需 Python 或 Codex CLI。启动新会话需要单独安装并登录 Codex CLI。\n"
            "草稿和模板只在明确保存时写入用户目录下的 .codex-triad 文件夹。\n\n"
            "Extract the entire folder. Keep _internal next to Codex Triad.exe. Open the EXE and choose a project,\n"
            "or drop a project folder on the EXE. Press F1 for shortcuts. The interface is in Chinese.\n"
            "Preparing prompts works offline. Launching sessions requires a separately installed, authenticated Codex CLI.\n",
            encoding="utf-8-sig")
        archive = work / archive_name
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(app.rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(app.parent).as_posix())
        with zipfile.ZipFile(archive) as bundle:
            extracted = work / "解压 测试"
            bundle.extractall(extracted)
        smoke_test(extracted / NAME / (NAME + ".exe"), work)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        shutil.copyfile(archive, output / archive_name)
        (output / (archive_name + ".sha256")).write_text(f"{digest}  {archive_name}\n", encoding="ascii")
        print(f"Portable desktop ZIP verified: {archive_name}  SHA256 {digest}")


if __name__ == "__main__":
    main()
