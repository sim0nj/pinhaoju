# 拼好剧 · pinhaoju

**让不同视频里的人聊起来。** 把电影、电视剧、动画、综艺、小品、访谈或自己拍的视频交给 Codex，用已有的原声和动作剪出一段新故事。

## 《皇上，请先挂号》 · 41 秒

甄嬛刚说完“皇上九五之尊”，医院就叫到了 95 号。**打开声音**，听听医生怎么接。

https://github.com/user-attachments/assets/bee0597e-a088-4991-8547-703e33da5683

皇上起身的镜头在原剧里早了八秒多。把它挪到叫号声后面，他就像真的听见了自己的号码。

演员原声来自《甄嬛传》《康熙王朝》《了不起的儿科医生》和《轻轻松松喜剧节》里的《总裁请就诊》。两次叫号用的是 macOS 系统语音“婷婷”。

## 还能怎么剪？

| 你手上有什么 | 可以怎么接 | 看例子 |
| --- | --- | --- |
| 不同作品里的角色 | 一边在认真相亲，另一边以为在面试。 | [跨剧喜剧与悬疑构思](references/story.md) |
| 家庭录像和手机视频 | 童年的你答应给妈妈拍照。多年后，镜头终于转向她。 | [两段视频的拍摄示例](assets/dialogue.json) |
| 同一个人不同时期的采访 | 让当年的愿望和今天的回答相遇，保留时间与原意。 | [跨时间接话](references/story.md) |
| 多段对白、动作和一首歌 | 用对白引出动作，停乐后接一句意外的回答。 | [双副歌实剪拆解](references/encore.md) |

只有一部片也可以。告诉 Codex 想要的情绪和时长，它会在不同场景里找接得上的句子。想按某个视频的节奏重剪，可以另外提供参考片。

## 安装到 Codex

以下命令适用于 macOS 和 Linux。首次安装后新开一个 Codex 会话。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
git clone https://github.com/sim0nj/pinhaoju.git "$P"
```

如果已通过 Git 安装，设置好上面的 `P` 后用 `git -C "$P" pull --ff-only` 更新。手动安装时，把含 [SKILL.md](SKILL.md) 的整个目录放到 `$P`，保留脚本、字体和示例。

## 直接告诉 Codex 怎么剪

把视频放到工作区，附上已有的 SRT、VTT 或 Whisper JSON 转录。下面的例子可以直接改片名、素材目录和语气。

**跨剧喜剧**

```text
用 $pinhaoju 把古装剧和现代职场剧剪成 30 秒。皇帝在早朝，另一边以为在开周会。
每句都要接得上，越聊越离谱。只用现有原声，最后让皇帝认真执行一条公司规定。
```

**跨时空对话**

```text
用 $pinhaoju 剪我小时候和今年回家的两段录像。让妈妈今天的动作回答我小时候的问题。
保留停顿、笑声和屋里的声音，别加旁白和配乐。
```

**悬疑短片**

```text
用 $pinhaoju 从这部电影里剪一段 45 秒的不在场证明。
前半段让两个人的说法互相印证，最后用先前出现过的一个细节推翻它。
```

**按参考片节奏重剪**

```text
用 $pinhaoju 跟着参考片的节奏剪素材目录里的视频。先听清什么时候抢话、留白、进音乐。
让动作接住上句台词，停乐时切回一个人的反应。给我视频、完整混音和剪辑工程。
```

只想检查节奏时也可以说“用 $pinhaoju 看一下 plan.json 哪几句切得太齐，列出时间点，先别改片”。

## 实剪案例 · 三个小品拼出一场求婚

| 成片时间 | 画面来自 | 台词 |
| ---: | --- | --- |
| 0.00 秒 | 《暗恋巴士》 | 你是不是喜欢这个女孩啊？ |
| 1.60 秒 | 《小品的世界》 | 啊，那倒不是。 |
| 2.28 秒 | 《如果爱》 | 我想向她求婚。 |
| 3.96 秒 | 《暗恋巴士》 | **你们还不认识吧？** |

在这段 [5.04 秒的示例](assets/example.json) 里，“那倒不是”只占 0.68 秒。观众刚信他不喜欢，求婚就接上了。最后切回提问的人，才知道两人压根不认识。

## 没有片源也能试

用 Python 3.10+ 就能读取剪辑单。前两条命令检查家庭录像和求婚片段的对白时长，第三条列出两轮群舞的切点与停奏时间。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/pace.py" "$P/assets/dialogue.json"
python3 "$P/scripts/pace.py" "$P/assets/example.json"
python3 "$P/scripts/pace.py" --map "$P/assets/encore.json"
```

[《喜人奇妙夜》双副歌案例](references/encore.md)采用 115 BPM、25 fps，两轮群舞分别有 21 镜和 19 镜。第一轮在 **90.73 秒停乐，91.16 秒进人声，91.65 秒恢复伴奏**。那句“磕死我了”正好接住上一镜摔回座位的动作。

要复用这段节奏，运行 `python3 "$P/scripts/pace.py" plan.json --map "$P/assets/encore.json"`。它按前后各一帧的容差核对关闭原声的舞段镜头。新歌要按实际乐句重排，音乐和动作是否合拍仍要带声音回看。

## 用自己的片源导出

渲染需要 Python 3.10+、Node.js、ffprobe，以及支持 libass 和 libx264 的 FFmpeg。先运行 `doctor` 检查基础工具。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/edit.py" doctor
```

如果系统 FFmpeg 缺少字幕滤镜，可在当前 Python 虚拟环境运行 `python3 -m pip install imageio-ffmpeg` 后重试。脚本会尝试使用包内的 FFmpeg，仍需单独安装 ffprobe。生成伴奏和核对音频同步的可选依赖见[工具说明](references/tools.md)。

让 Codex 在项目目录写好 `plan.json`，或复制一份示例后按实际原声修改。视频路径相对剪辑单解析。两份示例均不附带片源，换素材后要重新核对时间码、字幕和裁切范围。

- [两段自录视频](assets/dialogue.json)用 `past.mp4` 和 `now.mp4`，按示例拍摄时分别至少 6.4 秒、6.8 秒，均需带音轨。
- [三个小品接话](assets/example.json)用 `bus.mp4`、`world.mp4` 和 `love.mp4`，演示跨片取景、变速和留帧。

进入 `plan.json` 所在目录，选一个尚未使用的工程名，例如 `cut-v1`。

```sh
P="${CODEX_HOME:-$HOME/.codex}/skills/pinhaoju"
python3 "$P/scripts/edit.py" build plan.json cut-v1
python3 "$P/scripts/edit.py" render cut-v1 --profile final
ffmpeg -n -v error -i cut-v1/renders/final.mp4 -map 0:a:0 -vn -c:a copy cut-v1-mix.m4a
```

成片 `final.mp4` 和首帧封面 `final.jpg` 在 `cut-v1/renders/`，工程保留在 `cut-v1/`。最后一条命令用系统 `ffmpeg` 直接复制成片的 AAC 音轨。得到的 `cut-v1-mix.m4a` 保留片中所有声音，包括对白、现场声、音效和配乐。

## 继续阅读

- [接话与节奏](references/story.md) · 从荒诞误会、悬疑证词到跨时空回应。
- [对白与副歌](references/encore.md) · 《这道题怎么还得跳舞？》的四段时间线和[双副歌节奏表](assets/encore.json)。
- [本地剪辑工具](references/tools.md) · 字幕检索、剪辑单字段、变速配乐、音画同步与工程打包。

渲染模块来自向阳乔木的 [qiaomu-cut](https://github.com/joeseesun/qiaomu-cut-skill)，使用 [MIT 许可](scripts/renderer/LICENSE)。随附的 Adobe 思源黑体使用 [SIL Open Font License 1.1](assets/LICENSE-font.txt)。发布成片前，请确认片源和音乐的使用授权。
