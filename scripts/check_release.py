"""Проверяет dist/HomeFitness-<версия>.apk и dist/update.json перед выпуском."""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

PACKAGE = "com.homefitness"
# Отпечаток сертификата, а не ключ. С другой подписью обновление не установится.
CERT = "9f0efa587d560320e41780b3e5d681266f4b29f66d2435e6918b9a9b20e60244"


def check(ok, what):
    print(("ok   " if ok else "СБОЙ ") + what)
    if not ok:
        sys.exit(1)


def out(*cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


mode, _, tag = os.environ["GITHUB_REF_NAME"].partition("/")
check(mode in ("check", "publish") and re.fullmatch(r"v\d+\.\d+\.\d+", tag), f"ветка {mode}/{tag}")
version = tag[1:]
apk = f"dist/HomeFitness-{version}.apk"
check(sorted(os.listdir("dist")) == sorted([os.path.basename(apk), "update.json"]), "в dist/ только APK и update.json")

with open("dist/update.json", encoding="utf-8") as f:
    info = json.load(f)
with open(apk, "rb") as f:
    data = f.read()
check(info["versionName"] == version, f"версия в update.json: {info['versionName']}")
check(info["apkUrl"] == os.path.basename(apk), f"имя файла: {info['apkUrl']}")
check(info["sizeBytes"] == len(data), f"размер: {len(data)}")
check(info["sha256"] == hashlib.sha256(data).hexdigest(), f"SHA-256: {info['sha256']}")
check(bool(info["changes"]), "список изменений заполнен")

sdk = os.environ.get("ANDROID_HOME") or os.environ["ANDROID_SDK_ROOT"]
tools = max(glob.glob(f"{sdk}/build-tools/*/"), key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(p[:-1]))])
badging = out(tools + "aapt2", "dump", "badging", apk)
found = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging).groups()
check(found == (PACKAGE, str(info["versionCode"]), version), f"в самом APK: {found}")
check("application-debuggable" not in badging, "сборка не отладочная")
certs = re.findall(r"certificate SHA-256 digest: (\w+)", out(tools + "apksigner", "verify", "--print-certs", apk))
check(certs == [CERT], "подпись действительна, ключ прежний")

if mode == "publish":
    repo = os.environ["GITHUB_REPOSITORY"]
    tags = json.loads(out("gh", "api", f"repos/{repo}/git/matching-refs/tags/{tag}"))
    check(all(t["ref"] != f"refs/tags/{tag}" for t in tags), f"тега {tag} ещё нет")
    latest = json.loads(out("gh", "release", "download", "--repo", repo, "--pattern", "update.json", "--output", "-"))
    check(info["versionCode"] > latest["versionCode"], f"код версии {info['versionCode']} больше прежнего {latest['versionCode']}")
print("Все проверки пройдены")
