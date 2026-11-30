"""Assemble and validate the universal bundle from build/universal inputs."""
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from bundle_version import bundle_versions

scripts = Path(__file__).resolve().parent
root = scripts.parents[1]
build = root / "build/universal"
source = build / "python-pkg/Python_Framework.pkg/Payload/Versions/3.11"
name = "TI-Nspire Python Link"
targets = {"x86_64": "10.14", "arm64": "11.0"}
distribution = root / "dist"
distribution.mkdir(parents=True, exist_ok=True)


def run(*args):
    subprocess.run(args, check=True)


def output(*args):
    return subprocess.check_output(args, text=True)


def build_bundle(app):
    versions = bundle_versions()
    contents = app / "Contents"
    resources = contents / "Resources"
    frameworks = contents / "Frameworks"
    macos = contents / "MacOS"
    lib = resources / "runtime/lib"
    for folder in (frameworks, macos, lib):
        folder.mkdir(parents=True)

    shutil.copytree(root / "link", resources / "link", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(source / "Resources/Python.app/Contents/Resources/PythonApplet.icns", resources)
    for path in (root / "main.py", root / "LICENSE", scripts / "bootstrap.py"):
        shutil.copy2(path, resources)
    for path in ("libusb-1.0.27/COPYING", "ffmpeg-7.1.3/COPYING.LGPLv2.1",
                 "tkdnd-tkdnd-release-test-v2.9.4/license.terms"):
        shutil.copy2(build / path, resources / (Path(path).parts[0] + "-LICENSE"))

    for folder in ("python3.11", "tcl8.6", "tk8.6", "tcl8"):
        shutil.copytree(source / "lib" / folder, lib / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "test", "tests", "config-3.11-*",
                                                      "idlelib", "ensurepip", "turtledemo", "*.a"))
    shutil.copy2(source / "Python", frameworks)
    for dylib in (source / "lib").glob("*.dylib"):
        if not dylib.is_symlink():
            shutil.copy2(dylib, frameworks)

    for arch, target in targets.items():
        tag = "macosx_" + target.replace(".", "_") + "_" + arch
        packages = resources / "packages" / arch
        for package in ("copykitten", "pillow", "pyusb", "tkinterdnd2"):
            wheel, = (build / tag).glob(package + "-*.whl")
            with zipfile.ZipFile(wheel) as archive:
                # Both builds use version 2.9.4's Mac Tcl scripts.
                for member in archive.namelist():
                    if "/tkdnd/" not in member or "/osx-x64/" in member:
                        archive.extract(member, packages)
        if arch == "arm64":
            tkdnd = packages / "tkinterdnd2/tkdnd"
            (tkdnd / "osx-x64").rename(tkdnd / "osx-arm64")
            shutil.copy2(build / "libtkdnd2.9.4.dylib", tkdnd / "osx-arm64")
        run("clang", "-arch", arch, "-mmacosx-version-min=" + target, "-fobjc-arc",
            "-I" + str(source / "Headers"), scripts / "launcher.m", source / "Python",
            "-framework", "Foundation", "-o", build / ("launch-" + arch))

    for filename, path in ((name, "launch-{}"), ("ffmpeg", "ff-{}/ffmpeg"),
                           ("libusb-1.0.dylib", "usb-{}/libusb/.libs/libusb-1.0.0.dylib")):
        dest = macos if filename == name else frameworks
        run("lipo", "-create", *(build / path.format(arch) for arch in targets),
            "-output", dest / filename)

    binaries = [macos / name, frameworks / "Python", frameworks / "ffmpeg",
                *contents.rglob("*.so"), *contents.rglob("*.dylib")]
    for binary in binaries:
        # Use the bundled copy for every python.org framework reference.
        changes = []
        for dep in sorted(set(re.findall(r"^\s+(.+?) \(compatibility version", output("otool", "-L", binary), re.M))):
            if dep.startswith("/Library/Frameworks/Python.framework/"):
                dest = frameworks / Path(dep).name
                if not dest.exists():
                    raise ValueError(f"{binary} needs {dest}")
                changes += ["-change", dep, "@loader_path/" + os.path.relpath(dest, binary.parent)]
        if binary.parent == frameworks and binary.name != "ffmpeg":
            changes += ["-id", "@loader_path/" + binary.name]
        if changes:
            run("install_name_tool", *changes, binary)

        archs = output("lipo", "-archs", binary).split()
        expected = {next(a for a in targets if a in binary.parts)} if "packages" in binary.parts else set(targets)
        if not expected.issubset(archs):
            raise ValueError(f"Missing slice in {binary}: {archs}")
        for arch in expected:
            info = output("vtool", "-arch", arch, "-show-build", binary)
            minimum = re.search(r"^\s*(?:minos|version) ([\d.]+)", info, re.M)
            if not minimum or tuple(map(int, minimum[1].split(".")))[:2] > tuple(map(int, targets[arch].split("."))):
                raise ValueError(f"{binary} ({arch}) exceeds {targets[arch]}: {info}")
        if binary.parent != macos:
            run("codesign", "--force", "--sign", "-", binary)

    info = dict(CFBundleExecutable=name, CFBundleName=name, CFBundlePackageType="APPL",
                CFBundleIdentifier="io.github.depaolaluigi123.ti-nspire-python-link",
                **versions, CFBundleIconFile="PythonApplet.icns", LSMinimumSystemVersion="10.14",
                LSMinimumSystemVersionByArchitecture=targets, NSHighResolutionCapable=True,
                NSMicrophoneUsageDescription="Include microphone audio in calculator screen recordings.")
    with (contents / "Info.plist").open("wb") as stream:
        plistlib.dump(info, stream)
    run("codesign", "--force", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)


with tempfile.TemporaryDirectory(dir=distribution) as staging:
    app = Path(staging) / (name + ".app")
    build_bundle(app)
    dest = distribution / app.name
    if dest.exists():
        dest.rename(Path(staging) / "previous.app")
    app.rename(dest)
    print(dest)
