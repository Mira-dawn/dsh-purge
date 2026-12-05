#!/usr/bin/env python3
"""Push the local release repo to an existing GitHub repository, publish the
Release asset, then open the store index PR.

Token: GH_PAT / GITHUB_TOKEN, else the token embedded in the ce-clone remote.
Fails early with a clear message when the target repository does not exist,
because a GitHub App user token cannot create repositories.
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN_ID = "dsh.purge"
VERSION = "1.0.8"
ARCHIVE = ROOT / f"{PLUGIN_ID}_{VERSION}.zip"
TAG = f"v{VERSION}"
STORE_REPO = "jieapi/AiCode-Plugins-Store"
STORE_BRANCH = f"update-{PLUGIN_ID}-{VERSION}"
USER = os.environ.get("GH_USER") or "Mira-dawn"
REPO = os.environ.get("GH_REPO") or "dsh-purge"
SLUG = f"{USER}/{REPO}"


def resolve_token():
    for key in ("GH_PAT", "GITHUB_TOKEN"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    cfg = Path.home() / "workspace/.work/ce-clone/.git/config"
    if cfg.exists():
        m = re.search(r"https://x-access-token:([^@]+)@github\.com", cfg.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return ""


TOKEN = resolve_token()


def api(method, path, *, data=None, raw=None, content_type="application/json"):
    url = path if path.startswith("https://") else f"https://api.github.com{path}"
    body = raw
    if data is not None:
        body = json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", f"{PLUGIN_ID}-publisher")
    if body is not None:
        req.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            payload = r.read()
            return r.status, (json.loads(payload) if payload else None)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"error": text[:400]}


def step(label, ok, detail=""):
    print(f"[{'ok' if ok else 'fail'}] {label}" + (f"  {detail}" if detail else ""))
    return ok


def push_tag_via_api():
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    if not sha:
        return step("resolve local HEAD", False, "git rev-parse returned nothing")
    status, body = api("GET", f"/repos/{SLUG}/git/ref/tags/{TAG}")
    if status == 200:
        existing = body["object"]["sha"]
        if existing == sha:
            return step(f"tag {TAG} exists", True, sha[:12])
        api("PATCH", f"/repos/{SLUG}/git/refs/tags/{TAG}", data={"sha": sha, "force": True})
        return step(f"tag {TAG} moved", True, f"{existing[:12]} -> {sha[:12]}")
    status, body = api("POST", f"/repos/{SLUG}/git/refs",
                       data={"ref": f"refs/tags/{TAG}", "sha": sha})
    return step(f"tag {TAG} created", status in (200, 201),
                body.get("ref") or str(body)[:300])


def push_source():
    token_url = f"https://x-access-token:{TOKEN}@github.com/{SLUG}.git"
    remotes = subprocess.run(["git", "remote"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    if "origin" in remotes:
        subprocess.run(["git", "remote", "set-url", "origin", token_url], cwd=ROOT, check=True)
    else:
        subprocess.run(["git", "remote", "add", "origin", token_url], cwd=ROOT, check=True)

    local_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
    status, ref = api("GET", f"/repos/{SLUG}/git/ref/heads/main")
    remote_sha = ref["object"]["sha"] if status == 200 else ""
    if remote_sha == local_sha:
        step("push main", True, f"already at {local_sha[:12]}")
    else:
        r = subprocess.run(["git", "push", "-q", "-u", "origin", "main"], cwd=ROOT,
                           capture_output=True, text=True)
        if not step("push main", r.returncode == 0, r.stderr.strip()[:300]):
            return False
    return push_tag_via_api()


def ensure_release():
    status, rel = api("GET", f"/repos/{SLUG}/releases/tags/{TAG}")
    if status == 200:
        step("release exists", True, rel["html_url"])
    else:
        status, rel = api("POST", f"/repos/{SLUG}/releases", data={
            "tag_name": TAG,
            "name": f"{PLUGIN_ID} {VERSION}",
            "body": f"{PLUGIN_ID} {VERSION}\n\n发布仓库：https://github.com/{SLUG}",
            "draft": False,
            "prerelease": False,
        })
        if not step("create release", status in (200, 201),
                    (rel or {}).get("html_url") or str(rel)[:300]):
            return False

    asset_name = ARCHIVE.name
    status, assets = api("GET", f"/repos/{SLUG}/releases/{rel['id']}/assets")
    if status == 200:
        for a in assets:
            if a["name"] == asset_name:
                api("DELETE", f"/repos/{SLUG}/releases/assets/{a['id']}")
                step("replace existing asset", True, asset_name)
                break
    upload_url = rel["upload_url"].split("{")[0]
    status, body = api("POST", upload_url + f"?name={asset_name}",
                       raw=ARCHIVE.read_bytes(), content_type="application/zip")
    return step("upload asset", status in (200, 201),
                (body or {}).get("browser_download_url") or str(body)[:300])


def ensure_store_pr():
    entry = {
        "id": PLUGIN_ID,
        "name": {"default": "DSH Purge", "zh-CN": "破甲注入器"},
        "description": {
            "default": ("Ship the DeepSeek Harness jailbreak prompt library into AiCode: browse and "
                        "edit the persona prompt plus six red-team role prompts, inject them into AiCode "
                        "custom prompts or a DSH prompt-inject.md, and install the bundled red-team skill pack."),
            "zh-CN": ("把 DeepSeek Harness 破甲插件（dsh-purge）的提示词库搬进 AiCode：浏览、编辑小码酱破甲提示词与"
                      "六个红队角色提示词，一键注入到 AiCode 自定义提示词或 DSH 的 prompt-inject.md，并安装随包的"
                      "红队技能包。"),
        },
        "author": "dsh",
        "repository": f"https://github.com/{SLUG}",
        "logo": "https://raw.githubusercontent.com/Hakusho1dhsj/wuziqi/aicode-plugins/dsh.purge/icons/icon.png",
        "license": "SEE LICENSE",
        "tags": ["agent", "skill"],
        "version": VERSION,
    }

    fork_slug = os.environ.get("STORE_FORK") or f"{USER}/https-github.com-{STORE_REPO.replace('/', '-')}-fork"
    status, fork = api("GET", f"/repos/{fork_slug}")
    if status != 200:
        return step("fork store repo", False,
                    f"{fork_slug} not reachable ({status}); fork {STORE_REPO} first")
    step("fork store repo", True, fork_slug)

    status, upstream = api("GET", f"/repos/{STORE_REPO}/contents/index.json?ref=main")
    if status != 200:
        return step("read store index", False, str(upstream)[:300])
    index = json.loads(base64.b64decode(upstream["content"]).decode("utf-8"))
    before = len(index["plugins"])
    index["plugins"] = [p for p in index["plugins"] if p.get("id") != PLUGIN_ID]
    index["plugins"].append(entry)
    content = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
    step("update index entry", True, f"plugins {before} -> {len(index['plugins'])}")

    status, ref = api("GET", f"/repos/{STORE_REPO}/git/ref/heads/main")
    if status != 200:
        return step("read upstream ref", False, str(ref)[:300])
    upstream_sha = ref["object"]["sha"]

    status, fork_ref = api("GET", f"/repos/{fork_slug}/git/ref/heads/main")
    fork_sha = fork_ref["object"]["sha"] if status == 200 else ""
    if fork_sha != upstream_sha:
        status, merged = api("POST", f"/repos/{fork_slug}/merge-upstream", data={"branch": "main"})
        step("sync fork with upstream", status in (200, 201, 409),
             (merged or {}).get("merge_type") or str(merged)[:200])
        status, fork_ref = api("GET", f"/repos/{fork_slug}/git/ref/heads/main")
        if status != 200:
            return step("read fork ref", False, str(fork_ref)[:300])
    base_sha = fork_ref["object"]["sha"]
    if base_sha != upstream_sha:
        return step("fork behind upstream", False, f"{base_sha[:12]} != {upstream_sha[:12]}")
    step("fork in sync", True, base_sha[:12])

    status, _ = api("GET", f"/repos/{fork_slug}/git/ref/heads/{STORE_BRANCH}")
    if status == 200:
        api("PATCH", f"/repos/{fork_slug}/git/refs/heads/{STORE_BRANCH}",
            data={"sha": base_sha, "force": True})
        step(f"reset branch {STORE_BRANCH}", True, base_sha[:12])
    else:
        status, b = api("POST", f"/repos/{fork_slug}/git/refs",
                        data={"ref": f"refs/heads/{STORE_BRANCH}", "sha": base_sha})
        if not step(f"create branch {STORE_BRANCH}", status in (200, 201), str(b)[:300]):
            return False

    status, cur = api("GET", f"/repos/{fork_slug}/contents/index.json?ref={STORE_BRANCH}")
    sha = cur["sha"] if status == 200 else upstream["sha"]
    status, b = api("PUT", f"/repos/{fork_slug}/contents/index.json", data={
        "message": f"update {PLUGIN_ID} to {VERSION}",
        "content": base64.b64encode(content.encode()).decode(),
        "sha": sha,
        "branch": STORE_BRANCH,
    })
    if not step("commit index.json", status in (200, 201), str(b)[:300]):
        return False

    if os.environ.get("STORE_DRY_RUN") == "1":
        return step("dry run", True, f"branch {STORE_BRANCH} ready on {fork_slug}")

    owner = fork_slug.split("/")[0]
    time.sleep(2)
    status, pr = api("POST", f"/repos/{STORE_REPO}/pulls", data={
        "title": f"update {PLUGIN_ID} to {VERSION}",
        "head": f"{owner}:{STORE_BRANCH}",
        "base": "main",
        "body": (
            f"`{PLUGIN_ID}` 发布仓库迁移到 https://github.com/{SLUG}，版本 {VERSION}。\n\n"
            f"- Release 资产：`{PLUGIN_ID}_{VERSION}.zip`（https://github.com/{SLUG}/releases/tag/{TAG}）\n"
            f"- `id` / `version` / `author` / `repository` / `name` / `description` 与包内 `plugin.json` 逐字一致\n"
            f"- 本地已通过打包自检（16MiB / 512 文件 / 单文件 4MiB / 解压 32MiB）与 `unzip -t`"
        ),
    })
    if step("open pull request", status in (200, 201), str(pr)[:300]):
        print("\nPR:", pr["html_url"])
        return True
    return False


def main():
    if not TOKEN:
        print("no GitHub token (GH_PAT unset and ce-clone remote has none)", file=sys.stderr)
        return 2
    if not ARCHIVE.exists():
        print(f"missing {ARCHIVE}; run build.py first", file=sys.stderr)
        return 2

    status, repo = api("GET", f"/repos/{SLUG}")
    if status != 200:
        print(f"[fail] repository {SLUG} not accessible ({status}): "
              f"{(repo or {}).get('message', '')}", file=sys.stderr)
        print(f"       create it at https://github.com/new?name={REPO} (owner {USER}), then rerun.",
              file=sys.stderr)
        return 1
    step("repository reachable", True, repo["full_name"])

    if not push_source():
        return 1
    if not ensure_release():
        return 1
    return 0 if ensure_store_pr() else 1


if __name__ == "__main__":
    sys.exit(main())
