# 拼好剧 · pinhaoju

用三个小品的原声，剪一段谁也没演过的求婚。

| 成片时间 | 画面来自 | 台词 |
| ---: | --- | --- |
| 0.00 秒 | 《暗恋巴士》 | 你是不是喜欢这个女孩啊？ |
| 1.60 秒 | 《小品的世界》 | 啊，那倒不是。 |
| 2.28 秒 | 《如果爱》 | 我想向她求婚。 |
| 3.96 秒 | 《暗恋巴士》 | **你们还不认识吧？** |

在这段 [5.04 秒的示例](assets/example.json) 里，“那倒不是”只占 0.68 秒。观众刚信他不喜欢，求婚就接上了。最后切回提问的人，才知道两人压根不认识。

**拼好剧** 是一个 Codex 视频剪辑 Skill。给它本地片源和字幕，它会找出能互相接话的原句，安排气口、反应和音乐，再用本地脚本渲染成片。

## 安装到 Codex

以下命令适用于 macOS 和 Linux。请先确认你的 GitHub 账号能访问仓库，首次安装后新开一个 Codex 会话。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
git clone https://github.com/sim0nj/pinhaoju.git "$P"
```

如果已通过 Git 安装，设置好上面的 `P` 后用 `git -C "$P" pull --ff-only` 更新。手动安装时，把含 [SKILL.md](SKILL.md) 的整个目录放到 `$P`，保留脚本、字体和示例。

## 直接告诉 Codex 怎么剪

把视频放在工作区的 `素材/` 目录。有 SRT、VTT 或 Whisper JSON 转录就一起放进去。想跟某条视频的节奏，附上能播放的参考片。指定原曲时，另附可用音频。

**剪一段荒诞短剧**

```text
用 $pinhaoju 把素材里的小品剪成 30 秒短剧。乘客想升头等舱，
八戒却以为他还差一难。让下一句接住上一句，最后回到乘客身上。
保留演员原声，找不到合适的台词就换梗。
```

**按参考片重剪《喜人奇妙夜》**

```text
用 $pinhaoju 按我附的《这个就是爱情》的节奏剪《喜人奇妙夜》。
第一轮让数拍引出群舞，突然停乐，用一句抱怨接回对白。
第二轮让同一段音乐回来，换一批角色接动作。给我 MP4、完整混音和剪辑工程。
```

**只检查节奏**

```text
用 $pinhaoju 对照双副歌节奏表检查 plan.json，先别改片。
告诉我哪一镜早了或晚了几帧，下一镜有没有跟着偏。
```

## 没有片源也能试

只需 Python 3.10+。第一条检查开场四句的镜头时长，第二条列出两轮群舞的切点和停奏时间。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/pace.py" "$P/assets/example.json"
python3 "$P/scripts/pace.py" --map "$P/assets/encore.json"
```

第一条会显示“对白镜头 4/4，回听提示 0 处”。第二条使用 [115 BPM、25 fps 的实剪示例](references/encore.md)，两轮群舞分别有 21 镜和 19 镜。第一轮在 **90.73 秒停乐，91.16 秒进人声，91.65 秒恢复伴奏**。那句“磕死我了”正好接住上一镜摔回座位的动作。

已有同节奏的剪辑单时，运行 `python3 "$P/scripts/pace.py" plan.json --map "$P/assets/encore.json"`。它按前后各一帧的容差核对关闭原声的舞段镜头。音乐重拍和动作是否合拍，仍要带声音回看。

## 用自己的片源导出

渲染需要 Python 3.10+、Node.js、ffprobe，以及支持 libass 和 libx264 的 FFmpeg。先运行 `doctor` 检查基础工具。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/edit.py" doctor
```

如果系统 FFmpeg 缺少字幕滤镜，可在当前 Python 虚拟环境运行 `python3 -m pip install imageio-ffmpeg` 后重试。脚本会尝试使用包内的 FFmpeg，仍需单独安装 ffprobe。生成伴奏和核对音频同步的可选依赖见[工具说明](references/tools.md)。

让 Codex 在项目目录写好 `plan.json`，或复制[四镜头示例](assets/example.json)修改。片源路径相对剪辑单解析。示例中的 `bus.mp4`、`world.mp4`、`love.mp4` 需自行提供，换版本后要重新核对时间码和裁切范围。仓库不含节目视频或参考原曲。

进入 `plan.json` 所在目录，选一个尚未使用的工程名，例如 `cut-v1`。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/edit.py" build plan.json cut-v1
python3 "$P/scripts/edit.py" render cut-v1 --profile final
ffmpeg -n -v error -i cut-v1/renders/final.mp4 -map 0:a:0 -vn -c:a copy cut-v1-mix.m4a
```

成片 `final.mp4` 和首帧封面 `final.jpg` 在 `cut-v1/renders/`，工程保留在 `cut-v1/`。最后一条命令用系统 `ffmpeg` 直接复制成片的 AAC 音轨。得到的 `cut-v1-mix.m4a` 保留片中所有声音，包括对白、现场声、音效和配乐。

## 继续阅读

- [接话与节奏](references/story.md) · 怎样让一句台词被另一个角色听岔，再把误会演到底。
- [对白与副歌](references/encore.md) · 《这道题怎么还得跳舞？》的四段时间线和[双副歌节奏表](assets/encore.json)。
- [本地剪辑工具](references/tools.md) · 字幕检索、剪辑单字段、变速配乐、音画同步与工程打包。

渲染模块来自向阳乔木的 [qiaomu-cut](https://github.com/joeseesun/qiaomu-cut-skill)，使用 [MIT 许可](scripts/renderer/LICENSE)。随附的 Adobe 思源黑体使用 [SIL Open Font License 1.1](assets/LICENSE-font.txt)。发布成片前，请确认片源和音乐的使用授权。
