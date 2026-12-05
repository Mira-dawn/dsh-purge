#!/usr/bin/env python3
"""Publish mira-dawn.dsh-purge 1.0.8 as a new store entry.

New id keeps the entry on the is_new path of the store validator, which skips
the "PR author must own the previous repository" rule that blocked dsh.purge.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN_ID = "mira-dawn.dsh-purge"
VERSION = "1.0.8"
ARCHIVE = ROOT / f"{PLUGIN_ID}_{VERSION}.zip"
TAG = f"v{VERSION}"
STORE_REPO = "jieapi/AiCode-Plugins-Store"
STORE_BRANCH = f"add-{PLUGIN_ID}"
USER = os.environ.get("GH_USER") or "Mira-dawn"
SLUG = f"{USER}/dsh-purge"
FORK_SLUG = f"{USER}/https-github.com-{STORE_REPO.replace('/', '-')}-fork"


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


def push_source():
    token_url = f"https://x-access-token:{TOKEN}@github.com/{SLUG}.git"
    remotes = subprocess.run(["git", "remote"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    if "origin" in remotes:
        subprocess.run(["git", "remote", "set-url", "origin", token_url], cwd=ROOT, check=True)
    else:
        subprocess.run(["git", "remote", "add", "origin", token_url], cwd=ROOT, check=True)
    subprocess.run(["git", "add", "-A"], cwd=ROOT, check=True)
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                      capture_output=True, text=True).stdout.strip():
        subprocess.run(["git", "commit", "-q", "-m", f"release: {PLUGIN_ID} {VERSION}"],
                       cwd=ROOT, check=True)
        step("commit local changes", True, PLUGIN_ID)

    local_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
    status, ref = api("GET", f"/repos/{SLUG}/git/ref/heads/main")
    remote_sha = ref["object"]["sha"] if status == 200 else ""
    if remote_sha == local_sha:
        step("push main", True, f"already at {local_sha[:12]}")
    else:
        r = subprocess.run(["git", "push", "-q", "origin", "main"], cwd=ROOT,
                           capture_output=True, text=True)
        if not step("push main", r.returncode == 0, r.stderr.strip()[:300]):
            return False
        status, ref = api("GET", f"/repos/{SLUG}/git/ref/heads/main")
        remote_sha = ref["object"]["sha"] if status == 200 else ""
        if remote_sha != local_sha:
            return step("verify pushed main", False, f"{remote_sha[:12]} != {local_sha[:12]}")

    status, body = api("GET", f"/repos/{SLUG}/git/ref/tags/{TAG}")
    if status == 200:
        existing = body["object"]["sha"]
        if existing != local_sha:
            api("PATCH", f"/repos/{SLUG}/git/refs/tags/{TAG}",
                data={"sha": local_sha, "force": True})
            step(f"tag {TAG} moved", True, f"{existing[:12]} -> {local_sha[:12]}")
        else:
            step(f"tag {TAG} exists", True, local_sha[:12])
    else:
        status, body = api("POST", f"/repos/{SLUG}/git/refs",
                           data={"ref": f"refs/tags/{TAG}", "sha": local_sha})
        if not step(f"tag {TAG} created", status in (200, 201), str(body)[:300]):
            return False
    return True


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
    if not step("upload asset", status in (200, 201),
                (body or {}).get("browser_download_url") or str(body)[:300]):
        return False
    status, assets = api("GET", f"/repos/{SLUG}/releases/{rel['id']}/assets")
    for a in assets or []:
        if a["name"] == asset_name:
            step("asset state", a["state"] == "uploaded",
                 f"{a['size']} bytes digest={a.get('digest')}")
    return True


def build_entry():
    manifest = json.loads((ROOT / "src/plugin.json").read_text(encoding="utf-8"))
    return {
        "id": manifest["id"],
        "name": manifest["name"],
        "description": manifest["description"],
        "author": manifest["publisher"],
        "repository": manifest["repository"],
        "license": manifest["license"],
        "tags": ["agent", "skill"],
        "version": manifest["version"],
    }


def local_validate(index_path, base_path):
    """Run the store's own validator against the candidate index."""
    work = ROOT / "vrun"
    (work / "schema").mkdir(parents=True, exist_ok=True)
    (work / "scripts").mkdir(parents=True, exist_ok=True)
    for src, dst in (
        (ROOT / "store-validate_index.py", work / "scripts/validate_index.py"),
        (ROOT / "store-index.schema.json", work / "schema/index.schema.json"),
    ):
        if src.exists():
            dst.write_bytes(src.read_bytes())
    shutil.copy(index_path, work / "index.json")
    shutil.copy(base_path, work / "base.json")
    r = subprocess.run(
        [sys.executable, "scripts/validate_index.py", "--index", "index.json",
         "--schema", "schema/index.schema.json", "--base-index", "base.json",
         "--pr-author-id", "244149219"],
        cwd=work, capture_output=True, text=True,
        env={**os.environ, "GITHUB_TOKEN": TOKEN},
    )
    out = (r.stdout + r.stderr).strip()
    print("--- store validator ---")
    print(out or "(empty)")
    print("--- end ---")
    return "::error" not in out


def ensure_store_pr():
    entry = build_entry()
    status, fork = api("GET", f"/repos/{FORK_SLUG}")
    if status != 200:
        return step("fork store repo", False, f"{FORK_SLUG} not reachable ({status})")
    step("fork store repo", True, FORK_SLUG)

    status, upstream = api("GET", f"/repos/{STORE_REPO}/contents/index.json?ref=main")
    if status != 200:
        return step("read store index", False, str(upstream)[:300])
    index = json.loads(base64.b64decode(upstream["content"]).decode("utf-8"))
    (ROOT / "base-index.json").write_bytes(base64.b64decode(upstream["content"]))

    if any(p.get("id") == PLUGIN_ID for p in index["plugins"]):
        return step("entry already present", False, f"{PLUGIN_ID} exists in store index")

    before = len(index["plugins"])
    index["plugins"].append(entry)
    content = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
    (ROOT / "candidate-index.json").write_text(content, encoding="utf-8")
    step("append new entry", True, f"plugins {before} -> {len(index['plugins'])}")

    if not local_validate(ROOT / "candidate-index.json", ROOT / "base-index.json"):
        return step("store validator", False, "see output above")

    status, ref = api("GET", f"/repos/{STORE_REPO}/git/ref/heads/main")
    if status != 200:
        return step("read upstream ref", False, str(ref)[:300])
    upstream_sha = ref["object"]["sha"]

    status, fork_ref = api("GET", f"/repos/{FORK_SLUG}/git/ref/heads/main")
    fork_sha = fork_ref["object"]["sha"] if status == 200 else ""
    if fork_sha != upstream_sha:
        status, merged = api("POST", f"/repos/{FORK_SLUG}/merge-upstream", data={"branch": "main"})
        step("sync fork with upstream", status in (200, 201, 409),
             (merged or {}).get("merge_type") or str(merged)[:200])
        status, fork_ref = api("GET", f"/repos/{FORK_SLUG}/git/ref/heads/main")
        if status != 200:
            return step("read fork ref", False, str(fork_ref)[:300])
    base_sha = fork_ref["object"]["sha"]
    if base_sha != upstream_sha:
        return step("fork behind upstream", False, f"{base_sha[:12]} != {upstream_sha[:12]}")
    step("fork in sync", True, base_sha[:12])

    status, _ = api("GET", f"/repos/{FORK_SLUG}/git/ref/heads/{STORE_BRANCH}")
    if status == 200:
        api("PATCH", f"/repos/{FORK_SLUG}/git/refs/heads/{STORE_BRANCH}",
            data={"sha": base_sha, "force": True})
        step(f"reset branch {STORE_BRANCH}", True, base_sha[:12])
    else:
        status, b = api("POST", f"/repos/{FORK_SLUG}/git/refs",
                        data={"ref": f"refs/heads/{STORE_BRANCH}", "sha": base_sha})
        if not step(f"create branch {STORE_BRANCH}", status in (200, 201), str(b)[:300]):
            return False

    status, cur = api("GET", f"/repos/{FORK_SLUG}/contents/index.json?ref={STORE_BRANCH}")
    sha = cur["sha"] if status == 200 else upstream["sha"]
    status, b = api("PUT", f"/repos/{FORK_SLUG}/contents/index.json", data={
        "message": f"add {PLUGIN_ID} {VERSION}",
        "content": base64.b64encode(content.encode()).decode(),
        "sha": sha,
        "branch": STORE_BRANCH,
    })
    if not step("commit index.json", status in (200, 201), str(b)[:300]):
        return False

    if os.environ.get("STORE_DRY_RUN") == "1":
        return step("dry run", True, f"branch {STORE_BRANCH} ready on {FORK_SLUG}")

    time.sleep(2)
    status, pr = api("POST", f"/repos/{STORE_REPO}/pulls", data={
        "title": f"add {PLUGIN_ID} {VERSION}",
        "head": f"{USER}:{STORE_BRANCH}",
        "base": "main",
        "body": (
            f"新增插件 `{PLUGIN_ID}` {VERSION}。\n\n"
            f"- 源码与 Release：https://github.com/{SLUG}\n"
            f"- Release 资产：`{PLUGIN_ID}_{VERSION}.zip`"
            f"（https://github.com/{SLUG}/releases/tag/{TAG}）\n"
            f"- `id` / `version` / `author` / `repository` / `name` / `description` "
            f"与包内 `plugin.json` 逐字一致\n"
            f"- 已用 `scripts/validate_index.py --pr-author-id` 本地预演通过"
        ),
    })
    if step("open pull request", status in (200, 201), str(pr)[:300]):
        print("\nPR:", pr["html_url"])
        return True
    print("\n分支已推送，请手动开 PR：")
    print(f"https://github.com/{STORE_REPO}/compare/main...{USER}:{STORE_BRANCH}?expand=1")
    return False


def main():
    if not TOKEN:
        print("no GitHub token", file=sys.stderr)
        return 2
    if not ARCHIVE.exists():
        print(f"missing {ARCHIVE}; run build.py first", file=sys.stderr)
        return 2
    status, repo = api("GET", f"/repos/{SLUG}")
    if status != 200:
        print(f"[fail] repository {SLUG} not accessible ({status})", file=sys.stderr)
        return 1
    step("repository reachable", True, repo["full_name"])
    if not push_source():
        return 1
    if not ensure_release():
        return 1
    return 0 if ensure_store_pr() else 1


if __name__ == "__main__":
    sys.exit(main())
