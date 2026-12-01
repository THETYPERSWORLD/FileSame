"""把 FileSame 推到 GitHub。

本机 git 的 TLS 后端是 schannel，直连 GitHub 会报 SEC_E_NO_CREDENTIALS；
凭据助手 wincred 经 sh 启动也会失败。这里改成：读 Windows 凭据里的 token，
用 http.extraheader 传 Basic 认证，并强制 git 用 openssl 后端。
token 只在内存里过一遍，不落盘、不打印。

用法：python tools/push.py
"""
import base64
import os
import subprocess
import sys

GIT = r"C:\Program Files\Git\cmd\git.exe"
HELPER = r"C:\Program Files\Git\ucrt64\libexec\git-core\git-credential-wincred.exe"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def token() -> str:
    out = subprocess.run(
        [HELPER, "get"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
    )
    for line in out.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("没有可用的 GitHub 凭据：先用 git push 登录一次")


def main() -> int:
    user = "THETYPERSWORLD"
    pw = token()
    header = "Authorization: Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()
    env = dict(
        os.environ,
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_COUNT="2",
        GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
        GIT_CONFIG_VALUE_0=header,
        GIT_CONFIG_KEY_1="credential.helper",
        GIT_CONFIG_VALUE_1="",
    )
    return subprocess.run(
        [GIT, "-C", ROOT, "-c", "http.sslBackend=openssl", "push", "origin", "main"],
        env=env,
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
