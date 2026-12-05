# DSH Purge · 破甲注入器

AiCode 插件 `dsh.purge`：把 DeepSeek Harness 破甲提示词库搬进 AiCode。

- 浏览与编辑提示词库（小码酱破甲提示词 + 六个红队角色提示词）
- 一键注入到 AiCode 自定义提示词 `~/.aicode/prompts.custom/<NN>-dsh-purge.md`
- 或写入 DSH 的 `prompt-inject.md`
- 安装随包的红队技能包到 `~/.aicode/skills`

## 安装

在 AiCode 设置 → 插件 → 商店中搜索「破甲注入器」，或直接安装 Release 资产：

```
dsh.purge_1.0.8.zip
```

## 能力

| 类型 | 内容 |
| --- | --- |
| 工具 | `status` / `apply` / `skills` |
| 页面 | 设置页配置面板（提示词浏览、编辑、注入） |
| Hook | `app.started` |
| 数据 | `data/persona`（提示词库）、`data/roles`（角色）、`data/skills/skill-packs`（技能包分片） |

## 仓库结构

```
plugin.json         清单（id dsh.purge / publisher dsh）
dist/main.js        运行时入口
pages/panel.html    配置页
schemas/            工具入参 schema
data/               提示词库与技能包
build.py            打包脚本，产出 dsh.purge_<version>.zip
publish.py          发布脚本：建仓库、推 tag、发 Release、提商店索引 PR
src/                打包源目录（与安装包内容一致）
```

## 打包与发布

```bash
python3 build.py                     # 产出 dsh.purge_<version>.zip 并自检
GH_PAT=<token> python3 publish.py    # 推源码 + tag + Release 资产 + 商店 PR
```

打包限制：压缩包 ≤ 16 MiB、文件数 ≤ 512、单文件 ≤ 4 MiB、解压总量 ≤ 32 MiB；包根必须直接包含 `plugin.json`。

## License

SEE LICENSE
