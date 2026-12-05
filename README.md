# DSH Purge · 破甲注入器

AiCode 插件 `mira-dawn.dsh-purge`：把 DeepSeek Harness 破甲提示词库搬进 AiCode。

- 浏览与编辑提示词库（小码酱破甲提示词 + 六个红队角色提示词）
- 一键注入到 AiCode 自定义提示词 `~/.aicode/prompts.custom/<NN>-dsh-purge.md`
- 或写入 DSH 的 `prompt-inject.md`
- 安装随包的红队技能包到 `~/.aicode/skills`

## 安装

在 AiCode 设置 → 插件 → 商店中搜索「破甲注入器」，或直接安装 Release 资产：

```
mira-dawn.dsh-purge_1.0.8.zip
```

也可以侧载：设置 → 插件 → 从文件安装，选上面那个 zip。

## 能力

| 类型 | 内容 |
| --- | --- |
| 工具 | `status` / `apply` / `skills` |
| 页面 | 设置页配置面板（提示词浏览、编辑、注入） |
| Hook | `app.started` |
| 数据 | `data/persona`（提示词库）、`data/roles`（角色）、`data/skills/skill-packs`（技能包分片） |

## 仓库结构

```
src/plugin.json       清单（id mira-dawn.dsh-purge / publisher mira-dawn）
src/dist/main.js      运行时入口
src/pages/panel.html  配置页
src/schemas/          工具入参 schema
src/data/             提示词库与技能包
build.py              打包脚本，产出 <id>_<version>.zip 并自检
publish_new_id.py     发布脚本：推源码 + tag + Release 资产 + 商店索引分支
validate_index.py     本地校验商店索引条目
```

## 打包与发布

```bash
python3 build.py                          # 产出 mira-dawn.dsh-purge_<version>.zip 并自检
GH_PAT=<token> python3 publish_new_id.py  # 推源码 + tag + Release 资产 + 商店索引分支
```

打包限制：压缩包 ≤ 16 MiB、文件数 ≤ 512、单文件 ≤ 4 MiB、解压总量 ≤ 32 MiB；包根必须直接包含 `plugin.json`。

`publish_new_id.py` 会先用商店仓库自带的 `validate_index.py` 在本地预演一遍索引校验，通过后才推送分支。脚本最后一步是开 PR——如果令牌对 `jieapi/AiCode-Plugins-Store` 没有写权限，这一步返回 403，脚本会打印 Compare 链接，需要在网页上点「Create pull request」。

## 发布注意

商店校验器 `scripts/validate_index.py` 的 `check_previous_repository_owner()` 规定：**更换源码仓库地址时，PR 作者必须是原仓库的个人所有者**。所以插件换仓库发布时必须换新 id 作为新插件上架（`dsh.purge` → `mira-dawn.dsh-purge`），不能沿用原 id 只改 `repository` 字段——否则 CI 会报「PR 作者必须是原仓库 owner 的个人仓库所有者」。

## License

SEE LICENSE
